"""Core statistical metrics, opening ECO stats, and time/tilt analytics.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from chess_coach import config
from chess_coach.models import (
    GameAnalysisSummary,
    GamePhase,
    GameRecord,
    MoveAnalysis,
    MoveQuality,
    OpeningStats,
)

_WIN_PROB_K: float = 0.00368208


def compute_win_probability(cp: int) -> float:
    """Compute winning probability percentage [0..100] from centipawn score (mover POV)."""
    clamped = max(-config.CPL_CAP, min(config.CPL_CAP, int(cp)))
    val = 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-_WIN_PROB_K * clamped)) - 1.0)
    return round(max(0.0, min(100.0, val)), 2)


def compute_move_accuracy(win_prob_before: float, win_prob_after: float) -> float:
    """Compute move accuracy [0..100] from win-probability drop (Lichess formula)."""
    delta_w = max(0.0, float(win_prob_before) - float(win_prob_after))
    raw = 103.1668 * math.exp(-0.04354 * delta_w) - 3.1669 + 1.0
    return round(max(0.0, min(100.0, raw)), 2)


def classify_move_quality(cpl: int) -> MoveQuality:
    """Classify centipawn loss into continuous, gap-free MoveQuality bands."""
    loss = max(0, int(cpl))
    if loss <= config.CPL_BEST_MAX:
        return MoveQuality.BEST
    if loss <= config.CPL_EXCELLENT_MAX:
        return MoveQuality.EXCELLENT
    if loss <= config.CPL_GOOD_MAX:
        return MoveQuality.GOOD
    if loss <= config.CPL_INACCURACY_MAX:
        return MoveQuality.INACCURACY
    if loss <= config.CPL_MISTAKE_MAX:
        return MoveQuality.MISTAKE
    return MoveQuality.BLUNDER


def wilson_confidence_interval(
    successes: int,
    total: int,
    z: float = 1.959963984540054,
) -> tuple[float, float]:
    """Return 95% Wilson score interval (lower_pct, upper_pct) in [0..100]."""
    if total <= 0:
        return 0.0, 0.0
    p = max(0.0, min(1.0, successes / total))
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    spread = z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total) / denom
    return round(max(0.0, (center - spread) * 100.0), 2), round(
        min(100.0, (center + spread) * 100.0), 2
    )


def compute_performance_rating(games: Sequence[GameRecord]) -> int | None:
    """Compute FIDE linear performance rating: avg_opp + 400 * (W - L) / N."""
    rated_with_elo = [g for g in games if g.opponent_rating > 0]
    if not rated_with_elo:
        return None
    n = len(rated_with_elo)
    avg_opp = sum(g.opponent_rating for g in rated_with_elo) / n
    score_sum = sum(g.score for g in rated_with_elo)
    perf = avg_opp + 400.0 * (2.0 * score_sum - n) / n
    return int(round(perf))


def _estimate_net_elo_delta(games: Sequence[GameRecord]) -> int:
    """Estimate net Elo delta using standard K=16 expected score sum."""
    if not games:
        return 0
    delta = 0.0
    for g in games:
        if g.player_rating <= 0 or g.opponent_rating <= 0:
            continue
        expected = 1.0 / (1.0 + 10.0 ** ((g.opponent_rating - g.player_rating) / 400.0))
        delta += 16.0 * (g.score - expected)
    return int(round(delta))


def compute_overview_kpis(
    games: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
) -> dict[str, Any]:
    """Compute Tab 1 profile overview KPIs, Elo history curve, and White vs Black split."""
    ordered = sorted(games, key=lambda g: g.end_time)
    total = len(ordered)
    if total == 0:
        return {
            "total_games": 0,
            "analyzed_games": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "win_pct": 0.0,
            "draw_pct": 0.0,
            "loss_pct": 0.0,
            "peak_rating": None,
            "peak_date": "",
            "latest_rating": None,
            "performance_rating": None,
            "avg_accuracy": None,
            "avg_acpl": None,
            "elo_series": [],
            "color_split": {"white": {}, "black": {}},
            "result_breakdown": {},
        }

    wins = sum(1 for g in ordered if g.score == 1.0)
    draws = sum(1 for g in ordered if g.score == 0.5)
    losses = sum(1 for g in ordered if g.score == 0.0)

    elo_series: list[dict[str, Any]] = []
    ratings_seen: list[int] = []
    peak_rating: int | None = None
    peak_ts = 0

    for g in ordered:
        if g.player_rating > 0:
            ratings_seen.append(g.player_rating)
            if peak_rating is None or g.player_rating > peak_rating:
                peak_rating = g.player_rating
                peak_ts = g.end_time
        ma_window = ratings_seen[-20:]
        ma_val = round(sum(ma_window) / len(ma_window), 1) if ma_window else None
        dt_str = (
            datetime.fromtimestamp(g.end_time, tz=timezone.utc).strftime("%Y-%m-%d")
            if g.end_time > 0
            else ""
        )
        elo_series.append(
            {
                "date": dt_str,
                "end_time": g.end_time,
                "rating": g.player_rating,
                "ma_20": ma_val,
                "player_color": g.player_color,
                "opponent": g.opponent_username,
                "result": g.player_result,
            }
        )

    matched_summaries = [summaries[g.game_url] for g in ordered if g.game_url in summaries]
    avg_accuracy = (
        round(sum(s.accuracy_overall for s in matched_summaries) / len(matched_summaries), 2)
        if matched_summaries
        else None
    )
    avg_acpl = (
        round(sum(s.acpl_overall for s in matched_summaries) / len(matched_summaries), 2)
        if matched_summaries
        else None
    )

    color_split: dict[str, dict[str, Any]] = {}
    for color in ("white", "black"):
        subset = [g for g in ordered if g.player_color == color]
        n = len(subset)
        w = sum(1 for g in subset if g.score == 1.0)
        d = sum(1 for g in subset if g.score == 0.5)
        l = sum(1 for g in subset if g.score == 0.0)
        sub_sums = [summaries[g.game_url] for g in subset if g.game_url in summaries]
        color_split[color] = {
            "games": n,
            "wins": w,
            "draws": d,
            "losses": l,
            "win_pct": round(100.0 * w / n, 1) if n else 0.0,
            "draw_pct": round(100.0 * d / n, 1) if n else 0.0,
            "loss_pct": round(100.0 * l / n, 1) if n else 0.0,
            "avg_accuracy": (
                round(sum(s.accuracy_overall for s in sub_sums) / len(sub_sums), 1)
                if sub_sums
                else None
            ),
            "avg_acpl": (
                round(sum(s.acpl_overall for s in sub_sums) / len(sub_sums), 1)
                if sub_sums
                else None
            ),
            "perf_rating": compute_performance_rating(subset),
        }

    result_counts: dict[str, int] = defaultdict(int)
    for g in ordered:
        result_counts[g.player_result or "unknown"] += 1

    peak_date = (
        datetime.fromtimestamp(peak_ts, tz=timezone.utc).strftime("%Y-%m-%d")
        if peak_ts > 0
        else ""
    )

    return {
        "total_games": total,
        "analyzed_games": len(matched_summaries),
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "win_pct": round(100.0 * wins / total, 1),
        "draw_pct": round(100.0 * draws / total, 1),
        "loss_pct": round(100.0 * losses / total, 1),
        "peak_rating": peak_rating,
        "peak_date": peak_date,
        "latest_rating": ratings_seen[-1] if ratings_seen else None,
        "performance_rating": compute_performance_rating(ordered),
        "avg_accuracy": avg_accuracy,
        "avg_acpl": avg_acpl,
        "elo_series": elo_series,
        "color_split": color_split,
        "result_breakdown": dict(sorted(result_counts.items(), key=lambda kv: -kv[1])),
    }


def compute_opening_eco_stats(
    games: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
) -> list[OpeningStats]:
    """Aggregate White/Black ECO opening stats with Killer / Strength badges."""
    groups: dict[tuple[str, str], list[GameRecord]] = defaultdict(list)
    for g in games:
        eco_key = (g.eco or "N/D").strip() or "N/D"
        groups[(eco_key, g.player_color)].append(g)

    results: list[OpeningStats] = []
    for (eco, color), group_games in groups.items():
        n = len(group_games)
        wins = sum(1 for g in group_games if g.score == 1.0)
        draws = sum(1 for g in group_games if g.score == 0.5)
        losses = sum(1 for g in group_games if g.score == 0.0)
        win_pct = round(100.0 * wins / n, 1)
        draw_pct = round(100.0 * draws / n, 1)
        loss_pct = round(100.0 * losses / n, 1)
        score_pct = round(100.0 * sum(g.score for g in group_games) / n, 1)

        opening_names = [g.opening_name for g in group_games if g.opening_name]
        best_name = max(set(opening_names), key=opening_names.count) if opening_names else eco

        sub_sums = [summaries[g.game_url] for g in group_games if g.game_url in summaries]
        avg_acpl = (
            round(sum(s.acpl_overall for s in sub_sums) / len(sub_sums), 1)
            if sub_sums
            else None
        )
        avg_acc = (
            round(sum(s.accuracy_overall for s in sub_sums) / len(sub_sums), 1)
            if sub_sums
            else None
        )
        net_elo = _estimate_net_elo_delta(group_games)

        if n >= 5 and score_pct >= 58.0:
            badge = "PUNTO_DI_FORZA"
        elif n >= 5 and score_pct <= 42.0:
            badge = "APERTURA_KILLER"
        elif n < 5:
            badge = "CAMPIONE_RIDOTTO"
        else:
            badge = "NEUTRA"

        results.append(
            OpeningStats(
                eco=eco,
                opening_name=best_name,
                player_color=color,
                games_count=n,
                wins=wins,
                draws=draws,
                losses=losses,
                win_pct=win_pct,
                draw_pct=draw_pct,
                loss_pct=loss_pct,
                score_pct=score_pct,
                avg_acpl=avg_acpl,
                avg_accuracy=avg_acc,
                net_elo_delta=net_elo,
                classification_badge=badge,
            )
        )

    results.sort(key=lambda item: (-item.games_count, -item.score_pct, item.eco))
    return results


def detect_tilt_game_urls(games: Sequence[GameRecord]) -> set[str]:
    """Identify games played while tilted (>= TILT_STREAK_MIN_LOSSES losses, gap <= 30 min)."""
    ordered = sorted(games, key=lambda g: g.end_time)
    tilt_urls: set[str] = set()
    consecutive_losses = 0
    prev_end_time: int | None = None

    for g in ordered:
        within_session = (
            prev_end_time is not None
            and (g.end_time - prev_end_time) <= config.TILT_MAX_GAP_SECONDS
        )
        if not within_session:
            consecutive_losses = 0

        if within_session and consecutive_losses >= config.TILT_STREAK_MIN_LOSSES:
            tilt_urls.add(g.game_url)

        if g.score == 0.0:
            consecutive_losses += 1
        else:
            consecutive_losses = 0
        prev_end_time = g.end_time

    return tilt_urls


def compute_time_and_tilt_analytics(
    games: Sequence[GameRecord],
    summaries: dict[str, GameAnalysisSummary],
    player_moves: Sequence[MoveAnalysis],
) -> dict[str, Any]:
    """Compute time management per phase, zeitnot correlation, 7x24 heatmap, and Tilt Detector."""
    phase_times: dict[str, list[float]] = {
        GamePhase.OPENING.value: [],
        GamePhase.MIDDLEGAME.value: [],
        GamePhase.ENDGAME.value: [],
    }
    zeitnot_moves = 0
    zeitnot_blunders = 0
    normal_moves = 0
    normal_blunders = 0

    for m in player_moves:
        if m.time_spent_s is not None and m.time_spent_s >= 0:
            phase_times[m.game_phase.value].append(m.time_spent_s)
        is_blunder = m.move_quality == MoveQuality.BLUNDER
        if m.is_zeitnot:
            zeitnot_moves += 1
            if is_blunder:
                zeitnot_blunders += 1
        else:
            normal_moves += 1
            if is_blunder:
                normal_blunders += 1

    avg_time_by_phase = {
        phase: round(sum(vals) / len(vals), 2) if vals else 0.0
        for phase, vals in phase_times.items()
    }

    # 7 (Mon=0..Sun=6) x 24 (hour 0..23) performance matrices
    heatmap_counts = [[0 for _ in range(24)] for _ in range(7)]
    heatmap_scores = [[0.0 for _ in range(24)] for _ in range(7)]
    for g in games:
        if g.end_time <= 0:
            continue
        dt = datetime.fromtimestamp(g.end_time, tz=timezone.utc)
        heatmap_counts[dt.weekday()][dt.hour] += 1
        heatmap_scores[dt.weekday()][dt.hour] += g.score

    heatmap_winrate = [
        [
            round(100.0 * heatmap_scores[d][h] / heatmap_counts[d][h], 1)
            if heatmap_counts[d][h] > 0
            else None
            for h in range(24)
        ]
        for d in range(7)
    ]

    tilt_urls = detect_tilt_game_urls(games)
    fresh_games = [g for g in games if g.game_url not in tilt_urls]
    tilted_games = [g for g in games if g.game_url in tilt_urls]

    def _group_stats(subset: Sequence[GameRecord]) -> dict[str, Any]:
        n = len(subset)
        if n == 0:
            return {
                "games": 0,
                "win_pct": 0.0,
                "score_pct": 0.0,
                "avg_acpl": None,
                "avg_accuracy": None,
                "blunders_per_game": None,
            }
        w_pct = round(100.0 * sum(1 for g in subset if g.score == 1.0) / n, 1)
        s_pct = round(100.0 * sum(g.score for g in subset) / n, 1)
        sub_sums = [summaries[g.game_url] for g in subset if g.game_url in summaries]
        return {
            "games": n,
            "win_pct": w_pct,
            "score_pct": s_pct,
            "avg_acpl": (
                round(sum(s.acpl_overall for s in sub_sums) / len(sub_sums), 1)
                if sub_sums
                else None
            ),
            "avg_accuracy": (
                round(sum(s.accuracy_overall for s in sub_sums) / len(sub_sums), 1)
                if sub_sums
                else None
            ),
            "blunders_per_game": (
                round(sum(s.blunder_count for s in sub_sums) / len(sub_sums), 2)
                if sub_sums
                else None
            ),
        }

    return {
        "avg_time_by_phase": avg_time_by_phase,
        "zeitnot_moves": zeitnot_moves,
        "zeitnot_blunders": zeitnot_blunders,
        "zeitnot_blunder_rate_pct": (
            round(100.0 * zeitnot_blunders / zeitnot_moves, 2) if zeitnot_moves > 0 else 0.0
        ),
        "normal_moves": normal_moves,
        "normal_blunders": normal_blunders,
        "normal_blunder_rate_pct": (
            round(100.0 * normal_blunders / normal_moves, 2) if normal_moves > 0 else 0.0
        ),
        "heatmap_counts": heatmap_counts,
        "heatmap_winrate": heatmap_winrate,
        "tilt_game_urls": tilt_urls,
        "fresh_stats": _group_stats(fresh_games),
        "tilted_stats": _group_stats(tilted_games),
    }
