"""Batch generator for human-style Gemini Coach AI move commentary via local agy CLI.

Selects the most recent analyzed games that do not yet have cached entries in
SQLite `ai_move_comments`, runs 2-3 games concurrently via ThreadPoolExecutor,
and persists each completed game immediately so progress is never lost.

Uses strictly the user's Antigravity subscription (no paid API keys).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from chess_coach import config
from chess_coach.analytics.ai_coach_gemini import (
    find_agy_binary,
    generate_gemini_game_comments,
    get_all_cached_ai_comments,
)
from chess_coach.models import GameRecord, MoveAnalysis
from chess_coach.storage.repository import Repository


def _process_one_game(
    db_path: Path,
    game: GameRecord,
    moves: list[MoveAnalysis],
    *,
    timeout_seconds: int,
    effort: str,
    model: str | None,
) -> tuple[str, int, int, float, str | None]:
    t0 = time.monotonic()
    try:
        comments = generate_gemini_game_comments(
            db_path,
            game,
            moves,
            timeout_seconds=timeout_seconds,
            effort=effort,
            model=model,
        )
        return game.game_url, len(comments), len(moves), time.monotonic() - t0, None
    except subprocess.TimeoutExpired:
        return game.game_url, 0, len(moves), time.monotonic() - t0, f"timeout after {timeout_seconds}s"
    except Exception as exc:
        return game.game_url, 0, len(moves), time.monotonic() - t0, str(exc)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate and cache Gemini Coach AI commentary for recent analyzed games via agy CLI."
    )
    parser.add_argument("--username", default="giuseppedepascali", help="Chess.com username")
    parser.add_argument("--time-class", default="rapid", help="Time class filter (rapid, blitz, bullet, all)")
    parser.add_argument("--limit", type=int, default=35, help="Number of most recent analyzed games to cover")
    parser.add_argument("--workers", type=int, default=3, help="Concurrent agy workers (2-3 recommended)")
    parser.add_argument("--timeout", type=int, default=140, help="Per-game agy timeout in seconds")
    parser.add_argument("--effort", default="medium", choices=("low", "medium", "high"), help="agy reasoning effort")
    parser.add_argument("--model", default=None, help="Optional explicit agy model identifier")
    parser.add_argument("--db-path", type=Path, default=config.DB_PATH, help="Path to SQLite database")
    args = parser.parse_args()

    agy_bin = find_agy_binary()
    if not agy_bin:
        print("ERROR: CLI 'agy' not found in PATH or fallback locations.", file=sys.stderr)
        return 1

    db_path = args.db_path.resolve()
    repo = Repository(db_path)
    time_classes = None if args.time_class == "all" else [args.time_class]

    games = repo.query_games(
        args.username,
        time_classes=time_classes,
        rules="chess",
        analyzed_only=True,
    )
    games_desc = sorted(games, key=lambda g: g.end_time, reverse=True)[: max(1, args.limit)]

    existing_cache = get_all_cached_ai_comments(db_path)
    pending: list[tuple[GameRecord, list[MoveAnalysis]]] = []
    already_cached = 0

    for g in games_desc:
        moves = repo.get_moves_for_game(g.game_url)
        if not moves:
            continue
        cached_for_game = existing_cache.get(g.game_url, {})
        # Consider cached if we already have at least 50% of the game's plies commented
        if len(cached_for_game) >= max(1, len(moves) // 2):
            already_cached += 1
            continue
        pending.append((g, moves))

    print(
        f"[AI Coach Batch] target={len(games_desc)} recent {args.time_class} games | "
        f"already_cached={already_cached} | pending={len(pending)} | "
        f"workers={args.workers} | timeout={args.timeout}s | effort={args.effort}",
        flush=True,
    )

    if not pending:
        print("[AI Coach Batch] All target games already have cached Gemini commentary.", flush=True)
        return 0

    t_batch = time.monotonic()
    succeeded = 0
    failed = 0
    total_comments = 0

    workers = max(1, min(args.workers, len(pending)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {
            pool.submit(
                _process_one_game,
                db_path,
                g,
                mvs,
                timeout_seconds=args.timeout,
                effort=args.effort,
                model=args.model,
            ): g
            for g, mvs in pending
        }
        done_count = 0
        for fut in as_completed(future_map):
            g = future_map[fut]
            done_count += 1
            url, n_cmt, n_plies, elapsed, err = fut.result()
            dt_str = (
                datetime.fromtimestamp(g.end_time, tz=timezone.utc).strftime("%Y-%m-%d")
                if g.end_time > 0
                else "N/D"
            )
            gid = url.rstrip("/").split("/")[-1]
            if err is None:
                succeeded += 1
                total_comments += n_cmt
                print(
                    f"  [{done_count}/{len(pending)}] OK   game={gid} ({dt_str}, vs {g.opponent_username}) "
                    f"{n_cmt}/{n_plies} plies in {elapsed:.1f}s",
                    flush=True,
                )
            else:
                failed += 1
                print(
                    f"  [{done_count}/{len(pending)}] SKIP game={gid} ({dt_str}, vs {g.opponent_username}) "
                    f"in {elapsed:.1f}s -> {err}",
                    flush=True,
                )

    total_cached_now = already_cached + succeeded
    print(
        f"[AI Coach Batch] Finished in {time.monotonic() - t_batch:.1f}s | "
        f"newly_generated={succeeded}/{len(pending)} ({total_comments} move comments) | "
        f"failed={failed} | total_recent_cached={total_cached_now}/{len(games_desc)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
