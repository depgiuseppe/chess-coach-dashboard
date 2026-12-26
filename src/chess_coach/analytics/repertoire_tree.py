"""Personal Opening Repertoire Explorer tree and Automated Weekly Digest analytics."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chess

from chess_coach.models import GameAnalysisSummary, GameRecord, MoveAnalysis

START_EPD = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"


def _norm_epd(fen_or_epd: str) -> str:
    parts = fen_or_epd.strip().split()
    return " ".join(parts[:4]) if len(parts) >= 4 else fen_or_epd.strip()


def build_opening_explorer_tree(
    db_path: Path,
    username: str,
    *,
    time_class: str = "rapid",
    max_ply: int = 12,
    min_node_games: int = 3,
    min_move_games: int = 2,
    max_children_per_node: int = 8,
) -> dict[str, Any]:
    """Build a compact personal Opening Explorer tree keyed by EPD for White and Black.

    Uses already-analyzed rows in ``move_analyses`` joined with ``games`` so no PGN
    re-parsing is needed and exact transpositions merge automatically via EPD.
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        params: list[Any] = [username.lower(), max_ply]
        tc_sql = ""
        if time_class and time_class != "all":
            tc_sql = "AND g.time_class = ?"
            params.append(time_class.lower())

        sql = f"""
            SELECT
                g.player_color,
                g.score AS player_score,
                g.eco,
                g.opening_name,
                m.ply,
                m.epd_before,
                m.fen_after,
                m.played_move_san,
                m.played_move_uci,
                m.best_move_san,
                m.best_move_uci,
                m.is_player_move,
                m.cpl
            FROM move_analyses m
            JOIN games g ON g.game_url = m.game_url
            WHERE g.username = ?
              AND g.rules = 'chess'
              AND m.ply <= ?
              {tc_sql}
        """
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    # color -> epd_before -> (san, uci, epd_after) -> stats
    agg: dict[str, dict[str, dict[tuple[str, str, str], dict[str, Any]]]] = {
        "white": defaultdict(dict),
        "black": defaultdict(dict),
    }
    node_totals: dict[str, Counter[str]] = {"white": Counter(), "black": Counter()}
    node_best: dict[str, dict[str, Counter[tuple[str, str]]]] = {
        "white": defaultdict(Counter),
        "black": defaultdict(Counter),
    }

    for r in rows:
        pcol = str(r["player_color"]).lower()
        if pcol not in ("white", "black"):
            continue
        epd_b = _norm_epd(str(r["epd_before"]))
        epd_a = _norm_epd(str(r["fen_after"]))
        san = str(r["played_move_san"])
        uci = str(r["played_move_uci"])
        score = float(r["player_score"] or 0.0)
        is_pm = int(r["is_player_move"] or 0) == 1
        cpl = float(r["cpl"] or 0.0)
        eco = str(r["eco"] or "")
        op = str(r["opening_name"] or "")

        node_totals[pcol][epd_b] += 1
        if is_pm and r["best_move_san"] and r["best_move_uci"]:
            node_best[pcol][epd_b][(str(r["best_move_san"]), str(r["best_move_uci"]))] += 1

        key = (san, uci, epd_a)
        bucket = agg[pcol][epd_b].get(key)
        if bucket is None:
            bucket = {
                "g": 0,
                "w": 0,
                "d": 0,
                "l": 0,
                "cpl_sum": 0.0,
                "cpl_n": 0,
                "eco": Counter(),
                "op": Counter(),
                "pm": is_pm,
            }
            agg[pcol][epd_b][key] = bucket

        bucket["g"] += 1
        if score >= 0.99:
            bucket["w"] += 1
        elif score >= 0.49:
            bucket["d"] += 1
        else:
            bucket["l"] += 1
        if is_pm:
            bucket["cpl_sum"] += cpl
            bucket["cpl_n"] += 1
        if eco:
            bucket["eco"][eco] += 1
        if op:
            bucket["op"][op] += 1

    result: dict[str, Any] = {"start_epd": START_EPD, "white": {}, "black": {}}
    for pcol in ("white", "black"):
        nodes_out: dict[str, Any] = {}
        for epd_b, moves_map in agg[pcol].items():
            total_g = int(node_totals[pcol][epd_b])
            if epd_b != START_EPD and total_g < min_node_games:
                continue

            min_mv = 1 if epd_b == START_EPD else min_move_games
            sorted_mvs = sorted(moves_map.items(), key=lambda kv: kv[1]["g"], reverse=True)
            children: list[dict[str, Any]] = []
            for (san, uci, epd_a), st in sorted_mvs:
                if st["g"] < min_mv and len(children) >= 3:
                    continue
                if st["g"] < min_mv and epd_b != START_EPD:
                    continue
                top_eco = st["eco"].most_common(1)[0][0] if st["eco"] else ""
                top_op = st["op"].most_common(1)[0][0] if st["op"] else ""
                acpl = round(st["cpl_sum"] / st["cpl_n"], 1) if st["cpl_n"] > 0 else None
                children.append(
                    {
                        "san": san,
                        "uci": uci,
                        "next": epd_a,
                        "g": st["g"],
                        "w": st["w"],
                        "d": st["d"],
                        "l": st["l"],
                        "acpl": acpl,
                        "eco": top_eco,
                        "op": top_op,
                        "pm": 1 if st["pm"] else 0,
                    }
                )
                if len(children) >= max_children_per_node:
                    break

            if not children:
                continue

            best_hint = None
            if node_best[pcol].get(epd_b):
                (bsan, buci), _ = node_best[pcol][epd_b].most_common(1)[0]
                best_hint = {"san": bsan, "uci": buci}

            nodes_out[epd_b] = {
                "g": total_g,
                "m": children,
                "sf": best_hint,
            }
        result[pcol] = nodes_out

    return result


