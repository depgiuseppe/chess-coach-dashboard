"""Export monthly JSON Game Review shards + compact index for ALL analyzed games."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from chess_coach.analytics.ai_coach_gemini import get_all_cached_ai_comments
from chess_coach.analytics.game_review import build_single_game_review
from chess_coach.models import GameRecord, MoveAnalysis
from chess_coach.storage.repository import Repository, _row_to_move


def _load_all_moves_grouped(
    db_path: Path,
    username: str,
    time_class: str,
) -> dict[str, list[MoveAnalysis]]:
    """Load all moves (both White and Black) for analyzed games in a single fast SQL scan."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        if time_class == "all":
            rows = conn.execute(
                """
                SELECT m.* FROM move_analyses m
                INNER JOIN games g ON g.game_url = m.game_url
                WHERE LOWER(g.username) = LOWER(?) AND g.rules = 'chess' AND g.analyzed = 1
                ORDER BY m.game_url, m.ply ASC
                """,
                (username,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT m.* FROM move_analyses m
                INNER JOIN games g ON g.game_url = m.game_url
                WHERE LOWER(g.username) = LOWER(?) AND g.rules = 'chess'
                  AND g.time_class = ? AND g.analyzed = 1
                ORDER BY m.game_url, m.ply ASC
                """,
                (username, time_class),
            ).fetchall()
    finally:
        conn.close()

    grouped: dict[str, list[MoveAnalysis]] = defaultdict(list)
    for r in rows:
        mv = _row_to_move(r)
        grouped[mv.game_url].append(mv)
    return grouped


def export_all_game_reviews(
    username: str,
    time_class: str,
    db_path: Path,
    reviews_dir: Path,
    *,
    embedded_count: int = 8,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], int]:
    """Export all analyzed games into monthly JSON shards under reviews_dir.

    Returns:
      - compact_index: lightweight metadata list of ALL games (newest first)
      - embedded_reviews: dict[game_id -> full_review] for the most recent embedded_count games
      - shard_count: number of monthly JSON files written
    """
    repo = Repository(db_path)
    time_classes = None if time_class == "all" else [time_class]
    games: list[GameRecord] = repo.query_games(
        username,
        time_classes=time_classes,
        rules="chess",
        analyzed_only=True,
    )
    if not games:
        return [], {}, 0

    games_desc = sorted(games, key=lambda g: g.end_time, reverse=True)
    moves_by_url = _load_all_moves_grouped(db_path, username, time_class)
    ai_comments_by_url = get_all_cached_ai_comments(db_path)

    reviews_dir.mkdir(parents=True, exist_ok=True)
    # Clean stale shard files so removed months don't linger
    for old_file in reviews_dir.glob("*.json"):
        old_file.unlink(missing_ok=True)

    shards: dict[str, dict[str, Any]] = defaultdict(dict)
    compact_index: list[dict[str, Any]] = []
    embedded_reviews: dict[str, dict[str, Any]] = {}

    for g in games_desc:
        g_moves = moves_by_url.get(g.game_url, [])
        rev = build_single_game_review(
            g,
            g_moves,
            ai_comments=ai_comments_by_url.get(g.game_url),
        )
        if rev is None:
            continue

        gid = str(rev["id"])
        month = str(rev["month"] or "unknown")
        shards[month][gid] = rev

        pcounts = rev["wcounts"] if rev["pcolor"] == "w" else rev["bcounts"]
        pacc = rev["wacc"] if rev["pcolor"] == "w" else rev["bacc"]
        opp = rev["bname"] if rev["pcolor"] == "w" else rev["wname"]
        opp_r = rev["br"] if rev["pcolor"] == "w" else rev["wr"]
        tac_count = int(pcounts.get("brilliant", 0)) + int(pcounts.get("great", 0))
        bl_count = int(pcounts.get("blunder", 0))

        compact_index.append(
            {
                "id": gid,
                "m": month,
                "dt": rev["date"],
                "ts": int(rev["end_time"]),
                "pc": rev["pcolor"],
                "opp": opp,
                "or": int(opp_r),
                "res": rev["res"],
                "sc": rev["score"],
                "eco": rev["eco"],
                "op": rev["opening"],
                "acc": pacc,
                "bl": bl_count,
                "tac": tac_count,
                "mv": (len(rev["moves"]) + 1) // 2,
            }
        )

        if len(embedded_reviews) < embedded_count:
            embedded_reviews[gid] = rev

    for month, month_dict in shards.items():
        shard_path = reviews_dir / f"{month}.json"
        shard_path.write_text(
            json.dumps(month_dict, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    return compact_index, embedded_reviews, len(shards)
