"""Export the Chess.com Longitudinal Analytics & Coaching Suite to a lightweight interactive HTML app.

Features:
- Plain-Italian explanations ("Come leggere questo grafico") on every chart & table across all 8 tabs
- Redesigned mobile-friendly Tab 3 (Strategie & Stile) with visual Prima vs Ora charts and cards
- Reusable smooth-animated SVG chessboard (mountMiniBoard) on EVERY tactic, opening error,
  Top 5 Coach priority, Personal Puzzle, and Tab 8 Chess.com-style Game Review
- Compact JSON FEN+UCI frames (~1.5 MB total instead of 17 MB) for fast mobile loading
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chess

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from chess_coach import config
from chess_coach.analytics.coaching import (
    build_top5_recommendations,
    extract_personal_puzzles,
)
from chess_coach.analytics.longitudinal import (
    compute_error_evolution_table,
    compute_longitudinal_timeseries,
    compute_strategy_shifts,
    compute_style_evolution,
    explain_tactic_italian,
    format_gap_italian,
    get_hall_of_fame_tactics,
)
from chess_coach.analytics.metrics import (
    compute_opening_eco_stats,
    compute_overview_kpis,
    compute_time_and_tilt_analytics,
    detect_tilt_game_urls,
)
from chess_coach.analytics.opening_mistakes import find_recurring_opening_mistakes
from chess_coach.analytics.repertoire_tree import (
    build_opening_explorer_tree,
    compute_weekly_digest,
    render_weekly_digest_markdown,
)
from chess_coach.models import (
    CoachingRecommendation,
    GamePhase,
    GameRecord,
    MoveAnalysis,
    MoveQuality,
    OpeningRecurringMistakeItem,
)
from chess_coach.storage.repository import Repository
from game_review_data import export_all_game_reviews
from game_review_ui import GAME_REVIEW_CSS, GAME_REVIEW_JS
from pwa_assets import generate_pwa_assets


def _short_fen(fen: str) -> str:
    parts = fen.strip().split()
    return " ".join(parts[:4]) if len(parts) >= 4 else fen.strip()


def _build_compact_pv_frames(
    fen_or_epd: str,
    primary_uci: str,
    pv_san: tuple[str, ...],
    *,
    wrong_uci: str = "",
) -> list[dict[str, Any]]:
    """Build compact FEN+UCI frames for client-side animated MiniBoard rendering."""
    normalized = fen_or_epd.strip()
    if len(normalized.split()) == 4:
        normalized = f"{normalized} 0 1"
    board = chess.Board(normalized)

    init_arrows: list[dict[str, str]] = []
    if wrong_uci:
        init_arrows.append({"uci": wrong_uci, "color": "#dc2626"})
    if primary_uci:
        init_arrows.append({"uci": primary_uci, "color": "#16a34a"})

    init_label = (
        "Posizione iniziale (🔴 errore giocato · 🟢 mossa consigliata)"
        if wrong_uci
        else "Posizione iniziale (🟢 mossa giocata)"
    )
    frames: list[dict[str, Any]] = [
        {
            "fen": _short_fen(board.fen()),
            "label": init_label,
            "lastUci": "",
            "arrows": init_arrows,
        }
    ]

    for idx, san in enumerate(pv_san, start=1):
        try:
            mv = board.parse_san(san)
        except ValueError:
            break
        num = board.fullmove_number
        prefix = f"{num}." if board.turn == chess.WHITE else f"{num}..."
        uci = mv.uci()
        board.push(mv)
        frames.append(
            {
                "fen": _short_fen(board.fen()),
                "label": f"Mossa {idx}/{len(pv_san)}: {prefix} {san}",
                "lastUci": uci,
                "arrows": [],
            }
        )
    return frames


def _find_example_board_for_recommendation(
    rec: CoachingRecommendation,
    recurring_openings: list[OpeningRecurringMistakeItem],
    player_moves: list[MoveAnalysis],
    games_by_url: dict[str, GameRecord],
    tilt_urls: set[str],
) -> dict[str, Any] | None:
    """Attach a real chessboard example from the player's games to every Coach recommendation."""
    if rec.related_epd:
        for rm in recurring_openings:
            if rm.epd == rec.related_epd:
                return {
                    "color": rm.player_color,
                    "caption": (
                        f"Esempio reale: in {rm.opening_name} ({rm.eco}, mossa ~{rm.typical_fullmove}) "
                        f"evita {rm.played_move_san} (🔴) e gioca {rm.recommended_move_san} (🟢)."
                    ),
                    "url": rm.sample_game_urls[0] if rm.sample_game_urls else "",
                    "frames": _build_compact_pv_frames(
                        rm.epd,
                        rm.recommended_move_uci,
                        rm.recommended_pv_san if rm.recommended_pv_san else (rm.recommended_move_san,),
                        wrong_uci=rm.played_move_uci,
                    ),
                }

    area_l = (rec.area + " " + rec.title).lower()
    candidates = [
        m
        for m in player_moves
        if m.is_player_move
        and m.best_move_uci
        and m.played_move_uci != m.best_move_uci
        and m.move_quality in (MoveQuality.BLUNDER, MoveQuality.MISTAKE)
    ]

    picked: MoveAnalysis | None = None
    if "presa" in area_l:
        sub = [m for m in candidates if m.hanging_piece]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "matti" in area_l or "matto" in area_l:
        sub = [m for m in player_moves if m.is_player_move and m.missed_mate and m.best_move_uci]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "finale" in area_l:
        sub = [m for m in candidates if m.game_phase == GamePhase.ENDGAME]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "mediogioco" in area_l:
        sub = [m for m in candidates if m.game_phase == GamePhase.MIDDLEGAME]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "apertura" in area_l:
        sub = [m for m in candidates if m.game_phase == GamePhase.OPENING]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "zeitnot" in area_l:
        sub = [m for m in candidates if m.is_zeitnot]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "tilt" in area_l:
        sub = [m for m in candidates if m.game_url in tilt_urls]
        picked = max(sub, key=lambda m: m.cpl, default=None)
    elif "conversione" in area_l:
        sub = [m for m in candidates if m.eval_before_cp >= config.WINNING_ADVANTAGE_CP]
        picked = max(sub, key=lambda m: m.cpl, default=None)

    if picked is None and candidates:
        picked = max(candidates, key=lambda m: m.cpl)
    if picked is None:
        return None

    g = games_by_url.get(picked.game_url)
    opp = g.opponent_username if g else "avversario"
    dt_str = (
        datetime.fromtimestamp(g.end_time, tz=timezone.utc).strftime("%d/%m/%Y")
        if g and g.end_time > 0
        else ""
    )
    pv = picked.pv_san if picked.pv_san else (picked.best_move_san,)
    return {
        "color": picked.mover_color,
        "caption": (
            f"Esempio reale ({dt_str} vs {opp}, mossa {picked.fullmove}): "
            f"hai giocato {picked.played_move_san} (🔴, -{picked.cpl} cp) invece di {picked.best_move_san} (🟢)."
        ),
        "url": picked.game_url,
        "frames": _build_compact_pv_frames(
            picked.fen_before,
            picked.best_move_uci,
            pv,
            wrong_uci=picked.played_move_uci,
        ),
    }


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, (list, tuple)):
        return [_json_safe(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    return obj


def _build_payload(username: str, time_class: str, db_path: Path, reviews_dir: Path) -> dict[str, Any]:
    repo = Repository(db_path)
    time_classes = None if time_class == "all" else [time_class]

    profile = repo.get_profile(username)
    stats = repo.get_stats(username)
    counts = repo.count_games_status(username, time_classes=time_classes)

    games = repo.query_games(username, time_classes=time_classes, rules="chess")
    summaries = repo.get_summaries_for_filter(username, time_classes=time_classes, rules="chess")
    player_moves = repo.get_player_moves_for_filter(username, time_classes=time_classes, rules="chess")
    games_by_url = {g.game_url: g for g in games}

    overview = compute_overview_kpis(games, summaries)
    timeseries = compute_longitudinal_timeseries(games, summaries)
    error_evolution = compute_error_evolution_table(games, summaries)
    strategy_shifts = compute_strategy_shifts(games)
    style_evolution = compute_style_evolution(games, summaries)
    tactics = get_hall_of_fame_tactics(player_moves, games_by_url, limit=30)
    eco_stats = compute_opening_eco_stats(games, summaries)
    recurring_mistakes = find_recurring_opening_mistakes(player_moves, games_by_url)[:25]
    tilt = compute_time_and_tilt_analytics(games, summaries, player_moves)
    tilt_urls = detect_tilt_game_urls(games)
    recommendations = build_top5_recommendations(error_evolution, recurring_mistakes, tilt)
    puzzles = extract_personal_puzzles(player_moves, games_by_url, recurring_mistakes, limit=25)

    elo_compact = [
        {"d": row["date"], "r": row["rating"], "m": row["ma_20"]}
        for row in overview.get("elo_series", [])
        if row.get("rating", 0) > 0
    ]

    clubs_list: list[str] = []
    tournaments_finished = 0
    if profile:
        try:
            raw_clubs = json.loads(profile.clubs_json) if profile.clubs_json else []
            clubs_list = [
                str(c.get("name", c.get("@id", "")))
                for c in raw_clubs[:15]
                if isinstance(c, dict)
            ]
        except json.JSONDecodeError:
            pass
        try:
            raw_t = json.loads(profile.tournaments_json) if profile.tournaments_json else {}
            if isinstance(raw_t, dict):
                tournaments_finished = len(raw_t.get("finished", []))
        except json.JSONDecodeError:
            pass

    tactics_payload = []
    for t in tactics:
        yr = datetime.fromtimestamp(t.end_time, tz=timezone.utc).year if t.end_time > 0 else 0
        dt_str = (
            datetime.fromtimestamp(t.end_time, tz=timezone.utc).strftime("%d/%m/%Y")
            if t.end_time > 0
            else "N/D"
        )
        tactics_payload.append(
            {
                "year": yr,
                "date": dt_str,
                "tag": t.tactic_tag.value,
                "fullmove": t.fullmove,
                "color": t.player_color,
                "played_san": t.played_move_san,
                "second_san": t.second_best_move_san or "N/D",
                "gap_label": format_gap_italian(t.multipv_gap_cp),
                "explanation": explain_tactic_italian(t),
                "eval_before": round(t.eval_before_cp / 100.0, 2),
                "eval_after": round(t.eval_after_cp / 100.0, 2),
                "pv": " ".join(t.pv_san),
                "opponent": t.opponent_username,
                "opp_rating": t.opponent_rating,
                "opening": t.opening_name or t.eco or "N/D",
                "url": t.game_url,
                "frames": _build_compact_pv_frames(
                    t.fen_before,
                    t.played_move_uci,
                    t.pv_san if t.pv_san else (t.played_move_san,),
                ),
            }
        )

    recurring_payload = []
    for rm in recurring_mistakes:
        last_dt = (
            datetime.fromtimestamp(rm.last_seen_timestamp, tz=timezone.utc).strftime("%d/%m/%Y")
            if rm.last_seen_timestamp > 0
            else "N/D"
        )
        recurring_payload.append(
            {
                "epd": rm.epd,
                "eco": rm.eco,
                "opening": rm.opening_name,
                "color": rm.player_color,
                "fullmove": rm.typical_fullmove,
                "wrong_san": rm.played_move_san,
                "wrong_uci": rm.played_move_uci,
                "best_san": rm.recommended_move_san,
                "best_uci": rm.recommended_move_uci,
                "pv": " ".join(rm.recommended_pv_san) if rm.recommended_pv_san else rm.recommended_move_san,
                "occurrences": rm.occurrences,
                "avg_cpl": rm.avg_cpl,
                "impact": rm.total_impact_cpl,
                "winrate": rm.winrate_when_played,
                "last_seen": last_dt,
                "note": rm.corrective_note,
                "samples": list(rm.sample_game_urls),
                "frames": _build_compact_pv_frames(
                    rm.epd,
                    rm.recommended_move_uci,
                    rm.recommended_pv_san if rm.recommended_pv_san else (rm.recommended_move_san,),
                    wrong_uci=rm.played_move_uci,
                ),
            }
        )

    puzzles_payload = []
    for p in puzzles:
        puzzles_payload.append(
            {
                "id": p.puzzle_id,
                "source": p.source_type,
                "fullmove": p.fullmove,
                "color": p.player_color,
                "opening": p.opening_name or p.eco or "N/D",
                "opponent": p.opponent_username or "N/D",
                "fen_before": _short_fen(p.fen_before),
                "wrong_san": p.played_move_san,
                "sol_san": p.solution_move_san,
                "sol_uci": p.solution_move_uci,
                "pv": " ".join(p.solution_pv_san) if p.solution_pv_san else p.solution_move_san,
                "hint": p.hint_text,
                "explanation": p.explanation,
                "url": p.game_url,
                "hidden_frame": [
                    {
                        "fen": _short_fen(p.fen_before),
                        "label": "Trova la mossa migliore (oppure clicca Mostra soluzione)",
                        "lastUci": "",
                        "arrows": [],
                    }
                ],
                "frames": _build_compact_pv_frames(
                    p.fen_before,
                    p.solution_move_uci,
                    p.solution_pv_san if p.solution_pv_san else (p.solution_move_san,),
                    wrong_uci=p.played_move_uci,
                ),
            }
        )

    recs_payload = []
    for r in recommendations:
        recs_payload.append(
            {
                "rank": r.rank,
                "area": r.area,
                "title": r.title,
                "impact": r.estimated_impact_score,
                "evidence": r.evidence_summary,
                "action": r.action_plan,
                "drill": r.drill_description,
                "example_board": _find_example_board_for_recommendation(
                    r,
                    recurring_mistakes,
                    player_moves,
                    games_by_url,
                    tilt_urls,
                ),
            }
        )

    review_index, reviews_embedded, shard_count = export_all_game_reviews(
        username,
        time_class,
        db_path,
        reviews_dir,
        embedded_count=8,
    )

    # Export Opening Explorer tree AFTER export_all_game_reviews (which cleans stale JSON shards)
    opening_tree = build_opening_explorer_tree(db_path, username, time_class=time_class)
    (reviews_dir / "opening_tree.json").write_text(
        json.dumps(opening_tree, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    weekly_digest = compute_weekly_digest(games, summaries, player_moves)

    generated_at = datetime.now(tz=timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    return {
        "meta": {
            "username": username,
            "time_class": time_class,
            "generated_at": generated_at,
            "counts": counts,
            "review_shards": shard_count,
        },
        "weekly_digest": weekly_digest,
        "profile": (
            {
                "name": profile.name or profile.username,
                "username": profile.username,
                "url": profile.url,
                "country": profile.country,
                "followers": profile.followers,
                "avatar": profile.avatar,
                "joined": (
                    datetime.fromtimestamp(profile.joined, tz=timezone.utc).strftime("%d/%m/%Y")
                    if profile.joined > 0
                    else "N/D"
                ),
                "clubs": clubs_list,
                "tournaments_finished": tournaments_finished,
            }
            if profile
            else None
        ),
        "stats": (
            {
                "rapid_last": stats.rapid_last,
                "rapid_best": stats.rapid_best,
                "blitz_last": stats.blitz_last,
                "blitz_best": stats.blitz_best,
                "bullet_last": stats.bullet_last,
                "bullet_best": stats.bullet_best,
                "daily_last": stats.daily_last,
                "daily_best": stats.daily_best,
                "tactics_highest": stats.tactics_highest,
                "puzzle_rush_best": stats.puzzle_rush_best,
            }
            if stats
            else None
        ),
        "overview": {
            "total_games": overview["total_games"],
            "analyzed_games": overview["analyzed_games"],
            "wins": overview["wins"],
            "draws": overview["draws"],
            "losses": overview["losses"],
            "win_pct": overview["win_pct"],
            "draw_pct": overview["draw_pct"],
            "loss_pct": overview["loss_pct"],
            "peak_rating": overview["peak_rating"],
            "peak_date": overview["peak_date"],
            "latest_rating": overview["latest_rating"],
            "performance_rating": overview["performance_rating"],
            "avg_accuracy": overview["avg_accuracy"],
            "avg_acpl": overview["avg_acpl"],
            "color_split": overview["color_split"],
            "result_breakdown": overview["result_breakdown"],
            "elo_series": elo_compact,
        },
        "timeseries": timeseries,
        "error_evolution": [
            {
                "label": e.category_label,
                "baseline_rate": e.baseline_rate,
                "baseline_games": e.baseline_games,
                "recent_rate": e.recent_rate,
                "recent_games": e.recent_games,
                "delta_pct": e.delta_pct,
                "status": e.status.value,
                "unit": e.unit_label,
                "note": e.interpretation,
            }
            for e in error_evolution
        ],
        "strategy_shifts": [
            {
                "type": s.shift_type,
                "eco": s.eco,
                "opening": s.opening_name,
                "color": s.player_color,
                "early": s.early_games,
                "recent": s.recent_games,
                "total": s.total_games,
                "early_wr": s.early_winrate,
                "recent_wr": s.recent_winrate,
                "note": s.summary_note,
                "period": (
                    f"{datetime.fromtimestamp(s.first_seen_ts, tz=timezone.utc).strftime('%Y-%m') if s.first_seen_ts > 0 else 'N/D'}"
                    f" → {datetime.fromtimestamp(s.last_seen_ts, tz=timezone.utc).strftime('%Y-%m') if s.last_seen_ts > 0 else 'N/D'}"
                ),
            }
            for s in strategy_shifts
        ],
        "style_evolution": style_evolution,
        "tactics": tactics_payload,
        "eco_stats": [
            {
                "eco": s.eco,
                "opening": s.opening_name,
                "color": s.player_color,
                "games": s.games_count,
                "win_pct": s.win_pct,
                "draw_pct": s.draw_pct,
                "loss_pct": s.loss_pct,
                "score_pct": s.score_pct,
                "acpl": s.avg_acpl,
                "acc": s.avg_accuracy,
                "elo_delta": s.net_elo_delta,
                "badge": s.classification_badge,
            }
            for s in eco_stats[:80]
        ],
        "recurring_mistakes": recurring_payload,
        "tilt": {
            "avg_time_by_phase": tilt["avg_time_by_phase"],
            "zeitnot_moves": tilt["zeitnot_moves"],
            "zeitnot_blunders": tilt["zeitnot_blunders"],
            "zeitnot_blunder_rate_pct": tilt["zeitnot_blunder_rate_pct"],
            "normal_moves": tilt["normal_moves"],
            "normal_blunders": tilt["normal_blunders"],
            "normal_blunder_rate_pct": tilt["normal_blunder_rate_pct"],
            "heatmap_winrate": tilt["heatmap_winrate"],
            "fresh_stats": tilt["fresh_stats"],
            "tilted_stats": tilt["tilted_stats"],
        },
        "recommendations": recs_payload,
        "puzzles": puzzles_payload,
        "review_index": review_index,
        "reviews_embedded": reviews_embedded,
    }


def _render_html(payload: dict[str, Any]) -> str:
    data_json = json.dumps(_json_safe(payload), ensure_ascii=False).replace("</", "<\\/")
    username = html.escape(str(payload["meta"]["username"]))
    tc = html.escape(str(payload["meta"]["time_class"]).upper())
    gen = html.escape(str(payload["meta"]["generated_at"]))
    analyzed = payload["meta"]["counts"]["analyzed"]
    total = payload["meta"]["counts"]["total"]
    pct = (100.0 * analyzed / total) if total else 0.0

    return f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#0b1120" />
  <meta name="mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="Chess Coach" />
  <link rel="manifest" href="manifest.json" />
  <link rel="apple-touch-icon" href="icons/icon-192.png" />
  <link rel="icon" type="image/png" href="icons/icon-192.png" />
  <title>Chess.com Longitudinal Coach — {username}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet" />
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/chess.js/0.10.3/chess.min.js"></script>
  <style>
    :root {{
      --bg: #f4f6fb;
      --surface: #ffffff;
      --surface-alt: #f8fafc;
      --border: #e5e9f2;
      --text: #0f172a;
      --muted: #64748b;
      --accent: #059669;
      --accent-hover: #047857;
      --accent-soft: #d1fae5;
      --green: #059669;
      --green-soft: #d1fae5;
      --red: #dc2626;
      --red-soft: #fee2e2;
      --amber: #d97706;
      --amber-soft: #fef3c7;
      --shadow: 0 1px 3px rgba(15, 23, 42, 0.05), 0 6px 20px rgba(15, 23, 42, 0.04);
    }}
    body.dark {{
      --bg: #0b1120;
      --surface: #131c31;
      --surface-alt: #0f172a;
      --border: #24324d;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #10b981;
      --accent-hover: #34d399;
      --accent-soft: rgba(16, 185, 129, 0.16);
      --green: #34d399;
      --green-soft: rgba(16, 185, 129, 0.16);
      --red: #f87171;
      --red-soft: rgba(239, 68, 68, 0.16);
      --amber: #fbbf24;
      --amber-soft: rgba(245, 158, 11, 0.16);
      --shadow: 0 4px 24px rgba(0, 0, 0, 0.35);
    }}
    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    body {{
      margin: 0;
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      overflow-x: hidden;
    }}
    .wrap {{ max-width: 1280px; margin: 0 auto; padding: 12px 12px 56px; }}
    header {{
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 10px; padding: 14px 16px;
      background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
      color: #f8fafc;
      border-radius: 16px; margin-bottom: 12px;
      box-shadow: var(--shadow);
    }}
    header h1 {{ margin: 0; font-size: 1.15rem; font-weight: 800; letter-spacing: -0.02em; }}
    header h1 code {{ background: rgba(16,185,129,0.22); color: #6ee7b7; padding: 2px 7px; border-radius: 6px; font-size: 0.9em; }}
    .meta {{ color: var(--muted); font-size: 0.82rem; margin-top: 2px; }}
    header .meta {{ color: #94a3b8; }}
    .header-right {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; width: 100%; justify-content: space-between; }}
    .btn {{
      background: var(--surface-alt); color: var(--text); border: 1px solid var(--border);
      border-radius: 10px; padding: 9px 14px; font-size: 0.86rem; cursor: pointer; font-weight: 600;
      min-height: 40px; transition: transform 0.08s ease, border-color 0.15s ease, background 0.15s ease;
    }}
    .btn:active {{ transform: scale(0.97); }}
    .btn:hover {{ border-color: var(--accent); }}
    .btn.active, .btn.primary {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
    header .btn {{ background: rgba(255,255,255,0.1); color: #f8fafc; border-color: rgba(255,255,255,0.18); min-height: 36px; padding: 6px 12px; font-size: 0.8rem; }}
    nav.tabs {{
      position: sticky; top: 8px; z-index: 30;
      display: flex; flex-wrap: nowrap; gap: 6px; margin-bottom: 14px;
      background: var(--surface); padding: 6px; border-radius: 14px; border: 1px solid var(--border);
      box-shadow: var(--shadow);
      overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none;
    }}
    nav.tabs::-webkit-scrollbar {{ display: none; }}
    nav.tabs button {{
      flex: 0 0 auto; white-space: nowrap;
      border: 0; background: transparent; color: var(--muted); padding: 9px 13px;
      border-radius: 10px; cursor: pointer; font-weight: 600; font-size: 0.83rem; min-height: 38px;
    }}
    nav.tabs button.active {{ background: var(--accent); color: #fff; box-shadow: 0 2px 8px rgba(5,150,105,0.28); }}
    .panel {{ display: none; animation: fadeIn 0.18s ease; }}
    .panel.active {{ display: block; }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: translateY(0); }} }}
    .grid {{ display: grid; gap: 12px; }}
    .grid > * {{ min-width: 0; }}
    .g-2 {{ grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }}
    .g-4 {{ grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }}
    .g-5 {{ grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); }}
    .card {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 14px;
      box-shadow: var(--shadow); min-width: 0; max-width: 100%; overflow-wrap: break-word;
    }}
    .kpi-label {{ color: var(--muted); font-size: 0.7rem; text-transform: uppercase; letter-spacing: .05em; font-weight: 700; }}
    .kpi-val {{ font-size: 1.35rem; font-weight: 800; margin-top: 3px; letter-spacing: -0.02em; }}
    .kpi-sub {{ color: var(--muted); font-size: 0.76rem; margin-top: 2px; }}
    .section-title {{ margin: 18px 0 8px; font-size: 1rem; font-weight: 800; letter-spacing: -0.01em; }}
    .table-wrap {{ overflow-x: auto; -webkit-overflow-scrolling: touch; border-radius: 10px; border: 1px solid var(--border); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }}
    th {{ background: var(--surface-alt); font-weight: 700; color: var(--muted); font-size: 0.75rem; text-transform: uppercase; letter-spacing: .03em; }}
    tr:last-child td {{ border-bottom: 0; }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; }}
    .b-green {{ background: var(--green-soft); color: var(--green); }}
    .b-red {{ background: var(--red-soft); color: var(--red); }}
    .b-amber {{ background: var(--amber-soft); color: var(--amber); }}
    .b-gray {{ background: var(--surface-alt); color: var(--muted); }}
    .chart {{ width: 100%; min-height: 260px; }}
    details.item {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
      margin-bottom: 12px; overflow: hidden; box-shadow: var(--shadow);
    }}
    details.item > summary {{
      padding: 13px 15px; cursor: pointer; font-weight: 700; list-style: none;
      background: var(--surface-alt); font-size: 0.9rem; line-height: 1.35;
      border-bottom: 1px solid transparent;
    }}
    details.item[open] > summary {{ border-bottom-color: var(--border); }}
    details.item .body {{
      padding: 14px; display: grid; grid-template-columns: minmax(250px, 340px) 1fr; gap: 16px;
      align-items: start;
    }}
    .stepper {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px; margin-top: 10px; }}
    .stepper button {{ padding: 10px 4px; font-size: 0.78rem; min-height: 44px; border-radius: 10px; white-space: nowrap; }}
    .step-label {{ font-size: 0.8rem; color: var(--accent); margin-top: 8px; font-weight: 700; text-align: center; }}
    .callout {{ padding: 11px 13px; border-radius: 10px; margin: 8px 0; font-size: 0.86rem; line-height: 1.45; }}
    .c-err {{ background: var(--red-soft); border-left: 4px solid var(--red); }}
    .c-ok {{ background: var(--green-soft); border-left: 4px solid var(--green); }}
    .c-info {{ background: var(--accent-soft); border-left: 4px solid var(--accent); }}
    .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }}
    select, input[type=text] {{
      padding: 9px 12px; border-radius: 10px; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); font-size: 0.88rem; min-height: 42px;
    }}
    a {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
    a:hover {{ text-decoration: underline; }}
    code {{ font-family: "JetBrains Mono", ui-monospace, monospace; background: var(--surface-alt); padding: 2px 6px; border-radius: 5px; font-size: 0.82em; }}
    .profile-head {{ display: flex; gap: 12px; align-items: center; margin-bottom: 12px; }}
    .avatar {{ width: 60px; height: 60px; border-radius: 50%; object-fit: cover; border: 2px solid var(--accent); }}
    .progress-bar {{ width: 130px; height: 7px; background: rgba(255,255,255,0.18); border-radius: 999px; overflow: hidden; }}
    .progress-fill {{ height: 100%; background: #10b981; width: {pct:.1f}%; }}
    .modal-backdrop {{
      display: none; position: fixed; inset: 0; background: rgba(15,23,42,0.65); z-index: 90;
      align-items: center; justify-content: center; padding: 14px;
    }}
    .modal-backdrop.open {{ display: flex; }}
    .modal-card {{
      background: var(--surface); color: var(--text); border: 1px solid var(--border);
      border-radius: 16px; max-width: 520px; width: 100%; padding: 18px; box-shadow: 0 20px 50px rgba(0,0,0,0.35);
    }}
    @media (max-width: 720px) {{
      .wrap {{ padding: 8px 8px 48px; }}
      header {{ padding: 12px 14px; border-radius: 14px; }}
      header h1 {{ font-size: 1.05rem; }}
      details.item .body {{ grid-template-columns: 1fr; padding: 12px; gap: 12px; }}
      .g-5, .g-4 {{ grid-template-columns: repeat(2, 1fr); gap: 8px; }}
      .g-2 {{ grid-template-columns: 1fr; }}
      .card {{ padding: 12px; }}
      .kpi-val {{ font-size: 1.2rem; }}
      .chart {{ min-height: 230px; }}
      .controls select, .controls input[type=text] {{ width: 100%; }}
    }}
    @media (min-width: 721px) {{
      .header-right {{ width: auto; justify-content: flex-end; }}
    }}
    __GAME_REVIEW_CSS__
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>♟️ Chess.com Longitudinal Coach — <code>{username}</code></h1>
        <div class="meta">Cadenza: <b>{tc}</b> · Snapshot generato il {gen} · Stockfish 19 ARM64</div>
      </div>
      <div class="header-right">
        <div>
          <div style="font-size:0.74rem;color:#cbd5e1;margin-bottom:3px;">Analizzate: <b style="color:#fff">{analyzed}/{total}</b> ({pct:.1f}%)</div>
          <div class="progress-bar"><div class="progress-fill"></div></div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          <button class="btn" id="pwaInstallBtn" style="display:none;background:rgba(59,130,246,0.28);border-color:rgba(59,130,246,0.55)">📲 Installa App</button>
          <button class="btn" id="syncOpenBtn" style="background:rgba(16,185,129,0.28);border-color:rgba(16,185,129,0.55)">🔄 Aggiorna</button>
          <button class="btn" id="prefsOpenBtn">🎨 Aspetto</button>
        </div>
      </div>
    </header>

    <div class="modal-backdrop" id="prefsModal">
      <div class="modal-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
          <h3 style="margin:0;font-size:1.05rem">🎨 Personalizza Scacchiera &amp; App</h3>
          <button class="btn" id="prefsCloseBtn" style="min-height:32px;padding:4px 10px">✕</button>
        </div>
        <div style="display:flex;gap:8px;margin-bottom:12px">
          <button class="btn" id="themeBtn" style="flex:1">🌙 Tema Scuro</button>
          <button class="btn" id="globalSoundBtn" style="flex:1">🔊 Suoni ON</button>
        </div>
        <div style="font-size:0.82rem;font-weight:700;color:var(--muted)">Tema Scacchiera (applicato ovunque):</div>
        <div class="theme-swatches" id="boardThemeSwatches">
          <button class="theme-swatch" data-bt="chesscom">
            <span class="swatch-mini"><span style="background:#ebecd0"></span><span style="background:#779556"></span><span style="background:#779556"></span><span style="background:#ebecd0"></span></span>
            Verde Chess.com
          </button>
          <button class="theme-swatch" data-bt="wood">
            <span class="swatch-mini"><span style="background:#f0d9b5"></span><span style="background:#b58863"></span><span style="background:#b58863"></span><span style="background:#f0d9b5"></span></span>
            Legno Torneo
          </button>
          <button class="theme-swatch" data-bt="ice">
            <span class="swatch-mini"><span style="background:#dee3e6"></span><span style="background:#8ca2ad"></span><span style="background:#8ca2ad"></span><span style="background:#dee3e6"></span></span>
            Blu Ghiaccio
          </button>
          <button class="theme-swatch" data-bt="oled">
            <span class="swatch-mini"><span style="background:#475569"></span><span style="background:#1e293b"></span><span style="background:#1e293b"></span><span style="background:#475569"></span></span>
            Notte OLED
          </button>
        </div>
        <div class="callout c-info" style="margin-top:12px;margin-bottom:0">
          📱 <b>Modalità App Nativa (PWA):</b> su Android Chrome tocca il menu <b>⋮ → Aggiungi a schermata Home</b> (o il tasto <b>📲 Installa App</b> in alto) per aprirla a schermo intero come un'app nativa!
        </div>
      </div>
    </div>

    <div class="modal-backdrop" id="syncModal">
      <div class="modal-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
          <h3 style="margin:0;font-size:1.05rem">🔄 Aggiorna Nuove Partite (Cloud 24/7)</h3>
          <button class="btn" id="syncCloseBtn" style="min-height:32px;padding:4px 10px">✕</button>
        </div>
        <div class="callout c-info" style="margin-top:0">
          <b>Funziona anche a PC spento!</b> GitHub Actions controlla automaticamente Chess.com ogni <b>6 ore</b>, scarica solo le nuove partite, le analizza con Stockfish + commenti Coach AI e aggiorna tutte le statistiche del sito.
        </div>
        <p style="font-size:0.84rem;margin:8px 0"><b>Avvio immediato:</b> puoi far partire l'aggiornamento adesso in 1 clic.</p>
        <div style="margin:10px 0">
          <label style="font-size:0.78rem;color:var(--muted);display:block;margin-bottom:4px">
            Opzionale (1-Click diretto da qui): incolla un GitHub Fine-Grained Token (solo permesso <code>Actions: Read &amp; write</code> su <code>chess-coach-dashboard</code> — salvato solo sul tuo dispositivo):
          </label>
          <input type="password" id="ghPatInput" placeholder="github_pat_..." style="width:100%;padding:9px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface-alt);color:var(--text)" />
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">
          <button class="btn primary" id="syncDispatchBtn" style="flex:1">⚡ Avvia Sync + Stockfish Ora</button>
          <a class="btn" href="https://github.com/depgiuseppe/chess-coach-dashboard/actions/workflows/update-games.yml" target="_blank" style="flex:1;text-align:center;display:flex;align-items:center;justify-content:center">Apri su GitHub Actions ↗</a>
        </div>
        <div id="syncStatusBox" style="margin-top:10px;font-size:0.83rem"></div>
      </div>
    </div>

    <nav class="tabs" id="tabNav">
      <button class="active" data-tab="t1">1. Profilo</button>
      <button data-tab="t2">2. Evoluzione &amp; Errori</button>
      <button data-tab="t3">3. Strategie &amp; Stile</button>
      <button data-tab="t4">4. Hall of Fame Tattiche</button>
      <button data-tab="t5">5. Aperture &amp; Correzioni</button>
      <button data-tab="t6">6. Tempo &amp; Tilt</button>
      <button data-tab="t7">7. Coach &amp; Puzzle</button>
      <button data-tab="t8">8. 🎬 Revisione Partita</button>
    </nav>

    <section class="panel active" id="t1"></section>
    <section class="panel" id="t2"></section>
    <section class="panel" id="t3"></section>
    <section class="panel" id="t4"></section>
    <section class="panel" id="t5"></section>
    <section class="panel" id="t6"></section>
    <section class="panel" id="t7"></section>
    <section class="panel" id="t8"></section>
  </div>

  <script>
    const DATA = {data_json};
    const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
    const fmt = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v)) ? "N/D" : Number(v).toFixed(d);

    let dark = (localStorage.getItem("cc_dark") === "1");
    document.body.classList.toggle("dark", dark);
    const savedBoardTheme = localStorage.getItem("cc_board_theme") || "chesscom";
    document.body.dataset.boardTheme = savedBoardTheme;

    const layoutBase = () => ({{
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: {{ color: dark ? "#e2e8f0" : "#0f172a", size: 12 }},
      margin: {{ l: 44, r: 14, t: 18, b: 40 }},
      legend: {{ orientation: "h", y: -0.22 }},
      xaxis: {{ gridcolor: dark ? "#334155" : "#e2e8f0" }},
      yaxis: {{ gridcolor: dark ? "#334155" : "#e2e8f0" }},
    }});

    // --- PREFERENCES MODAL (UI Theme + 4 Board Themes + Sound + PWA Install) ---
    (() => {{
      const pModal = document.getElementById("prefsModal");
      const themeBtn = document.getElementById("themeBtn");
      const soundBtn = document.getElementById("globalSoundBtn");
      const updatePrefsUi = () => {{
        themeBtn.textContent = dark ? "☀️ Tema Chiaro" : "🌙 Tema Scuro";
        const sndOn = (localStorage.getItem("cc_sound") !== "off");
        soundBtn.textContent = sndOn ? "🔊 Suoni ON" : "🔇 Suoni OFF";
        const curBt = document.body.dataset.boardTheme || "chesscom";
        document.querySelectorAll("#boardThemeSwatches .theme-swatch").forEach((s) => {{
          s.classList.toggle("active", s.dataset.bt === curBt);
        }});
      }};
      document.getElementById("prefsOpenBtn").onclick = () => {{ updatePrefsUi(); pModal.classList.add("open"); }};
      document.getElementById("prefsCloseBtn").onclick = () => pModal.classList.remove("open");
      pModal.onclick = (e) => {{ if (e.target === pModal) pModal.classList.remove("open"); }};
      themeBtn.onclick = () => {{
        dark = !dark;
        localStorage.setItem("cc_dark", dark ? "1" : "0");
        document.body.classList.toggle("dark", dark);
        updatePrefsUi();
        renderAllCharts();
      }};
      soundBtn.onclick = () => {{
        grSoundOn = !grSoundOn;
        localStorage.setItem("cc_sound", grSoundOn ? "on" : "off");
        const tab8Snd = document.getElementById("grSound");
        if (tab8Snd) tab8Snd.textContent = grSoundOn ? "🔊 Suono ON" : "🔇 Suono OFF";
        updatePrefsUi();
      }};
      document.querySelectorAll("#boardThemeSwatches .theme-swatch").forEach((s) => {{
        s.onclick = () => {{
          document.body.dataset.boardTheme = s.dataset.bt;
          localStorage.setItem("cc_board_theme", s.dataset.bt);
          updatePrefsUi();
        }};
      }});
      updatePrefsUi();

      // PWA install prompt & Service Worker registration
      let deferredPrompt = null;
      const installBtn = document.getElementById("pwaInstallBtn");
      window.addEventListener("beforeinstallprompt", (e) => {{
        e.preventDefault();
        deferredPrompt = e;
        installBtn.style.display = "inline-flex";
      }});
      installBtn.onclick = async () => {{
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        try {{ await deferredPrompt.userChoice; }} catch (e) {{}}
        deferredPrompt = null;
        installBtn.style.display = "none";
      }};
      if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {{
        navigator.serviceWorker.register("./sw.js").catch(() => {{}});
      }}
    }})();

    // --- CLOUD UPDATE MODAL (GitHub Actions workflow_dispatch) ---
    (() => {{
      const modal = document.getElementById("syncModal");
      const patInput = document.getElementById("ghPatInput");
      const statusBox = document.getElementById("syncStatusBox");
      const savedPat = localStorage.getItem("cc_gh_pat") || "";
      if (savedPat) patInput.value = savedPat;

      document.getElementById("syncOpenBtn").onclick = () => modal.classList.add("open");
      document.getElementById("syncCloseBtn").onclick = () => modal.classList.remove("open");
      modal.onclick = (e) => {{ if (e.target === modal) modal.classList.remove("open"); }};

      document.getElementById("syncDispatchBtn").onclick = async () => {{
        const pat = patInput.value.trim();
        if (!pat) {{
          statusBox.innerHTML = `<div class="callout c-info">Nessun token inserito: clicca <b>Apri su GitHub Actions ↗</b> e premi <i>Run workflow</i> (oppure incolla un Fine-Grained Token sopra per l'avvio 1-click da qui).</div>`;
          return;
        }}
        localStorage.setItem("cc_gh_pat", pat);
        statusBox.innerHTML = `<div class="callout c-info">⏳ Invio richiesta a GitHub Actions...</div>`;
        try {{
          const resp = await fetch("https://api.github.com/repos/depgiuseppe/chess-coach-dashboard/actions/workflows/update-games.yml/dispatches", {{
            method: "POST",
            headers: {{
              "Accept": "application/vnd.github+json",
              "Authorization": `Bearer ${{pat}}`,
              "Content-Type": "application/json",
            }},
            body: JSON.stringify({{ ref: "main" }}),
          }});
          if (resp.status === 204) {{
            statusBox.innerHTML = `<div class="callout c-ok">✅ <b>Aggiornamento cloud avviato!</b> Stockfish sta controllando Chess.com e analizzando eventuali nuove partite. Controllo stato...</div>`;
            const poll = async (tries) => {{
              if (tries > 24) return;
              try {{
                const r2 = await fetch("https://api.github.com/repos/depgiuseppe/chess-coach-dashboard/actions/workflows/update-games.yml/runs?per_page=1", {{
                  headers: {{ "Accept": "application/vnd.github+json", "Authorization": `Bearer ${{pat}}` }}
                }});
                const d2 = await r2.json();
                const run = (d2.workflow_runs || [])[0];
                if (run) {{
                  if (run.status === "completed") {{
                    statusBox.innerHTML = run.conclusion === "success"
                      ? `<div class="callout c-ok">🏆 <b>Completato!</b> Nuove partite analizzate e pubblicate. <button class="btn primary" onclick="location.reload()">Ricarica Pagina</button></div>`
                      : `<div class="callout c-err">⚠️ Stato finale: ${{esc(run.conclusion)}}. <a href="${{esc(run.html_url)}}" target="_blank">Vedi log ↗</a></div>`;
                    return;
                  }}
                  statusBox.innerHTML = `<div class="callout c-info">⏳ Stato GitHub Actions: <b>${{esc(run.status)}}</b> · <a href="${{esc(run.html_url)}}" target="_blank">Segui live ↗</a></div>`;
                }}
              }} catch (e) {{}}
              setTimeout(() => poll(tries + 1), 8000);
            }};
            setTimeout(() => poll(0), 4000);
          }} else {{
            const txt = await resp.text();
            statusBox.innerHTML = `<div class="callout c-err">Errore GitHub API (HTTP ${{resp.status}}): ${{esc(txt.slice(0, 180))}}</div>`;
          }}
        }} catch (err) {{
          statusBox.innerHTML = `<div class="callout c-err">Errore di rete: ${{esc(err.message)}}</div>`;
        }}
      }};
    }})();

    const tabBtns = document.querySelectorAll("#tabNav button");
    tabBtns.forEach((btn) => {{
      btn.onclick = () => {{
        tabBtns.forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(btn.dataset.tab).classList.add("active");
        setTimeout(() => document.querySelectorAll(".chart").forEach((el) => {{ try {{ Plotly.Plots.resize(el); }} catch(e) {{}} }}), 40);
      }};
    }});

    __GAME_REVIEW_JS__

    // --- TAB 1: PROFILO + DIGEST SETTIMANALE ---
    function buildTab1() {{
      const p = DATA.profile, st = DATA.stats, ov = DATA.overview, dg = DATA.weekly_digest;
      let htmlStr = "";
      if (dg) {{
        const eloSign = dg.elo_delta > 0 ? "+" : "";
        const accDeltaStr = dg.acc_delta !== null ? ` (${{dg.acc_delta >= 0 ? "+" : ""}}${{fmt(dg.acc_delta)}}% vs mese)` : "";
        const blDeltaStr = dg.blunder_delta !== null ? ` (${{dg.blunder_delta >= 0 ? "+" : ""}}${{fmt(dg.blunder_delta, 2)}} vs mese)` : "";
        htmlStr += `<div class="digest-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div>
              <div class="kpi-label" style="color:var(--accent)">🗓️ Digest Settimanale Automatico · ${{esc(dg.period_title)}}</div>
              <div style="font-size:1.05rem;font-weight:800;margin-top:2px">${{esc(dg.headline)}}</div>
            </div>
            ${{dg.best_move ? `<button class="btn primary" id="dgOpenBestBtn" style="min-height:36px;padding:6px 12px;font-size:0.8rem">🎬 Revisiona colpo settimana (${{dg.best_move.fullmove}}. ${{esc(dg.best_move.san)}})</button>` : ""}}
          </div>
          <div class="digest-grid">
            <div class="digest-kpi"><div class="kpi-label">Partite / Score</div><div style="font-size:1.15rem;font-weight:800">${{dg.games}} (${{fmt(dg.score_pct)}}%)</div><div class="kpi-sub">${{dg.wins}}V · ${{dg.draws}}P · ${{dg.losses}}S</div></div>
            <div class="digest-kpi"><div class="kpi-label">Variazione Elo</div><div style="font-size:1.15rem;font-weight:800;color:${{dg.elo_delta >= 0 ? "var(--green)" : "var(--red)"}}">${{eloSign}}${{dg.elo_delta}}</div><div class="kpi-sub">${{dg.elo_start ?? "N/D"}} → ${{dg.elo_end ?? "N/D"}}</div></div>
            <div class="digest-kpi"><div class="kpi-label">Accuratezza</div><div style="font-size:1.15rem;font-weight:800">${{fmt(dg.avg_accuracy)}}%</div><div class="kpi-sub">${{esc(accDeltaStr || "media settimana")}}</div></div>
            <div class="digest-kpi"><div class="kpi-label">Blunder / Partita</div><div style="font-size:1.15rem;font-weight:800">${{fmt(dg.blunders_per_game, 2)}}</div><div class="kpi-sub">${{esc(blDeltaStr || "media settimana")}}</div></div>
          </div>
          <div class="callout c-info" style="margin:6px 0 0 0">🎯 <b>Focus prossima settimana:</b> ${{esc(dg.next_week_focus)}}${{dg.top_opening ? ` · 🏆 <b>Top apertura:</b> ${{esc(dg.top_opening.name)}} (${{fmt(dg.top_opening.score_pct)}}% su ${{dg.top_opening.games}} part.)` : ""}}</div>
        </div>`;
      }}
      if (p) {{
        htmlStr += `<div class="card"><div class="profile-head">
          ${{p.avatar ? `<img class="avatar" src="${{esc(p.avatar)}}" alt="avatar"/>` : ""}}
          <div><div style="font-size:1.15rem;font-weight:800">${{esc(p.name)}} (<code>${{esc(p.username)}}</code>)</div>
          <div class="meta">Paese: ${{esc(p.country || "N/D")}} · Follower: ${{p.followers}} · Iscritto dal: ${{esc(p.joined)}} · <a href="${{esc(p.url)}}" target="_blank">Profilo Chess.com ↗</a></div></div>
        </div>`;
        if (st) {{
          htmlStr += `<div class="grid g-5">
            <div class="card"><div class="kpi-label">Rapid</div><div class="kpi-val">${{st.rapid_last ?? "N/D"}}</div><div class="kpi-sub">Record: ${{st.rapid_best ?? "N/D"}}</div></div>
            <div class="card"><div class="kpi-label">Blitz</div><div class="kpi-val">${{st.blitz_last ?? "N/D"}}</div><div class="kpi-sub">Record: ${{st.blitz_best ?? "N/D"}}</div></div>
            <div class="card"><div class="kpi-label">Bullet</div><div class="kpi-val">${{st.bullet_last ?? "N/D"}}</div><div class="kpi-sub">Record: ${{st.bullet_best ?? "N/D"}}</div></div>
            <div class="card"><div class="kpi-label">Daily</div><div class="kpi-val">${{st.daily_last ?? "N/D"}}</div><div class="kpi-sub">Record: ${{st.daily_best ?? "N/D"}}</div></div>
            <div class="card"><div class="kpi-label">Tactics / Rush</div><div class="kpi-val">${{st.tactics_highest ?? "N/D"}}</div><div class="kpi-sub">Rush: ${{st.puzzle_rush_best ?? "N/D"}}</div></div>
          </div>`;
        }}
        htmlStr += `</div>`;
      }}

      htmlStr += `<div class="section-title">Riepilogo Partite (${{esc(DATA.meta.time_class.toUpperCase())}})</div>
      <div class="chart-guide">
        💡 <b>Cosa sono questi numeri:</b> <b>Performance Elo</b> stima la tua forza reale contro gli avversari incontrati. <b>Acc %</b> (Accuratezza, da 0 a 100%) indica quanto ti avvicini a Stockfish (più alta = meglio). <b>ACPL</b> sono i centesimi di pedone persi in media a mossa (più basso = meglio: &lt;35 ottimo, 35–60 solido).
      </div>
      <div class="grid g-5">
        <div class="card"><div class="kpi-label">Partite Totali</div><div class="kpi-val">${{ov.total_games}}</div><div class="kpi-sub">Standard chess</div></div>
        <div class="card"><div class="kpi-label">Analizzate Stockfish</div><div class="kpi-val">${{ov.analyzed_games}}</div><div class="kpi-sub">100% archivio</div></div>
        <div class="card"><div class="kpi-label">W / D / L</div><div class="kpi-val">${{ov.wins}} / ${{ov.draws}} / ${{ov.losses}}</div><div class="kpi-sub">Vittorie: ${{fmt(ov.win_pct)}}%</div></div>
        <div class="card"><div class="kpi-label">Picco Elo</div><div class="kpi-val">${{ov.peak_rating ?? "N/D"}}</div><div class="kpi-sub">${{esc(ov.peak_date)}}</div></div>
        <div class="card"><div class="kpi-label">Performance Elo</div><div class="kpi-val">${{ov.performance_rating ?? "N/D"}}</div><div class="kpi-sub">Acc: ${{fmt(ov.avg_accuracy)}}% · ACPL: ${{fmt(ov.avg_acpl)}}</div></div>
      </div>

      <div class="card" style="margin-top:14px">
        <div class="section-title" style="margin-top:0">Curva Elo Storica</div>
        <div class="chart-guide">💡 <b>Come leggerlo:</b> la linea blu sottile segue l'Elo di ogni partita; la <b>linea arancione</b> è la media mobile sulle ultime 20 partite e ti mostra la vera tendenza di crescita (senza il rumore delle singole giornate storte).</div>
        <div id="chart_elo" class="chart"></div>
      </div>

      <div class="grid g-2" style="margin-top:14px">
        <div class="card">
          <div class="section-title" style="margin-top:0">Come Finiscono le Tue Partite</div>
          <div class="chart-guide">💡 <b>Come leggerlo:</b> mostra se vinci o perdi più spesso per scacco matto, abbandono (<code>resigned</code>) o scadere del tempo (<code>timeout</code>). Tanti <code>timeout</code> indicano che devi gestire meglio l'orologio.</div>
          <div id="chart_res" class="chart"></div>
        </div>
        <div class="card">
          <div class="section-title" style="margin-top:0">Confronto Bianco vs Nero</div>
          <div class="chart-guide">💡 <b>Come leggerlo:</b> confronta il tuo rendimento con i pezzi bianchi e neri. Di solito con il Bianco si fa ~5% in più; se lo scarto è maggiore conviene rinforzare le aperture col Nero.</div>
          <div class="table-wrap"><table>
            <thead><tr><th>Colore</th><th>Partite</th><th>W %</th><th>D %</th><th>L %</th><th>Perf Elo</th><th>Acc %</th><th>ACPL</th></tr></thead>
            <tbody>
              ${{["white", "black"].map((c) => {{
                const s = ov.color_split[c] || {{}};
                return `<tr><td>${{c === "white" ? "⚪ Bianco" : "⚫ Nero"}}</td><td>${{s.games ?? 0}}</td><td>${{fmt(s.win_pct)}}</td><td>${{fmt(s.draw_pct)}}</td><td>${{fmt(s.loss_pct)}}</td><td>${{s.perf_rating ?? "N/D"}}</td><td>${{fmt(s.avg_accuracy)}}</td><td>${{fmt(s.avg_acpl)}}</td></tr>`;
              }}).join("")}}
            </tbody>
          </table></div>
          ${{p && (p.clubs.length || p.tournaments_finished) ? `<p class="meta" style="margin-top:12px"><b>Club:</b> ${{p.clubs.length}} · <b>Tornei conclusi:</b> ${{p.tournaments_finished}}</p>` : ""}}
        </div>
      </div>`;
      document.getElementById("t1").innerHTML = htmlStr;
      const dgBtn = document.getElementById("dgOpenBestBtn");
      if (dgBtn && DATA.weekly_digest && DATA.weekly_digest.best_move) {{
        dgBtn.onclick = () => {{
          const bm = DATA.weekly_digest.best_move;
          const approxPly = Math.max(1, (bm.fullmove - 1) * 2 + (bm.color === "white" ? 1 : 2));
          if (window.openGameReviewByUrl) window.openGameReviewByUrl(bm.url, approxPly);
        }};
      }}
    }}

    // --- TAB 2: EVOLUZIONE & ERRORI ---
    let t2Mode = "quarter";
    function buildTab2() {{
      const statusIt = {{
        RESOLVED: "🟢 Risolto",
        IMPROVING: "🟡 In miglioramento",
        STABLE: "⚪ Stabile",
        REGRESSING: "🔴 Da migliorare",
      }};
      const rows = DATA.error_evolution.map((e) => {{
        const cls = e.status === "RESOLVED" ? "b-green" : (e.status === "IMPROVING" ? "b-amber" : (e.status === "REGRESSING" ? "b-red" : "b-gray"));
        return `<tr>
          <td><b>${{esc(e.label)}}</b></td>
          <td>${{fmt(e.baseline_rate, 2)}}</td>
          <td>${{fmt(e.recent_rate, 2)}}</td>
          <td><b>${{e.delta_pct >= 0 ? "+" : ""}}${{fmt(e.delta_pct, 1)}}%</b></td>
          <td><span class="badge ${{cls}}">${{statusIt[e.status] || esc(e.status)}}</span></td>
          <td>${{esc(e.unit)}}</td>
          <td>${{esc(e.note)}}</td>
        </tr>`;
      }}).join("");

      document.getElementById("t2").innerHTML = `
        <div class="controls">
          <button class="btn active" id="btnQ">Per Trimestre (calendario)</button>
          <button class="btn" id="btnB">Per Blocchi da 200 Partite</button>
        </div>
        <div class="grid g-2">
          <div class="card">
            <div class="section-title" style="margin-top:0">Accuratezza Media nel Tempo (%)</div>
            <div class="chart-guide">💡 <b>Più la linea sale, più stai giocando preciso.</b> Misura quanto le tue mosse si avvicinano alle migliori mosse di Stockfish (scala 0–100%).</div>
            <div id="chart_acc" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Precisione per Fase di Gioco (ACPL)</div>
            <div class="chart-guide">💡 <b>Qui più in basso è meglio!</b> Ogni linea mostra quanti centesimi di pedone perdi in media in <b>Apertura</b> (verde), <b>Mediogioco</b> (blu) e <b>Finale</b> (rosso). La linea più alta indica la fase su cui lavorare di più.</div>
            <div id="chart_acpl" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Errori Gravi (Blunder) per Partita</div>
            <div class="chart-guide">💡 <b>Più basse le barre, meglio giochi.</b> Le barre sono i blunder totali a partita (errori da &gt;2 pedoni). La linea arancione isola solo quelli commessi in <b>Zeitnot</b> (con &lt;30s sull'orologio).</div>
            <div id="chart_bl" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Capacità di Chiudere (+3.0) e Difendersi (-3.0)</div>
            <div class="chart-guide">💡 <b>Verde (Conversione +3.0):</b> quante volte vinci davvero quando sei avanti di almeno 3 pedoni. <b>Viola (Salvataggio -3.0):</b> quante volte riesci a pattare o rimontare quando sei sotto di almeno 3 pedoni. Più alte = meglio!</div>
            <div id="chart_cs" class="chart"></div>
          </div>
        </div>
        <div class="card" style="margin-top:14px">
          <div class="section-title" style="margin-top:0">Errori Risolti vs Persistenti (Prime 200 vs Ultime 200 partite)</div>
          <div class="chart-guide">💡 <b>Come leggere la tabella:</b> confrontiamo automaticamente le tue prime 200 partite (<b>Inizio</b>) con le ultime 200 (<b>Oggi</b>). <b>🟢 Risolto</b> = calo ≥35% · <b>🟡 In miglioramento</b> = calo tra 15% e 35% · <b>⚪ Stabile</b> = invariato · <b>🔴 Da migliorare</b> = errore in aumento!</div>
          <div class="table-wrap"><table>
            <thead><tr><th>Categoria di Errore</th><th>Inizio</th><th>Oggi</th><th>Variazione</th><th>Stato</th><th>Unità</th><th>Significato</th></tr></thead>
            <tbody>${{rows || `<tr><td colspan="7">Servono almeno 2 partite analizzate.</td></tr>`}}</tbody>
          </table></div>
        </div>`;

      document.getElementById("btnQ").onclick = () => {{
        t2Mode = "quarter";
        document.getElementById("btnQ").classList.add("active");
        document.getElementById("btnB").classList.remove("active");
        renderTab2Charts();
      }};
      document.getElementById("btnB").onclick = () => {{
        t2Mode = "block";
        document.getElementById("btnB").classList.add("active");
        document.getElementById("btnQ").classList.remove("active");
        renderTab2Charts();
      }};
    }}

    // --- TAB 3: STRATEGIE & STILE (COMPLETELY REDESIGNED FOR CLARITY) ---
    function buildTab3() {{
      document.getElementById("t3").innerHTML = `
        <div class="card">
          <div class="section-title" style="margin-top:0">Come è Cambiato il Tuo Repertorio di Aperture</div>
          <div class="chart-guide">
            💡 <b>Cosa significano le 3 etichette (confronto tra la prima parte della tua storia e le ultime 200 partite):</b><br/>
            • <span class="badge b-green">🆕 Nuova apertura</span>: aperture che prima quasi non giocavi e che hai <b>iniziato ad adottare di recente</b>.<br/>
            • <span class="badge b-gray">📚 Repertorio storico</span>: aperture che giochi <b>con costanza da sempre</b> (puoi vedere se il tuo punteggio è migliorato o peggiorato).<br/>
            • <span class="badge b-red">⏹️ Abbandonata</span>: aperture che giocavi molto all'inizio ma che <b>oggi non giochi quasi più</b>.
          </div>
          <div class="grid g-2" style="margin-bottom:14px">
            <div>
              <div style="font-weight:700;font-size:0.86rem;margin-bottom:4px">Quante volte le giocavi Prima vs Oggi</div>
              <div id="chart_strat_vol" class="chart"></div>
            </div>
            <div>
              <div style="font-weight:700;font-size:0.86rem;margin-bottom:4px">Il tuo Score % Prima vs Oggi (più alto = vinci di più)</div>
              <div id="chart_strat_wr" class="chart"></div>
            </div>
          </div>
          <div class="controls" id="stratFilter">
            <button class="btn active" data-st="ALL">Tutte (${{DATA.strategy_shifts.length}})</button>
            <button class="btn" data-st="NEW_STRATEGY">🆕 Nuove</button>
            <button class="btn" data-st="HISTORICAL">📚 Storiche</button>
            <button class="btn" data-st="ABANDONED">⏹️ Abbandonate</button>
          </div>
          <div class="grid g-2" id="stratCards"></div>
        </div>

        <div class="section-title">Evoluzione del Tuo Stile di Gioco</div>
        <div class="grid g-2">
          <div class="card">
            <div class="section-title" style="margin-top:0">Sicurezza del Re: Arrocco Corto vs Lungo vs Centro</div>
            <div class="chart-guide">💡 <b>Come leggerlo:</b> mostra in che percentuale metti il re al sicuro con l'arrocco corto (<code>O-O</code>), arrocco lungo (<code>O-O-O</code>, spesso gioco più aggressivo) o lo lasci al centro (rischioso se il centro si apre).</div>
            <div id="chart_cast" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Partite Tattiche o Posizionali?</div>
            <div class="chart-guide">💡 <b>Come leggerlo:</b> <b>Cambio donne ≤ mossa 15</b> indica partite più tranquille/posizionali. Confronta quante partite si decidono già in <b>Mediogioco</b> (attacchi/tattiche) rispetto a quante arrivano in <b>Finale</b> (tecnica).</div>
            <div id="chart_dec" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Durata Media delle Partite (mosse)</div>
            <div class="chart-guide">💡 <b>Come leggerlo:</b> se il numero medio di mosse sale nel tempo significa che eviti trappole veloci in apertura e lotti più a lungo fino al finale.</div>
            <div id="chart_len" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Coraggio Tattico: Sacrifici Positivi</div>
            <div class="chart-guide">💡 <b>Come leggerlo:</b> conta quante volte a partita sacrifichi almeno 2 punti di materiale mantenendo un vantaggio reale secondo Stockfish (segnale di creatività e calcolo).</div>
            <div id="chart_sac" class="chart"></div>
          </div>
        </div>`;

      const renderCards = (filterType) => {{
        const list = DATA.strategy_shifts.filter((s) => filterType === "ALL" || s.type === filterType);
        const container = document.getElementById("stratCards");
        if (!list.length) {{
          container.innerHTML = `<div class="meta">Nessuna apertura in questa categoria.</div>`;
          return;
        }}
        container.innerHTML = list.map((s) => {{
          const badge = s.type === "NEW_STRATEGY"
            ? `<span class="badge b-green">🆕 Nuova apertura</span>`
            : (s.type === "ABANDONED"
              ? `<span class="badge b-red">⏹️ Abbandonata</span>`
              : `<span class="badge b-gray">📚 Storica</span>`);
          const delta = (s.recent_wr !== null && s.early_wr !== null) ? (s.recent_wr - s.early_wr) : null;
          const deltaHtml = delta !== null
            ? `<span class="badge ${{delta >= 0 ? "b-green" : "b-red"}}">${{delta >= 0 ? "▲ +" : "▼ "}}${{Math.abs(delta).toFixed(1)}}%</span>`
            : "";
          return `<div class="strat-card">
            <div class="strat-head">
              <div><b>${{esc(s.opening)}}</b> <code>${{esc(s.eco)}}</code> · ${{s.color === "white" ? "⚪ Bianco" : "⚫ Nero"}}</div>
              ${{badge}}
            </div>
            <div class="strat-compare">
              <div><div class="kpi-label">Prima</div><b>${{s.early}}</b> partite · Score <b>${{fmt(s.early_wr)}}%</b></div>
              <div style="font-size:1.1rem;color:var(--muted)">→</div>
              <div><div class="kpi-label">Ultime 200</div><b>${{s.recent}}</b> partite · Score <b>${{fmt(s.recent_wr)}}%</b> ${{deltaHtml}}</div>
            </div>
            <div class="meta">${{esc(s.note)}} (${{esc(s.period)}})</div>
          </div>`;
        }}).join("");
      }};

      document.querySelectorAll("#stratFilter button").forEach((btn) => {{
        btn.onclick = () => {{
          document.querySelectorAll("#stratFilter button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          renderCards(btn.dataset.st);
        }};
      }});
      renderCards("ALL");
    }}

    // --- TAB 4: HALL OF FAME TATTICHE (WITH ANIMATED MINIBOARDS) ---
    function buildTab4() {{
      const years = [...new Set(DATA.tactics.map((t) => t.year).filter(Boolean))].sort((a, b) => b - a);
      const tags = [...new Set(DATA.tactics.map((t) => t.tag))];
      const tagIt = {{
        SACRIFICE: "Sacrificio",
        FORCED_MATE: "Matto Forzato",
        TACTICAL_SWING: "Ribaltamento",
        ONLY_MOVE: "Unica Mossa",
      }};
      document.getElementById("t4").innerHTML = `
        <div class="chart-guide">
          💡 <b>Come usare la Hall of Fame:</b> raccoglie i tuoi colpi tattici più forti confermati da Stockfish.<br/>
          • <b>Sacrificio</b>: cedi materiale per attacco/vantaggio · <b>Matto Forzato</b>: sequenza vincente di matto · <b>Ribaltamento</b>: giri una partita difficile · <b>Unica Mossa</b>: l'unica difesa o mossa vincente.<br/>
          Premi <b>▶ Play</b> sotto ogni scacchiera per vedere l'intera combinazione animata!
        </div>
        <div class="controls">
          <label>Anno: <select id="t4Year"><option value="">Tutti</option>${{years.map((y) => `<option value="${{y}}">${{y}}</option>`).join("")}}</select></label>
          <label>Tag: <select id="t4Tag"><option value="">Tutti</option>${{tags.map((t) => `<option value="${{esc(t)}}">${{esc(tagIt[t] || t)}}</option>`).join("")}}</select></label>
        </div>
        <div id="t4List"></div>`;

      const render = () => {{
        const y = document.getElementById("t4Year").value;
        const tg = document.getElementById("t4Tag").value;
        const list = DATA.tactics.filter((t) => (!y || String(t.year) === y) && (!tg || t.tag === tg));
        const listEl = document.getElementById("t4List");
        listEl.innerHTML = list.length ? list.map((t, i) => `
          <details class="item" ${{i < 3 ? "open" : ""}}>
            <summary>#${{i + 1}} [${{esc(tagIt[t.tag] || t.tag)}}] ${{t.fullmove}}. ${{esc(t.played_san)}} — vs ${{esc(t.opponent)}} (${{t.opp_rating}}) · ${{esc(t.date)}}</summary>
            <div class="body">
              <div id="t4_mb_${{i}}"></div>
              <div>
                <div class="callout c-ok">${{esc(t.explanation)}}</div>
                <p><b>Mossa giocata:</b> <code>${{esc(t.played_san)}}</code> (${{t.color === "white" ? "Bianco" : "Nero"}})</p>
                <p><b>Valutazione:</b> <code>${{t.eval_before >= 0 ? "+" : ""}}${{fmt(t.eval_before, 2)}}</code> → <code>${{t.eval_after >= 0 ? "+" : ""}}${{fmt(t.eval_after, 2)}}</code></p>
                <p><b>Differenza vs 2ª scelta (<code>${{esc(t.second_san)}}</code>):</b> <code>${{esc(t.gap_label)}}</code></p>
                <p><b>Sequenza di mosse:</b> <code>${{esc(t.pv)}}</code></p>
                <p><b>Apertura:</b> ${{esc(t.opening)}} · <a href="${{esc(t.url)}}" target="_blank">Chess.com ↗</a> · <button class="btn" style="min-height:30px;padding:3px 9px;font-size:0.78rem" data-rev-url="${{esc(t.url)}}" data-rev-ply="${{Math.max(1, (t.fullmove - 1) * 2 + (t.color === "white" ? 1 : 2))}}">🎬 Revisiona qui</button></p>
              </div>
            </div>
          </details>`).join("") : `<div class="card">Nessuna tattica trovata per i filtri selezionati.</div>`;
        list.forEach((t, i) => mountMiniBoard(document.getElementById(`t4_mb_${{i}}`), t.frames, t.color));
        listEl.querySelectorAll("[data-rev-url]").forEach((btn) => {{
          btn.onclick = () => {{ if (window.openGameReviewByUrl) window.openGameReviewByUrl(btn.dataset.revUrl, Number(btn.dataset.revPly)); }};
        }});
      }};
      document.getElementById("t4Year").onchange = render;
      document.getElementById("t4Tag").onchange = render;
      render();
    }}

    // --- TAB 5: ESPLORATORE REPERTORIO + APERTURE + ALLENATORE INTERATTIVO ---
    function buildTab5() {{
      document.getElementById("t5").innerHTML = `
        <div id="openingExplorerMount"></div>
        <div class="card">
          <div class="section-title" style="margin-top:0">Statistiche Repertorio Aperture (ECO)</div>
          <div class="chart-guide">
            💡 <b>Come leggere la tabella:</b> <b>Score %</b> combina vittorie (1 pt) e patte (0.5 pt). Le aperture con <b>🟢 Punto di Forza</b> ti fruttano ≥58% (tienile!), quelle con <b>🔴 Apertura Killer</b> sono ≤42% (conviene correggerle o cambiarle!). <b>Δ Elo</b> stima quanti punti Elo hai guadagnato o perso giocando quella linea.
          </div>
          <div class="controls">
            <button class="btn active" data-c="all">Tutti</button>
            <button class="btn" data-c="white">⚪ Bianco</button>
            <button class="btn" data-c="black">⚫ Nero</button>
          </div>
          <div class="table-wrap"><table>
            <thead><tr><th>Stato</th><th>ECO</th><th>Apertura</th><th>Colore</th><th>Partite</th><th>W %</th><th>D %</th><th>L %</th><th>Score %</th><th>ACPL</th><th>Acc %</th><th>Δ Elo</th></tr></thead>
            <tbody id="ecoBody"></tbody>
          </table></div>
        </div>
        <div class="section-title">Errori Ricorrenti in Apertura (Prime 12 Mosse) — con Allenatore Interattivo!</div>
        <div class="chart-guide">
          💡 <b>Come funziona:</b> abbiamo raggruppato tutte le volte in cui sei arrivato nella <b>stessa identica posizione</b> (anche tramite trasposizioni) e hai ripetuto almeno 3 volte una mossa imprecisa (&gt;50 cp persi).<br/>
          🔴 <b>Freccia rossa</b> = mossa che ripeti · 🟢 <b>Freccia verde</b> = correzione Stockfish. Clicca <b>🎯 Allenati qui</b> per nascondere le frecce e trovare la mossa giusta muovendo i pezzi col dito!
        </div>
        <div id="recList"></div>`;

      buildOpeningExplorer(document.getElementById("openingExplorerMount"));

      const renderEco = (color) => {{
        const rows = DATA.eco_stats.filter((s) => color === "all" || s.color === color).map((s) => {{
          const b = s.badge === "PUNTO_DI_FORZA" ? `<span class="badge b-green">🟢 Punto di Forza</span>` :
                    (s.badge === "APERTURA_KILLER" ? `<span class="badge b-red">🔴 Apertura Killer</span>` :
                    (s.badge === "CAMPIONE_RIDOTTO" ? `<span class="badge b-gray">Campione ridotto</span>` : `<span class="badge b-amber">Neutra</span>`));
          return `<tr><td>${{b}}</td><td><code>${{esc(s.eco)}}</code></td><td>${{esc(s.opening)}}</td><td>${{s.color === "white" ? "Bianco" : "Nero"}}</td><td>${{s.games}}</td><td>${{fmt(s.win_pct)}}</td><td>${{fmt(s.draw_pct)}}</td><td>${{fmt(s.loss_pct)}}</td><td><b>${{fmt(s.score_pct)}}</b></td><td>${{fmt(s.acpl)}}</td><td>${{fmt(s.acc)}}</td><td>${{s.elo_delta >= 0 ? "+" : ""}}${{s.elo_delta}}</td></tr>`;
        }}).join("");
        document.getElementById("ecoBody").innerHTML = rows || `<tr><td colspan="12">Nessuna apertura disponibile.</td></tr>`;
      }};
      document.querySelectorAll("#t5 [data-c]").forEach((btn) => {{
        btn.onclick = () => {{
          document.querySelectorAll("#t5 [data-c]").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          renderEco(btn.dataset.c);
        }};
      }});
      renderEco("all");

      const recListEl = document.getElementById("recList");
      recListEl.innerHTML = DATA.recurring_mistakes.length ? DATA.recurring_mistakes.map((rm, i) => `
        <details class="item" ${{i < 3 ? "open" : ""}}>
          <summary>#${{i + 1}} — ${{esc(rm.opening)}} (<code>${{esc(rm.eco)}}</code>, ${{rm.color === "white" ? "Bianco" : "Nero"}}, mossa ~${{rm.fullmove}}): evita <code>${{esc(rm.wrong_san)}}</code> (${{rm.occurrences}}x, -${{fmt(rm.avg_cpl, 0)}} cp)</summary>
          <div class="body">
            <div>
              <div id="t5_mb_${{i}}"></div>
              <div style="text-align:center;margin-top:8px">
                <button class="btn primary" id="t5_train_${{i}}" style="width:100%;max-width:340px">🎯 Allenati qui (muovi il pezzo!)</button>
              </div>
            </div>
            <div>
              <div id="t5_info_${{i}}">
                <div class="callout c-err"><b>🔴 Mossa che ripeti:</b> <code>${{esc(rm.wrong_san)}}</code></div>
                <div class="callout c-ok"><b>🟢 Mossa raccomandata Stockfish:</b> <code>${{esc(rm.best_san)}}</code></div>
                <p><b>Linea correttiva (6 semimosse):</b> <code>${{esc(rm.pv)}}</code></p>
                <p><b>Ripetuta:</b> ${{rm.occurrences}} volte · <b>Perdita media:</b> -${{fmt(rm.avg_cpl, 1)}} cp · <b>Score:</b> ${{fmt(rm.winrate, 1)}}% · <b>Ultima volta:</b> ${{esc(rm.last_seen)}}</p>
                <div class="callout c-info">${{esc(rm.note)}}</div>
                ${{rm.samples.length ? `<p><b>Partite esempio:</b> ${{rm.samples.map((u, idx) => `<a href="${{esc(u)}}" target="_blank">Partita ${{idx + 1}}</a>`).join(" · ")}}</p>` : ""}}
              </div>
              <div id="t5_train_fb_${{i}}" style="margin-top:8px"></div>
            </div>
          </div>
        </details>`).join("") : `<div class="card">Nessun errore ricorrente sopra soglia (≥3 occorrenze, media ≥50 cp entro mossa 12).</div>`;

      DATA.recurring_mistakes.forEach((rm, i) => {{
        const mountEl = document.getElementById(`t5_mb_${{i}}`);
        const trainBtn = document.getElementById(`t5_train_${{i}}`);
        const infoEl = document.getElementById(`t5_info_${{i}}`);
        const fbEl = document.getElementById(`t5_train_fb_${{i}}`);
        let training = false;
        let ctrl = mountMiniBoard(mountEl, rm.frames, rm.color);

        trainBtn.onclick = () => {{
          ctrl.stop();
          training = !training;
          if (training) {{
            trainBtn.textContent = "👁️ Torna alla spiegazione";
            trainBtn.classList.remove("primary");
            infoEl.style.display = "none";
            fbEl.innerHTML = `<div class="callout c-info">🎯 <b>Modalità Allenamento:</b> trova e muovi sul campo la mossa corretta (evita <code>${{esc(rm.wrong_san)}}</code>)!</div>`;
            ctrl = mountInteractiveTrainer(mountEl, {{
              fen: rm.epd,
              color: rm.color,
              solUci: rm.best_uci,
              solSan: rm.best_san,
              wrongSan: rm.wrong_san,
              onResult: (ok) => {{
                SRS.recordAttempt(`op_${{rm.epd}}`, ok);
                if (ok) {{
                  infoEl.style.display = "block";
                  fbEl.innerHTML = `<div class="callout c-ok">🏆 <b>Esatto!</b> Hai memorizzato <code>${{esc(rm.best_san)}}</code>! Premi ▶ Play sotto per rivedere la linea completa.</div>`;
                  setTimeout(() => {{
                    training = false;
                    trainBtn.textContent = "🎯 Allenati di nuovo";
                    trainBtn.classList.add("primary");
                    ctrl = mountMiniBoard(mountEl, rm.frames, rm.color);
                  }}, 1200);
                }}
              }},
            }});
          }} else {{
            trainBtn.textContent = "🎯 Allenati qui (muovi il pezzo!)";
            trainBtn.classList.add("primary");
            infoEl.style.display = "block";
            fbEl.innerHTML = "";
            ctrl = mountMiniBoard(mountEl, rm.frames, rm.color);
          }}
        }};
      }});
    }}

    // --- TAB 6: TEMPO & TILT ---
    function buildTab6() {{
      const f = DATA.tilt.fresh_stats || {{}}, tl = DATA.tilt.tilted_stats || {{}};
      document.getElementById("t6").innerHTML = `
        <div class="grid g-2">
          <div class="card">
            <div class="section-title" style="margin-top:0">Tempo Medio Impiegato per Mossa (s)</div>
            <div class="chart-guide">💡 <b>Come leggerlo:</b> mostra quanti secondi rifletti in media per mossa nelle tre fasi. Spendere troppo tempo in apertura lascia pochi secondi per il finale!</div>
            <div id="chart_time" class="chart"></div>
          </div>
          <div class="card">
            <div class="section-title" style="margin-top:0">Effetto Fretta (Zeitnot) sui Blunder</div>
            <div class="chart-guide">💡 <b>Come leggerlo:</b> confronta la % di errori gravi con tempo normale rispetto a quando sei in <b>Zeitnot</b> (&lt;30 secondi o &lt;10% del tempo). Se la barra di destra è più alta, la pressione dell'orologio ti sta costando partite.</div>
            <div id="chart_zeit" class="chart"></div>
          </div>
        </div>
        <div class="section-title">Tilt Detector (Psicologia &amp; Serie Negative)</div>
        <div class="chart-guide">💡 <b>Cos'è il Tilt:</b> qui confrontiamo le partite giocate a <b>mente fresca</b> con quelle avviate subito dopo <b>≥2 sconfitte consecutive entro 30 minuti</b>. Se il winrate cala o i blunder salgono, imponiti una pausa di 30 minuti dopo 2 sconfitte di fila!</div>
        <div class="grid g-4">
          <div class="card"><div class="kpi-label">Mente Fresca</div><div class="kpi-val">${{f.games ?? 0}}</div><div class="kpi-sub">Vittorie: ${{fmt(f.win_pct)}}%</div></div>
          <div class="card"><div class="kpi-label">In Tilt (≥2 L)</div><div class="kpi-val">${{tl.games ?? 0}}</div><div class="kpi-sub">Vittorie: ${{fmt(tl.win_pct)}}%</div></div>
          <div class="card"><div class="kpi-label">ACPL Fresco / Tilt</div><div class="kpi-val">${{fmt(f.avg_acpl)}}</div><div class="kpi-sub">In tilt: ${{fmt(tl.avg_acpl)}}</div></div>
          <div class="card"><div class="kpi-label">Blunder/Partita</div><div class="kpi-val">${{fmt(f.blunders_per_game, 2)}}</div><div class="kpi-sub">In tilt: ${{fmt(tl.blunders_per_game, 2)}}</div></div>
        </div>
        <div class="card" style="margin-top:14px">
          <div class="section-title" style="margin-top:0">Heatmap Giorno / Ora (UTC) — Quando Giochi Meglio?</div>
          <div class="chart-guide">💡 <b>Come leggerla:</b> ogni cella è una fascia oraria della settimana (orario UTC, aggiungi +1h in inverno / +2h in estate per l'Italia). <b>Verde scuro</b> = vinci molto in quell'orario · <b>Rosso</b> = momento di stanchezza, evita partite classificate!</div>
          <div id="chart_hm" class="chart"></div>
        </div>`;
    }}

    // --- TAB 7: COACH (CON SCACCHIERA PER OGNI PRIORITÀ!) & PUZZLE ---
    function buildTab7() {{
      const recsHtml = DATA.recommendations.length ? DATA.recommendations.map((r, i) => `
        <details class="item" ${{i < 2 ? "open" : ""}}>
          <summary>#${{r.rank}} — ${{esc(r.title)}} <span class="badge b-gray">${{esc(r.area)}}</span></summary>
          <div class="body">
            <div>
              ${{r.example_board ? `<div id="coach_mb_${{i}}"></div>` : ""}}
            </div>
            <div>
              <div class="callout c-info"><b>Perché è prioritario:</b> ${{esc(r.evidence)}}</div>
              <p><b>🎯 Cosa fare in partita:</b> ${{esc(r.action)}}</p>
              <p><b>🏋️ Esercizio consigliato:</b> ${{esc(r.drill)}}</p>
              ${{r.example_board ? `<div class="callout c-ok">${{esc(r.example_board.caption)}} ${{r.example_board.url ? `<a href="${{esc(r.example_board.url)}}" target="_blank">Apri partita ↗</a>` : ""}}</div>` : ""}}
            </div>
          </div>
        </details>`).join("") : `<div class="card">Dati insufficienti per le priorità.</div>`;

      const pzOptions = DATA.puzzles.map((p, i) => `<option value="${{i}}">${{esc(p.id)}} · [${{esc(p.source)}}] mossa ${{p.fullmove}} (${{esc(p.opening)}}) — evita ${{esc(p.wrong_san)}}</option>`).join("");
      document.getElementById("t7").innerHTML = `
        <div class="section-title" style="margin-top:0">Top 5 Priorità di Allenamento (con Scacchiera d'Esempio Reale)</div>
        <div class="chart-guide">💡 <b>Come usare il Piano Coach:</b> le 5 azioni con il maggior impatto stimato sui tuoi dati recenti. Ogni priorità include una <b>scacchiera reale presa dalle tue partite</b> con freccia rossa (errore) e verde (correzione) + tasto <b>▶ Play</b>!</div>
        ${{recsHtml}}
        <div class="section-title">Allenatore Puzzle Personali (Tap-to-Move + Spaced Repetition)</div>
        <div class="chart-guide">💡 <b>Muovi i pezzi direttamente sulla scacchiera!</b> Tocca un tuo pezzo per vedere le case legali e gioca la mossa migliore di Stockfish. I puzzle risolti vengono programmati con <b>ripetizione spaziata</b> (1g → 3g → 7g → 14g) e salvati sul tuo dispositivo.</div>
        ${{DATA.puzzles.length ? `<div class="card">
          <div class="srs-bar" id="pzSrsBar"></div>
          <div class="controls">
            <select id="pzSel" style="flex:1;max-width:100%">${{pzOptions}}</select>
            <button class="btn primary" id="pzNextDueBtn">⚡ Prossimo da ripassare</button>
          </div>
          <div class="grid g-2" style="align-items:start">
            <div id="pzBoardMount"></div>
            <div>
              <p id="pzMeta"></p>
              <div class="callout c-info" id="pzHint"></div>
              <div class="controls">
                <input type="text" id="pzGuess" placeholder="Oppure digita SAN (Nf3)" style="max-width:210px" />
                <button class="btn" id="pzCheck">Verifica testo</button>
                <button class="btn" id="pzShow">👁️ Mostra soluzione</button>
              </div>
              <div id="pzFeedback"></div>
            </div>
          </div>
        </div>` : `<div class="card">Nessun puzzle personale disponibile.</div>`}}`;

      DATA.recommendations.forEach((r, i) => {{
        if (r.example_board) {{
          mountMiniBoard(document.getElementById(`coach_mb_${{i}}`), r.example_board.frames, r.example_board.color);
        }}
      }});

      if (!DATA.puzzles.length) return;
      let pzCtrl = {{ stop: () => {{}} }};

      const renderSrsBar = () => {{
        const st = SRS.getState();
        const dueCount = DATA.puzzles.filter((p) => SRS.isDue(p.id)).length;
        document.getElementById("pzSrsBar").innerHTML = `
          <div>🔥 <b>Serie attiva:</b> ${{st.streak}} · 🏆 <b>Record:</b> ${{st.bestStreak}} · ✅ <b>Risolti totali:</b> ${{st.solvedTotal}}</div>
          <div><span class="badge ${{dueCount > 0 ? "b-amber" : "b-green"}}">📅 Da ripassare oggi: ${{dueCount}}/${{DATA.puzzles.length}}</span></div>`;
      }};

      const renderPz = (solved) => {{
        pzCtrl.stop();
        renderSrsBar();
        const p = DATA.puzzles[Number(document.getElementById("pzSel").value)];
        const mountEl = document.getElementById("pzBoardMount");
        if (solved) {{
          pzCtrl = mountMiniBoard(mountEl, p.frames, p.color, {{ showControls: true }});
        }} else {{
          pzCtrl = mountInteractiveTrainer(mountEl, {{
            fen: p.fen_before || p.hidden_frame[0].fen,
            color: p.color,
            solUci: p.sol_uci,
            solSan: p.sol_san,
            wrongSan: p.wrong_san,
            onResult: (ok) => {{
              SRS.recordAttempt(p.id, ok);
              renderSrsBar();
              if (ok) {{
                setTimeout(() => renderPz(true), 950);
              }}
            }},
          }});
        }}
        document.getElementById("pzMeta").innerHTML = `<b>Tocca al:</b> <code>${{p.color === "white" ? "Bianco" : "Nero"}}</code> · <b>Fonte:</b> <code>${{esc(p.source)}}</code> · <b>vs</b> ${{esc(p.opponent)}}`;
        document.getElementById("pzHint").textContent = p.hint;
        document.getElementById("pzFeedback").innerHTML = solved ? `
          <div class="callout c-ok"><b>🟢 Soluzione Stockfish:</b> <code>${{esc(p.sol_san)}}</code> · Premi <b>▶ Play</b> sulla scacchiera per vedere tutta la sequenza!</div>
          <p><b>Continuazione:</b> <code>${{esc(p.pv)}}</code></p>
          <p>${{esc(p.explanation)}}</p>
          ${{p.url ? `<p><a href="${{esc(p.url)}}" target="_blank">Partita su Chess.com ↗</a> · <button class="btn" style="min-height:30px;padding:3px 9px;font-size:0.78rem" id="pzOpenRev">🎬 Revisiona partita qui</button></p>` : ""}}` : "";
        const openRev = document.getElementById("pzOpenRev");
        if (openRev && p.url) {{
          openRev.onclick = () => {{
            const approxPly = Math.max(1, (p.fullmove - 1) * 2 + (p.color === "white" ? 1 : 2));
            if (window.openGameReviewByUrl) window.openGameReviewByUrl(p.url, approxPly);
          }};
        }}
      }};
      document.getElementById("pzSel").onchange = () => {{ document.getElementById("pzGuess").value = ""; renderPz(false); }};
      document.getElementById("pzNextDueBtn").onclick = () => {{
        const cur = Number(document.getElementById("pzSel").value);
        let nextIdx = DATA.puzzles.findIndex((p, i) => i > cur && SRS.isDue(p.id));
        if (nextIdx < 0) nextIdx = DATA.puzzles.findIndex((p) => SRS.isDue(p.id));
        if (nextIdx < 0) nextIdx = (cur + 1) % DATA.puzzles.length;
        document.getElementById("pzSel").value = String(nextIdx);
        document.getElementById("pzGuess").value = "";
        renderPz(false);
      }};
      document.getElementById("pzCheck").onclick = () => {{
        const p = DATA.puzzles[Number(document.getElementById("pzSel").value)];
        const g = document.getElementById("pzGuess").value.trim().toLowerCase();
        if (!g) return;
        const ok = (g === p.sol_san.toLowerCase() || g === p.sol_uci.toLowerCase());
        SRS.recordAttempt(p.id, ok);
        if (ok) {{
          playChessSound("success");
          renderPz(true);
        }} else {{
          playChessSound("wrong");
          renderSrsBar();
          document.getElementById("pzFeedback").innerHTML = `<div class="callout c-err">Non è <code>${{esc(g)}}</code>. Riprova sulla scacchiera oppure clicca "Mostra soluzione".</div>`;
        }}
      }};
      document.getElementById("pzShow").onclick = () => renderPz(true);
      renderPz(false);
    }}

    // --- CHARTS ---
    function renderTab2Charts() {{
      const series = t2Mode === "quarter" ? DATA.timeseries.by_quarter : DATA.timeseries.by_block;
      if (!series || !series.length) return;
      const x = series.map((r) => r.period);
      Plotly.newPlot("chart_acc", [{{ x, y: series.map((r) => r.accuracy), mode: "lines+markers", name: "Accuracy %", line: {{ color: "#059669" }} }}], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "%" }} }}, {{ responsive: true, displayModeBar: false }});
      Plotly.newPlot("chart_acpl", [
        {{ x, y: series.map((r) => r.acpl_opening), mode: "lines+markers", name: "Apertura", line: {{ color: "#16a34a" }} }},
        {{ x, y: series.map((r) => r.acpl_middlegame), mode: "lines+markers", name: "Mediogioco", line: {{ color: "#2563eb" }} }},
        {{ x, y: series.map((r) => r.acpl_endgame), mode: "lines+markers", name: "Finale", line: {{ color: "#dc2626" }} }},
      ], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "ACPL (basso=meglio)" }} }}, {{ responsive: true, displayModeBar: false }});
      Plotly.newPlot("chart_bl", [
        {{ x, y: series.map((r) => r.blunders_per_game), type: "bar", name: "Blunder totali", marker: {{ color: "#3b82f6" }} }},
        {{ x, y: series.map((r) => r.zeitnot_blunders_per_game), mode: "lines+markers", name: "In Zeitnot", line: {{ color: "#ea580c", width: 2.5 }} }},
      ], {{ ...layoutBase() }}, {{ responsive: true, displayModeBar: false }});
      Plotly.newPlot("chart_cs", [
        {{ x, y: series.map((r) => r.conversion_rate_pct), mode: "lines+markers", name: "Conversione +3.0", line: {{ color: "#16a34a" }} }},
        {{ x, y: series.map((r) => r.save_rate_pct), mode: "lines+markers", name: "Salvataggio -3.0", line: {{ color: "#9333ea" }} }},
      ], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "%" }} }}, {{ responsive: true, displayModeBar: false }});
    }}

    function renderAllCharts() {{
      const es = DATA.overview.elo_series;
      if (es.length) {{
        Plotly.newPlot("chart_elo", [
          {{ x: es.map((e) => e.d), y: es.map((e) => e.r), mode: "lines", name: "Elo partita", line: {{ color: "#2563eb", width: 1.3 }} }},
          {{ x: es.map((e) => e.d), y: es.map((e) => e.m), mode: "lines", name: "Media mobile 20", line: {{ color: "#f97316", width: 2.5 }} }},
        ], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "Rating Elo" }} }}, {{ responsive: true, displayModeBar: false }});
      }}
      const rb = DATA.overview.result_breakdown;
      if (Object.keys(rb).length) {{
        const resIt = {{
          win: "🏆 Vittoria",
          resigned: "🏳️ Abbandono (persa)",
          checkmated: "♚ Scacco matto (persa)",
          timeout: "⏱️ Tempo scaduto",
          abandoned: "🚪 Disconnessione",
          repetition: "🤝 Patta (ripetizione)",
          stalemate: "🤝 Patta (stallo)",
          insufficient: "🤝 Patta (materiale)",
          agreed: "🤝 Patta (accordo)",
          timevsinsufficient: "🤝 Patta (tempo/mat.)",
          "50move": "🤝 Patta (50 mosse)",
          aborted: "⏹️ Annullata",
        }};
        const resColor = (k) => {{
          if (k === "win") return "#10b981";
          if (["resigned", "checkmated", "timeout", "abandoned"].includes(k)) return "#ef4444";
          return "#64748b";
        }};
        const totalRes = Object.values(rb).reduce((a, b) => a + b, 0) || 1;
        const entries = Object.entries(rb).sort((a, b) => a[1] - b[1]);
        const labels = entries.map(([k]) => resIt[k] || k);
        const vals = entries.map(([, v]) => v);
        const texts = entries.map(([, v]) => `${{v}} (${{(100 * v / totalRes).toFixed(1)}}%)`);
        const colors = entries.map(([k]) => resColor(k));
        const chartH = Math.max(250, entries.length * 30 + 44);
        document.getElementById("chart_res").style.minHeight = `${{chartH}}px`;
        Plotly.newPlot("chart_res", [{{
          type: "bar",
          orientation: "h",
          y: labels,
          x: vals,
          text: texts,
          textposition: "outside",
          cliponaxis: false,
          marker: {{ color: colors, opacity: 0.92 }},
          hovertemplate: "%{{y}}: <b>%{{x}}</b> partite<extra></extra>",
        }}], {{
          ...layoutBase(),
          height: chartH,
          showlegend: false,
          margin: {{ l: 148, r: 74, t: 10, b: 28 }},
          xaxis: {{ ...layoutBase().xaxis, title: "Partite", rangemode: "tozero" }},
          yaxis: {{ ...layoutBase().yaxis, automargin: true, tickfont: {{ size: 11 }} }},
        }}, {{ responsive: true, displayModeBar: false }});
      }}

      renderTab2Charts();

      // Tab 3 Strategy Shifts visual comparison charts (top 8 openings by total volume)
      const topShifts = [...DATA.strategy_shifts].sort((a, b) => b.total - a.total).slice(0, 8);
      if (topShifts.length) {{
        const labels = topShifts.map((s) => `${{s.eco}} (${{s.color === "white" ? "B" : "N"}})`);
        Plotly.newPlot("chart_strat_vol", [
          {{ x: labels, y: topShifts.map((s) => s.early), type: "bar", name: "Prima (storico)", marker: {{ color: "#94a3b8" }} }},
          {{ x: labels, y: topShifts.map((s) => s.recent), type: "bar", name: "Ultime 200", marker: {{ color: "#059669" }} }},
        ], {{ ...layoutBase(), barmode: "group", yaxis: {{ ...layoutBase().yaxis, title: "N. Partite" }} }}, {{ responsive: true, displayModeBar: false }});
        Plotly.newPlot("chart_strat_wr", [
          {{ x: labels, y: topShifts.map((s) => s.early_wr), type: "bar", name: "Score % Prima", marker: {{ color: "#94a3b8" }} }},
          {{ x: labels, y: topShifts.map((s) => s.recent_wr), type: "bar", name: "Score % Oggi", marker: {{ color: "#2563eb" }} }},
        ], {{ ...layoutBase(), barmode: "group", yaxis: {{ ...layoutBase().yaxis, title: "Score %", range: [0, 100] }} }}, {{ responsive: true, displayModeBar: false }});
      }}

      const st = DATA.style_evolution;
      if (st.length) {{
        const x = st.map((r) => r.period);
        Plotly.newPlot("chart_cast", [
          {{ x, y: st.map((r) => r.kingside_castle_pct), type: "bar", name: "Arrocco corto (O-O)", marker: {{ color: "#059669" }} }},
          {{ x, y: st.map((r) => r.queenside_castle_pct), type: "bar", name: "Arrocco lungo (O-O-O)", marker: {{ color: "#2563eb" }} }},
          {{ x, y: st.map((r) => r.center_king_pct), type: "bar", name: "Re al centro", marker: {{ color: "#f59e0b" }} }},
        ], {{ ...layoutBase(), barmode: "stack", yaxis: {{ ...layoutBase().yaxis, title: "%" }} }}, {{ responsive: true, displayModeBar: false }});
        Plotly.newPlot("chart_dec", [
          {{ x, y: st.map((r) => r.early_queen_trade_pct), mode: "lines+markers", name: "Cambio donne ≤15" }},
          {{ x, y: st.map((r) => r.decided_in_endgame_pct), mode: "lines+markers", name: "Decise finale" }},
          {{ x, y: st.map((r) => r.decided_in_middlegame_pct), mode: "lines+markers", name: "Decise mediogioco" }},
        ], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "%" }} }}, {{ responsive: true, displayModeBar: false }});
        Plotly.newPlot("chart_len", [{{ x, y: st.map((r) => r.avg_fullmoves), mode: "lines+markers", name: "Mosse medie", line: {{ color: "#2563eb" }} }}], layoutBase(), {{ responsive: true, displayModeBar: false }});
        Plotly.newPlot("chart_sac", [{{ x, y: st.map((r) => r.positive_sacrifices_per_game), type: "bar", name: "Sacrifici positivi", marker: {{ color: "#059669" }} }}], layoutBase(), {{ responsive: true, displayModeBar: false }});
      }}

      const tp = DATA.tilt.avg_time_by_phase || {{}};
      Plotly.newPlot("chart_time", [{{ x: ["Apertura", "Mediogioco", "Finale"], y: [tp.OPENING || 0, tp.MIDDLEGAME || 0, tp.ENDGAME || 0], type: "bar", marker: {{ color: ["#10b981", "#2563eb", "#f59e0b"] }} }}], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "Secondi / mossa" }} }}, {{ responsive: true, displayModeBar: false }});
      Plotly.newPlot("chart_zeit", [{{ x: ["Tempo normale", "Zeitnot (<30s)"], y: [DATA.tilt.normal_blunder_rate_pct || 0, DATA.tilt.zeitnot_blunder_rate_pct || 0], type: "bar", marker: {{ color: ["#10b981", "#ef4444"] }} }}], {{ ...layoutBase(), yaxis: {{ ...layoutBase().yaxis, title: "% Blunder" }} }}, {{ responsive: true, displayModeBar: false }});
      const hm = DATA.tilt.heatmap_winrate || [];
      if (hm.length) {{
        Plotly.newPlot("chart_hm", [{{
          z: hm, x: Array.from({{ length: 24 }}, (_, i) => String(i).padStart(2, "0")),
          y: ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"],
          type: "heatmap", colorscale: "RdYlGn", zmin: 0, zmax: 100
        }}], layoutBase(), {{ responsive: true, displayModeBar: false }});
      }}
    }}

    buildTab1(); buildTab2(); buildTab3(); buildTab4(); buildTab5(); buildTab6(); buildTab7(); buildTab8();
    renderAllCharts();
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Chess Coach Streamlit dashboard to standalone HTML.")
    parser.add_argument("--username", default=config.DEFAULT_USERNAME)
    parser.add_argument("--time-class", default="rapid")
    parser.add_argument("--db-path", default=str(config.DB_PATH))
    parser.add_argument("--output", default=str(config.EXPORTS_DIR / "index.html"))
    args = parser.parse_args()

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    reviews_dir = out_path.parent / "reviews"
    payload = _build_payload(
        args.username.strip().lower(),
        args.time_class.strip().lower(),
        Path(args.db_path),
        reviews_dir,
    )
    html_text = (
        _render_html(payload)
        .replace("__GAME_REVIEW_CSS__", GAME_REVIEW_CSS)
        .replace("__GAME_REVIEW_JS__", GAME_REVIEW_JS)
    )
    out_path.write_text(html_text, encoding="utf-8")
    generate_pwa_assets(
        out_path.parent,
        args.username.strip().lower(),
        cache_version=datetime.now(tz=timezone.utc).strftime("v%Y%m%d%H%M"),
    )
    digest_md = render_weekly_digest_markdown(payload.get("weekly_digest"), args.username.strip().lower())
    (out_path.parent / "weekly_digest.md").write_text(digest_md, encoding="utf-8")
    size_kb = out_path.stat().st_size / 1024.0
    shards_mb = sum(f.stat().st_size for f in reviews_dir.glob("*.json")) / (1024.0 * 1024.0)
    print(
        f"[EXPORT HTML] Salvato {out_path} ({size_kb:.1f} KB) + "
        f"{payload['meta']['review_shards']} shard mensili ({shards_mb:.1f} MB) | "
        f"analizzate={payload['meta']['counts']['analyzed']}/{payload['meta']['counts']['total']} | "
        f"tutte_revisioni={len(payload['review_index'])} | tattiche={len(payload['tactics'])} | "
        f"errori_apertura={len(payload['recurring_mistakes'])} | puzzle={len(payload['puzzles'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
