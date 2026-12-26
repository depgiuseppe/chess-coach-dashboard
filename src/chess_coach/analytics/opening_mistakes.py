"""Recurring opening mistakes grouped by exact normalized EPD position (moves 1..12).

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence

import chess
import chess.svg

from chess_coach import config
from chess_coach.models import GameRecord, MoveAnalysis, OpeningRecurringMistakeItem


def _normalize_epd(epd_or_fen: str) -> str:
    parts = epd_or_fen.strip().split()
    return " ".join(parts[:4]) if len(parts) >= 4 else epd_or_fen.strip()


def find_recurring_opening_mistakes(
    moves: Sequence[MoveAnalysis],
    games_by_url: dict[str, GameRecord],
    *,
    max_fullmove: int = config.OPENING_MAX_FULLMOVE,
    min_occurrences: int = config.OPENING_RECURRING_MIN_OCCURRENCES,
    min_avg_cpl: float = config.OPENING_RECURRING_MIN_AVG_CPL,
) -> list[OpeningRecurringMistakeItem]:
    """Group suboptimal opening moves by (epd_before, played_move_san) to catch transpositions."""
    grouped: dict[tuple[str, str], list[MoveAnalysis]] = defaultdict(list)

    for m in moves:
        if not m.is_player_move:
            continue
        if m.fullmove > max_fullmove:
            continue
        if not m.played_move_san:
            continue
        epd = _normalize_epd(m.epd_before or m.fen_before)
        grouped[(epd, m.played_move_san)].append(m)

    items: list[OpeningRecurringMistakeItem] = []
    for (epd, played_san), group in grouped.items():
        occurrences = len(group)
        if occurrences < min_occurrences:
            continue

        avg_cpl = sum(m.cpl for m in group) / occurrences
        if avg_cpl < min_avg_cpl:
            continue

        total_impact = avg_cpl * occurrences
        game_records = [games_by_url[m.game_url] for m in group if m.game_url in games_by_url]

        eco_counter = Counter(g.eco for g in game_records if g.eco)
        eco = eco_counter.most_common(1)[0][0] if eco_counter else "N/D"

        name_counter = Counter(g.opening_name for g in game_records if g.opening_name)
        opening_name = name_counter.most_common(1)[0][0] if name_counter else eco

        color_counter = Counter(m.mover_color for m in group if m.mover_color)
        player_color = color_counter.most_common(1)[0][0] if color_counter else "white"

        typical_fullmove = int(round(sum(m.fullmove for m in group) / occurrences))
        winrate = (
            round(100.0 * sum(g.score for g in game_records) / len(game_records), 1)
            if game_records
            else 0.0
        )

        # Pick the best engine recommendation with the longest PV (fallback: lowest eval error)
        best_candidates = [m for m in group if m.best_move_san and m.best_move_uci]
        if best_candidates:
            rec_move = max(best_candidates, key=lambda m: (len(m.pv_san), m.cpl))
            rec_san = rec_move.best_move_san
            rec_uci = rec_move.best_move_uci
            rec_pv = rec_move.pv_san[: config.OPENING_PV_LENGTH_PLIES]
            if not rec_pv and rec_san:
                rec_pv = (rec_san,)
        else:
            rec_san = ""
            rec_uci = ""
            rec_pv = ()

        played_uci_counter = Counter(m.played_move_uci for m in group if m.played_move_uci)
        played_uci = played_uci_counter.most_common(1)[0][0] if played_uci_counter else ""

        last_seen_ts = max((g.end_time for g in game_records), default=0)
        sample_urls = tuple(
            dict.fromkeys(
                m.game_url
                for m in sorted(
                    group,
                    key=lambda mv: games_by_url[mv.game_url].end_time
                    if mv.game_url in games_by_url
                    else 0,
                    reverse=True,
                )
            )
        )[:5]

        pv_str = " ".join(rec_pv) if rec_pv else rec_san
        note = (
            f"Smetti di giocare {played_san} (media -{avg_cpl:.0f} cp in {occurrences} partite, "
            f"score {winrate:.0f}%); adotta {rec_san or 'la mossa del motore'} "
            f"per evitare la perdita di iniziativa/materiale e seguire la linea: {pv_str}."
        )

        items.append(
            OpeningRecurringMistakeItem(
                epd=epd,
                eco=eco,
                opening_name=opening_name,
                player_color=player_color,
                typical_fullmove=typical_fullmove,
                played_move_san=played_san,
                played_move_uci=played_uci,
                occurrences=occurrences,
                avg_cpl=round(avg_cpl, 1),
                total_impact_cpl=round(total_impact, 1),
                winrate_when_played=winrate,
                recommended_move_san=rec_san,
                recommended_move_uci=rec_uci,
                recommended_pv_san=rec_pv,
                last_seen_timestamp=last_seen_ts,
                sample_game_urls=sample_urls,
                corrective_note=note,
            )
        )

    items.sort(key=lambda it: (-it.total_impact_cpl, -it.occurrences, it.epd))
    return items


def render_opening_mistake_svg(
    epd: str,
    wrong_move_uci: str,
    best_move_uci: str,
    player_color: str = "white",
    size: int = 380,
) -> str:
    """Render an SVG chessboard with red arrow (mistake) and green arrow (Stockfish best move)."""
    normalized = _normalize_epd(epd)
    parts = normalized.split()
    fen = f"{normalized} 0 1" if len(parts) == 4 else epd
    board = chess.Board(fen)

    arrows: list[chess.svg.Arrow] = []
    if wrong_move_uci:
        try:
            wrong_move = chess.Move.from_uci(wrong_move_uci)
            if wrong_move in board.legal_moves:
                arrows.append(chess.svg.Arrow(wrong_move.from_square, wrong_move.to_square, color="#dc2626"))
        except ValueError:
            pass

    if best_move_uci:
        try:
            best_move = chess.Move.from_uci(best_move_uci)
            if best_move in board.legal_moves:
                arrows.append(chess.svg.Arrow(best_move.from_square, best_move.to_square, color="#16a34a"))
        except ValueError:
            pass

    orientation = chess.BLACK if player_color == "black" else chess.WHITE
    return chess.svg.board(
        board=board,
        arrows=arrows,
        orientation=orientation,
        size=size,
    )