def compute_weekly_digest(
    games: list[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
    player_moves: list[MoveAnalysis],
) -> dict[str, Any] | None:
    """Compute an automated Weekly Progress Digest comparing the last active week vs 30-day baseline."""
    if not games:
        return None

    ordered = sorted(games, key=lambda g: g.end_time)
    latest_ts = ordered[-1].end_time
    if latest_ts <= 0:
        return None

    now_ts = int(datetime.now(tz=timezone.utc).timestamp())
    days_since_last = max(0, (now_ts - latest_ts) // 86400)
    week_start_ts = latest_ts - 7 * 86400
    base_start_ts = latest_ts - 37 * 86400

    week_games = [g for g in ordered if g.end_time >= week_start_ts]
    if len(week_games) < 3 and len(ordered) >= 10:
        week_games = ordered[-10:]
        week_start_ts = week_games[0].end_time

    base_games = [g for g in ordered if base_start_ts <= g.end_time < week_start_ts]
    if len(base_games) < 5:
        earlier = [g for g in ordered if g.end_time < week_start_ts]
        base_games = earlier[-50:]

    def _agg_metrics(g_list: list[GameRecord]) -> dict[str, Any]:
        n = len(g_list)
        if n == 0:
            return {
                "games": 0,
                "wins": 0,
                "draws": 0,
                "losses": 0,
                "score_pct": 0.0,
                "avg_acc": None,
                "avg_acpl": None,
                "blunders_pg": None,
            }
        w = sum(1 for g in g_list if g.score >= 0.99)
        d = sum(1 for g in g_list if 0.4 <= g.score < 0.99)
        l = n - w - d
        score_pct = round(100.0 * sum(g.score for g in g_list) / n, 1)
        accs = [summaries[g.game_url].accuracy_overall for g in g_list if g.game_url in summaries]
        acpls = [summaries[g.game_url].acpl_overall for g in g_list if g.game_url in summaries]
        bls = [summaries[g.game_url].blunder_count for g in g_list if g.game_url in summaries]
        return {
            "games": n,
            "wins": w,
            "draws": d,
            "losses": l,
            "score_pct": score_pct,
            "avg_acc": round(sum(accs) / len(accs), 1) if accs else None,
            "avg_acpl": round(sum(acpls) / len(acpls), 1) if acpls else None,
            "blunders_pg": round(sum(bls) / len(bls), 2) if bls else None,
        }

    wk = _agg_metrics(week_games)
    bs = _agg_metrics(base_games)

    rated_ratings = [g.player_rating for g in week_games if g.player_rating > 0]
    elo_start = rated_ratings[0] if rated_ratings else None
    elo_end = rated_ratings[-1] if rated_ratings else None
    elo_delta = (elo_end - elo_start) if (elo_start is not None and elo_end is not None) else 0

    acc_delta = (
        round(wk["avg_acc"] - bs["avg_acc"], 1)
        if wk["avg_acc"] is not None and bs["avg_acc"] is not None
        else None
    )
    acpl_delta = (
        round(wk["avg_acpl"] - bs["avg_acpl"], 1)
        if wk["avg_acpl"] is not None and bs["avg_acpl"] is not None
        else None
    )
    blunder_delta = (
        round(wk["blunders_pg"] - bs["blunders_pg"], 2)
        if wk["blunders_pg"] is not None and bs["blunders_pg"] is not None
        else None
    )

    # Best and weakest opening of the week
    op_buckets: dict[tuple[str, str], list[float]] = defaultdict(list)
    for g in week_games:
        if g.opening_name or g.eco:
            op_buckets[(g.eco or "N/D", g.opening_name or g.eco or "N/D")].append(g.score)

    eligible_ops = [
        {
            "eco": eco,
            "name": name,
            "games": len(scores),
            "score_pct": round(100.0 * sum(scores) / len(scores), 1),
        }
        for (eco, name), scores in op_buckets.items()
        if len(scores) >= 2
    ]
    top_opening = max(eligible_ops, key=lambda x: (x["score_pct"], x["games"]), default=None)
    weak_opening = min(
        [x for x in eligible_ops if x["score_pct"] < 45.0],
        key=lambda x: (x["score_pct"], -x["games"]),
        default=None,
    )

    # Best move of the week
    week_urls = {g.game_url for g in week_games}
    games_map = {g.game_url: g for g in week_games}
    wk_tactics = [
        m
        for m in player_moves
        if m.game_url in week_urls and m.is_player_move and m.tactic_tag is not None
    ]
    best_move_obj: dict[str, Any] | None = None
    picked_mv: MoveAnalysis | None = None
    if wk_tactics:
        picked_mv = max(wk_tactics, key=lambda m: (m.tactic_score or 0.0, m.multipv_gap_cp or 0))
    else:
        best_cands = [
            m
            for m in player_moves
            if m.game_url in week_urls
            and m.is_player_move
            and m.cpl <= 10
            and m.fullmove >= 8
        ]
        if best_cands:
            picked_mv = max(best_cands, key=lambda m: (m.move_accuracy, abs(m.eval_after_cp - m.eval_before_cp)))

    if picked_mv is not None:
        g = games_map.get(picked_mv.game_url)
        dt_str = (
            datetime.fromtimestamp(g.end_time, tz=timezone.utc).strftime("%d/%m/%Y")
            if g and g.end_time > 0
            else "N/D"
        )
        best_move_obj = {
            "san": picked_mv.played_move_san,
            "uci": picked_mv.played_move_uci,
            "fullmove": picked_mv.fullmove,
            "color": picked_mv.mover_color,
            "fen_before": _norm_epd(picked_mv.fen_before),
            "tag": picked_mv.tactic_tag.value if picked_mv.tactic_tag else "BEST",
            "opponent": g.opponent_username if g else "avversario",
            "date": dt_str,
            "opening": (g.opening_name or g.eco) if g else "",
            "url": picked_mv.game_url,
        }

    # Headline & Coaching tip
    if elo_delta >= 10 and (acc_delta is None or acc_delta >= 0):
        headline = f"Ottima settimana! +{elo_delta} Elo con {wk['score_pct']}% di punti"
    elif acc_delta is not None and acc_delta >= 1.5:
        headline = f"Precisione in salita (+{acc_delta:.1f}% di Accuracy rispetto al mese scorso)!"
    elif elo_delta <= -15:
        headline = f"Settimana impegnativa ({elo_delta} Elo): ottima occasione per consolidare."
    else:
        headline = f"Settimana solida: {wk['games']} partite giocate con {wk['score_pct']}% di score."

    if blunder_delta is not None and blunder_delta > 0.25:
        focus_tip = (
            f"I blunder sono saliti a {wk['blunders_pg']:.2f}/partita (+{blunder_delta:.2f}): "
            "prima di ogni mossa fai sempre un controllo rapido di 3 secondi su pezzi indifesi e scacchi avversari."
        )
    elif weak_opening is not None:
        focus_tip = (
            f"Dedica 10 minuti nell'Esploratore Aperture a {weak_opening['name']} ({weak_opening['eco']}), "
            f"dove questa settimana hai fatto {weak_opening['score_pct']}% su {weak_opening['games']} partite."
        )
    elif acc_delta is not None and acc_delta >= 1.0:
        focus_tip = (
            f"Stai giocando più preciso (+{acc_delta:.1f}% Accuracy)! "
            "Consolida il momento ripassando 5 Puzzle Personali nel Tab 7 prima della prossima sessione."
        )
    else:
        focus_tip = (
            "Ottima continuità: prima della prossima sessione Rapid fai 5 minuti di Allenatore Aperture nel Tab 5 "
            "per eliminare le abitudini più costose nelle prime 12 mosse."
        )

    p_start = datetime.fromtimestamp(week_start_ts, tz=timezone.utc).strftime("%d/%m/%Y")
    p_end = datetime.fromtimestamp(latest_ts, tz=timezone.utc).strftime("%d/%m/%Y")
    period_title = (
        f"Ultimi 7 giorni ({p_start} – {p_end})"
        if days_since_last <= 7
        else f"Ultima settimana attiva ({p_start} – {p_end})"
    )

    return {
        "period_title": period_title,
        "days_since_last": int(days_since_last),
        "games": wk["games"],
        "wins": wk["wins"],
        "draws": wk["draws"],
        "losses": wk["losses"],
        "score_pct": wk["score_pct"],
        "elo_start": elo_start,
        "elo_end": elo_end,
        "elo_delta": elo_delta,
        "avg_accuracy": wk["avg_acc"],
        "baseline_accuracy": bs["avg_acc"],
        "acc_delta": acc_delta,
        "avg_acpl": wk["avg_acpl"],
        "baseline_acpl": bs["avg_acpl"],
        "acpl_delta": acpl_delta,
        "blunders_per_game": wk["blunders_pg"],
        "baseline_blunders": bs["blunders_pg"],
        "blunder_delta": blunder_delta,
        "top_opening": top_opening,
        "weak_opening": weak_opening,
        "best_move": best_move_obj,
        "headline": headline,
        "next_week_focus": focus_tip,
    }


def render_weekly_digest_markdown(digest: dict[str, Any] | None, username: str) -> str:
    """Render the automated weekly digest as clean Markdown for repo & GitHub Actions Summary."""
    if not digest:
        return f"# Digest Settimanale — {username}\n\nNessuna partita sufficiente per generare il digest.\n"

    elo_str = f"{digest['elo_delta']:+d}" if digest.get("elo_delta") is not None else "N/D"
    acc_str = (
        f"{digest['avg_accuracy']:.1f}% ({digest['acc_delta']:+.1f}% vs mese)"
        if digest.get("avg_accuracy") is not None and digest.get("acc_delta") is not None
        else (f"{digest['avg_accuracy']:.1f}%" if digest.get("avg_accuracy") is not None else "N/D")
    )
    bl_str = (
        f"{digest['blunders_per_game']:.2f}/partita ({digest['blunder_delta']:+.2f} vs mese)"
        if digest.get("blunders_per_game") is not None and digest.get("blunder_delta") is not None
        else "N/D"
    )

    lines = [
        f"# 🗓️ Digest Settimanale Chess Coach — `{username}`",
        "",
        f"**Periodo:** {digest['period_title']}",
        f"**Sommario:** {digest['headline']}",
        "",
        "| Metrica | Valore |",
        "|---|---|",
        f"| Partite giocate | **{digest['games']}** ({digest['wins']}V / {digest['draws']}P / {digest['losses']}S — Score {digest['score_pct']}%) |",
        f"| Variazione Elo | **{elo_str}** ({digest.get('elo_start') or 'N/D'} → {digest.get('elo_end') or 'N/D'}) |",
        f"| Accuratezza media | **{acc_str}** |",
        f"| Blunder / partita | **{bl_str}** |",
    ]
    if digest.get("top_opening"):
        top = digest["top_opening"]
        lines.append(f"| Miglior apertura | **{top['name']}** (`{top['eco']}`) — {top['score_pct']}% su {top['games']} partite |")
    if digest.get("best_move"):
        bm = digest["best_move"]
        lines.append(f"| Colpo della settimana | **{bm['fullmove']}. {bm['san']}** vs {bm['opponent']} ({bm['date']}) |")
    lines.extend([
        "",
        f"### 🎯 Focus per la prossima settimana",
        f"> {digest['next_week_focus']}",
        "",
    ])
    return "\n".join(lines)
