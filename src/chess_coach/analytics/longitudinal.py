"""Longitudinal evolution, resolved vs persistent errors, strategy shifts, and tactical Hall of Fame.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

import chess
import chess.svg

from chess_coach import config
from chess_coach.analytics.metrics import detect_tilt_game_urls
from chess_coach.models import (
    ErrorEvolutionItem,
    ErrorTrendStatus,
    GameAnalysisSummary,
    GamePhase,
    GameRecord,
    MoveAnalysis,
    StrategyShiftItem,
    TacticTag,
    TopTacticItem,
)


def _quarter_label(end_time: int) -> str:
    if end_time <= 0:
        return "1970-Q1"
    dt = datetime.fromtimestamp(end_time, tz=timezone.utc)
    q = ((dt.month - 1) // 3) + 1
    return f"{dt.year}-Q{q}"


def _classify_error_delta(delta_pct: float) -> ErrorTrendStatus:
    """Continuous, gap-free classification matching config.py thresholds."""
    if delta_pct <= config.ERROR_TREND_RESOLVED_PCT:
        return ErrorTrendStatus.RESOLVED
    if delta_pct <= config.ERROR_TREND_IMPROVING_PCT:
        return ErrorTrendStatus.IMPROVING
    if delta_pct <= config.ERROR_TREND_REGRESSING_PCT:
        return ErrorTrendStatus.STABLE
    return ErrorTrendStatus.REGRESSING


def _compute_window_metrics(
    games_slice: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
) -> dict[str, Any]:
    sums = [summaries[g.game_url] for g in games_slice if g.game_url in summaries]
    n = len(sums)
    if n == 0:
        return {
            "games": 0,
            "accuracy": 0.0,
            "acpl_overall": 0.0,
            "acpl_opening": None,
            "acpl_middlegame": None,
            "acpl_endgame": None,
            "blunders_per_game": 0.0,
            "conversion_rate_pct": None,
            "save_rate_pct": None,
            "zeitnot_blunders_per_game": 0.0,
        }

    op_vals = [s.acpl_opening for s in sums if s.acpl_opening is not None]
    mid_vals = [s.acpl_middlegame for s in sums if s.acpl_middlegame is not None]
    end_vals = [s.acpl_endgame for s in sums if s.acpl_endgame is not None]

    win_opps = sum(1 for s in sums if s.reached_winning_advantage)
    win_conv = sum(1 for s in sums if s.converted_winning_advantage)
    loss_opps = sum(1 for s in sums if s.reached_losing_disadvantage)
    loss_saved = sum(1 for s in sums if s.saved_losing_disadvantage)

    return {
        "games": n,
        "accuracy": round(sum(s.accuracy_overall for s in sums) / n, 2),
        "acpl_overall": round(sum(s.acpl_overall for s in sums) / n, 2),
        "acpl_opening": round(sum(op_vals) / len(op_vals), 2) if op_vals else None,
        "acpl_middlegame": round(sum(mid_vals) / len(mid_vals), 2) if mid_vals else None,
        "acpl_endgame": round(sum(end_vals) / len(end_vals), 2) if end_vals else None,
        "blunders_per_game": round(sum(s.blunder_count for s in sums) / n, 3),
        "conversion_rate_pct": round(100.0 * win_conv / win_opps, 1) if win_opps > 0 else None,
        "save_rate_pct": round(100.0 * loss_saved / loss_opps, 1) if loss_opps > 0 else None,
        "zeitnot_blunders_per_game": round(sum(s.zeitnot_blunders_count for s in sums) / n, 3),
    }


def compute_longitudinal_timeseries(
    games: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
    *,
    window_size: int = config.LONGITUDINAL_WINDOW_GAMES,
) -> dict[str, list[dict[str, Any]]]:
    """Compute quarterly and N-game-block longitudinal performance series."""
    analyzed_ordered = sorted(
        (g for g in games if g.game_url in summaries),
        key=lambda g: g.end_time,
    )
    if not analyzed_ordered:
        return {"by_quarter": [], "by_block": []}

    by_q: dict[str, list[GameRecord]] = defaultdict(list)
    for g in analyzed_ordered:
        by_q[_quarter_label(g.end_time)].append(g)

    quarter_rows: list[dict[str, Any]] = []
    for label in sorted(by_q.keys()):
        metrics = _compute_window_metrics(by_q[label], summaries)
        metrics["period"] = label
        quarter_rows.append(metrics)

    block_size = max(1, int(window_size))
    block_rows: list[dict[str, Any]] = []
    for start in range(0, len(analyzed_ordered), block_size):
        chunk = analyzed_ordered[start : start + block_size]
        end = start + len(chunk)
        metrics = _compute_window_metrics(chunk, summaries)
        metrics["period"] = f"Partite {start + 1}-{end}"
        metrics["start_index"] = start + 1
        metrics["end_index"] = end
        block_rows.append(metrics)

    return {"by_quarter": quarter_rows, "by_block": block_rows}


def compute_error_evolution_table(
    games: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
    *,
    window_size: int = config.LONGITUDINAL_WINDOW_GAMES,
) -> list[ErrorEvolutionItem]:
    """Compare baseline vs most recent window across the 8 mandatory error categories."""
    ordered = sorted(
        (g for g in games if g.game_url in summaries),
        key=lambda g: g.end_time,
    )
    if len(ordered) < 2:
        return []

    win_n = min(window_size, len(ordered) // 2)
    if win_n <= 0:
        win_n = 1

    baseline_games = ordered[:win_n]
    recent_games = ordered[-win_n:]
    tilt_urls = detect_tilt_game_urls(ordered)

    def _category_rates(subset: Sequence[GameRecord]) -> dict[str, float]:
        sums = [summaries[g.game_url] for g in subset]
        n = len(sums)
        win_opps = sum(1 for s in sums if s.reached_winning_advantage)
        failed_conv = sum(
            1
            for s in sums
            if s.reached_winning_advantage and not s.converted_winning_advantage
        )
        tilt_subset = [summaries[g.game_url] for g in subset if g.game_url in tilt_urls]
        tilt_err_rate = (
            sum(s.blunder_count + s.mistake_count for s in tilt_subset) / len(tilt_subset)
            if tilt_subset
            else 0.0
        )
        return {
            "opening_blunders": sum(s.opening_blunders for s in sums) / n,
            "middlegame_blunders": sum(s.middlegame_blunders for s in sums) / n,
            "endgame_blunders": sum(s.endgame_blunders for s in sums) / n,
            "hanging_pieces": sum(s.hanging_piece_blunders for s in sums) / n,
            "missed_mates": sum(s.missed_mates_count for s in sums) / n,
            "zeitnot_blunders": sum(s.zeitnot_blunders_count for s in sums) / n,
            "failed_conversions": (100.0 * failed_conv / win_opps) if win_opps > 0 else 0.0,
            "post_tilt_errors": tilt_err_rate,
        }

    base_rates = _category_rates(baseline_games)
    rec_rates = _category_rates(recent_games)

    categories: list[tuple[str, str, str]] = [
        ("opening_blunders", "Blunder in Apertura", "blunder/partita"),
        ("middlegame_blunders", "Blunder in Mediogioco", "blunder/partita"),
        ("endgame_blunders", "Blunder in Finale", "blunder/partita"),
        ("hanging_pieces", "Pezzi in Presa", "blunder/partita"),
        ("missed_mates", "Matti Mancati", "occorrenze/partita"),
        ("zeitnot_blunders", "Blunder in Zeitnot", "blunder/partita"),
        ("failed_conversions", "Mancata Conversione (+3.0)", "% su pos. vinte"),
        ("post_tilt_errors", "Errori Post-Tilt (≥2 L)", "errori/partita tilt"),
    ]

    status_notes = {
        ErrorTrendStatus.RESOLVED: "Risolto: drastica riduzione rispetto al periodo iniziale.",
        ErrorTrendStatus.IMPROVING: "In miglioramento: calo significativo e misurabile.",
        ErrorTrendStatus.STABLE: "Stabile: variazione contenuta tra inizio e periodo recente.",
        ErrorTrendStatus.REGRESSING: "In peggioramento: richiede intervento mirato nel piano coach.",
    }

    items: list[ErrorEvolutionItem] = []
    for key, label, unit in categories:
        b_rate = round(base_rates[key], 3)
        r_rate = round(rec_rates[key], 3)
        if b_rate == 0.0:
            delta_pct = 0.0 if r_rate == 0.0 else 100.0
        else:
            delta_pct = round(((r_rate - b_rate) / b_rate) * 100.0, 1)
        status = _classify_error_delta(delta_pct)
        items.append(
            ErrorEvolutionItem(
                category_key=key,
                category_label=label,
                baseline_games=len(baseline_games),
                recent_games=len(recent_games),
                baseline_rate=b_rate,
                recent_rate=r_rate,
                delta_pct=delta_pct,
                status=status,
                unit_label=unit,
                interpretation=status_notes[status],
            )
        )
    return items


def compute_strategy_shifts(
    games: Sequence[GameRecord],
    *,
    min_games: int = config.NEW_STRATEGY_MIN_GAMES,
    recent_window: int = config.LONGITUDINAL_WINDOW_GAMES,
) -> list[StrategyShiftItem]:
    """Identify newly adopted openings, abandoned lines, and historical ECO shifts."""
    ordered = sorted(games, key=lambda g: g.end_time)
    if not ordered:
        return []

    split_idx = max(1, len(ordered) - min(recent_window, max(1, len(ordered) // 2)))
    early_set = set(g.game_url for g in ordered[:split_idx])

    grouped: dict[tuple[str, str], list[GameRecord]] = defaultdict(list)
    for g in ordered:
        eco = (g.eco or "N/D").strip() or "N/D"
        grouped[(eco, g.player_color)].append(g)

    shifts: list[StrategyShiftItem] = []
    for (eco, color), group_games in grouped.items():
        total = len(group_games)
        if total < min_games:
            continue

        early_games = [g for g in group_games if g.game_url in early_set]
        recent_games = [g for g in group_games if g.game_url not in early_set]
        early_n = len(early_games)
        recent_n = len(recent_games)

        names = [g.opening_name for g in group_games if g.opening_name]
        opening_name = Counter(names).most_common(1)[0][0] if names else eco

        early_wr = (
            round(100.0 * sum(g.score for g in early_games) / early_n, 1) if early_n > 0 else None
        )
        recent_wr = (
            round(100.0 * sum(g.score for g in recent_games) / recent_n, 1) if recent_n > 0 else None
        )

        first_ts = min(g.end_time for g in group_games)
        last_ts = max(g.end_time for g in group_games)

        if recent_n >= min_games and early_n <= max(2, int(total * 0.2)):
            shift_type = "NEW_STRATEGY"
            note = f"Nuova arma adottata di recente ({recent_n} partite nel blocco recente, score {recent_wr or 0:.0f}%)."
        elif early_n >= min_games and recent_n <= max(2, int(total * 0.15)):
            shift_type = "ABANDONED"
            note = f"Apertura ridotta/abbandonata (da {early_n} a {recent_n} partite recenti)."
        else:
            shift_type = "HISTORICAL"
            delta = (recent_wr - early_wr) if (recent_wr is not None and early_wr is not None) else 0.0
            note = f"Linea storica stabile (score recente {recent_wr or 0:.0f}%, delta {delta:+.1f}%)."

        shifts.append(
            StrategyShiftItem(
                eco=eco,
                opening_name=opening_name,
                player_color=color,
                shift_type=shift_type,
                early_games=early_n,
                recent_games=recent_n,
                total_games=total,
                early_winrate=early_wr,
                recent_winrate=recent_wr,
                first_seen_ts=first_ts,
                last_seen_ts=last_ts,
                summary_note=note,
            )
        )

    order_rank = {"NEW_STRATEGY": 0, "ABANDONED": 1, "HISTORICAL": 2}
    shifts.sort(key=lambda s: (order_rank.get(s.shift_type, 9), -s.total_games))
    return shifts


def compute_style_evolution(
    games: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
) -> list[dict[str, Any]]:
    """Compute quarterly PGN style evolution: castling, early queen trade, length, sacrifices."""
    ordered = sorted(games, key=lambda g: g.end_time)
    by_q: dict[str, list[GameRecord]] = defaultdict(list)
    for g in ordered:
        by_q[_quarter_label(g.end_time)].append(g)

    rows: list[dict[str, Any]] = []
    for label in sorted(by_q.keys()):
        chunk = by_q[label]
        n = len(chunk)
        ks = sum(1 for g in chunk if g.castling_side == "kingside")
        qs = sum(1 for g in chunk if g.castling_side == "queenside")
        center = n - ks - qs
        early_qt = sum(
            1 for g in chunk if g.queen_trade_fullmove is not None and g.queen_trade_fullmove <= 15
        )
        avg_moves = round(sum((g.total_plies + 1) // 2 for g in chunk) / n, 1)

        sub_sums = [summaries[g.game_url] for g in chunk if g.game_url in summaries]
        n_sum = len(sub_sums)
        sac_rate = (
            round(sum(s.positive_sacrifices_count for s in sub_sums) / n_sum, 2)
            if n_sum > 0
            else 0.0
        )
        endgame_dec_pct = (
            round(
                100.0 * sum(1 for s in sub_sums if s.decided_phase == GamePhase.ENDGAME) / n_sum,
                1,
            )
            if n_sum > 0
            else 0.0
        )
        middlegame_dec_pct = (
            round(
                100.0
                * sum(1 for s in sub_sums if s.decided_phase == GamePhase.MIDDLEGAME)
                / n_sum,
                1,
            )
            if n_sum > 0
            else 0.0
        )

        rows.append(
            {
                "period": label,
                "games": n,
                "kingside_castle_pct": round(100.0 * ks / n, 1),
                "queenside_castle_pct": round(100.0 * qs / n, 1),
                "center_king_pct": round(100.0 * center / n, 1),
                "early_queen_trade_pct": round(100.0 * early_qt / n, 1),
                "avg_fullmoves": avg_moves,
                "positive_sacrifices_per_game": sac_rate,
                "decided_in_endgame_pct": endgame_dec_pct,
                "decided_in_middlegame_pct": middlegame_dec_pct,
            }
        )
    return rows


def format_gap_italian(gap_cp: int | None) -> str:
    """Format MultiPV gap cleanly without displaying raw mate-sentinel differences like +10949 cp."""
    if gap_cp is None:
        return "N/D"
    if gap_cp >= 2000:
        return "Decisiva (la 2ª scelta subisce matto)"
    return f"+{gap_cp / 100.0:.2f} pedoni (+{gap_cp} cp)"


def explain_tactic_italian(item: TopTacticItem) -> str:
    """Generate a clear, beginner-friendly Italian explanation of why the move was great."""
    ev_b = f"{item.eval_before_cp / 100.0:+.2f}" if abs(item.eval_before_cp) < 2000 else ("+M" if item.eval_before_cp > 0 else "-M")
    ev_a = f"{item.eval_after_cp / 100.0:+.2f}" if abs(item.eval_after_cp) < 2000 else ("+M" if item.eval_after_cp > 0 else "-M")
    alt = item.second_best_move_san or "altre mosse"
    color_it = "Bianco" if item.player_color == "white" else "Nero"

    if item.tactic_tag == TacticTag.FORCED_MATE:
        return (
            f"Con {item.fullmove}. {item.played_move_san} ({color_it}) hai trovato una sequenza di "
            f"scacco matto forzato! La seconda opzione ({alt}) non chiudeva la partita con la stessa forza."
        )
    if item.tactic_tag == TacticTag.SACRIFICE:
        return (
            f"Grande sacrificio con {item.fullmove}. {item.played_move_san} ({color_it}): cedi temporaneamente "
            f"materiale ma mantieni un forte vantaggio ({ev_b} → {ev_a}). La linea alternativa {alt} "
            f"era nettamente meno incisiva."
        )
    if item.tactic_tag == TacticTag.TACTICAL_SWING:
        return (
            f"Colpo di scena con {item.fullmove}. {item.played_move_san} ({color_it}): eri in difficoltà ({ev_b}) "
            f"e con questa mossa hai ribaltato completamente l'inerzia della partita ({ev_a})!"
        )
    # ONLY_MOVE
    if item.multipv_gap_cp is not None and item.multipv_gap_cp >= 2000:
        return (
            f"Mossa obbligatoria {item.fullmove}. {item.played_move_san} ({color_it}): era l'unica difesa "
            f"o continuazione sicura. Se avessi giocato {alt}, avresti lasciato all'avversario un matto forzato!"
        )
    if abs(item.eval_before_cp) >= 600:
        return (
            f"Mossa precisa {item.fullmove}. {item.played_move_san} ({color_it}) per convertire un vantaggio "
            f"già molto ampio ({ev_b} → {ev_a}): l'alternativa {alt} avrebbe riaperto il gioco."
        )
    gap_txt = format_gap_italian(item.multipv_gap_cp)
    return (
        f"Unica mossa vincente {item.fullmove}. {item.played_move_san} ({color_it}): in una posizione critica "
        f"({ev_b} → {ev_a}) supera nettamente la seconda scelta {alt} (vantaggio extra: {gap_txt})."
    )


def _rank_tactic_key(it: TopTacticItem) -> tuple[int, float, int]:
    """Rank genuinely interesting tactics ahead of mate-inflated trivial recaptures."""
    tag_priority = {
        TacticTag.SACRIFICE: 0,
        TacticTag.FORCED_MATE: 1,
        TacticTag.TACTICAL_SWING: 2,
        TacticTag.ONLY_MOVE: 3,
    }.get(it.tactic_tag, 9)

    capped_gap = min(it.multipv_gap_cp or 0, 800)
    # Prefer moves found in competitive positions (before +6/-6) over already-decided games
    competitive_bonus = 250.0 if abs(it.eval_before_cp) < 550 else 0.0
    score = competitive_bonus + float(capped_gap)
    return (tag_priority, -score, -it.end_time)


def get_hall_of_fame_tactics(
    moves: Sequence[MoveAnalysis],
    games_by_url: dict[str, GameRecord],
    *,
    year: int | None = None,
    tactic_tag: TacticTag | None = None,
    limit: int = 50,
) -> list[TopTacticItem]:
    """Return top tactical moves sorted with balanced scoring (no mate-gap inflation)."""
    items: list[TopTacticItem] = []
    for m in moves:
        if not m.is_player_move or m.tactic_tag is None:
            continue
        if tactic_tag is not None and m.tactic_tag != tactic_tag:
            continue
        g = games_by_url.get(m.game_url)
        if g is None:
            continue
        if year is not None and g.end_time > 0:
            mv_year = datetime.fromtimestamp(g.end_time, tz=timezone.utc).year
            if mv_year != year:
                continue

        items.append(
            TopTacticItem(
                game_url=m.game_url,
                ply=m.ply,
                fullmove=m.fullmove,
                player_color=m.mover_color,
                fen_before=m.fen_before,
                played_move_uci=m.played_move_uci,
                played_move_san=m.played_move_san,
                second_best_move_san=m.second_best_move_san,
                pv_san=m.pv_san,
                eval_before_cp=m.eval_before_cp,
                eval_after_cp=m.eval_after_cp,
                multipv_gap_cp=m.multipv_gap_cp,
                tactic_tag=m.tactic_tag,
                tactic_score=float(m.tactic_score or 0.0),
                opponent_username=g.opponent_username,
                opponent_rating=g.opponent_rating,
                end_time=g.end_time,
                eco=g.eco,
                opening_name=g.opening_name,
            )
        )

    items.sort(key=_rank_tactic_key)
    return items[:limit]


def render_tactic_svg(
    fen_before: str,
    played_move_uci: str,
    player_color: str = "white",
    size: int = 340,
) -> str:
    """Render an SVG board highlighting a Hall of Fame tactic with a green arrow."""
    board = chess.Board(fen_before)
    arrows: list[chess.svg.Arrow] = []
    if played_move_uci:
        try:
            mv = chess.Move.from_uci(played_move_uci)
            if mv in board.legal_moves:
                arrows.append(chess.svg.Arrow(mv.from_square, mv.to_square, color="#16a34a"))
        except ValueError:
            pass
    orientation = chess.BLACK if player_color == "black" else chess.WHITE
    return chess.svg.board(board=board, arrows=arrows, orientation=orientation, size=size)
