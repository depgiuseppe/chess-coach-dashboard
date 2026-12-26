"""Cloud-friendly incremental sync + Stockfish analysis + HTML dashboard rebuild.

Designed to run unattended on GitHub Actions (Ubuntu Linux with apt-get stockfish)
even when the user's Mac is powered off, as well as locally.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from chess_coach import config
from chess_coach.analytics.repertoire_tree import render_weekly_digest_markdown
from chess_coach.clients.chesscom_client import ChessComClient
from chess_coach.engine.stockfish_analyzer import analyze_games_batch
from chess_coach.env_check import verify_stockfish_uci
from chess_coach.logging_setup import configure_logging
from chess_coach.storage.repository import Repository
from export_html_dashboard import _build_payload, _render_html
from game_review_ui import GAME_REVIEW_CSS, GAME_REVIEW_JS
from pwa_assets import generate_pwa_assets


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Incremental Chess.com sync, Stockfish analysis of new games, and HTML export."
    )
    parser.add_argument("--username", default=config.DEFAULT_USERNAME)
    parser.add_argument("--time-class", default="rapid")
    parser.add_argument("--db-path", default=str(config.DB_PATH))
    parser.add_argument("--output", default="index.html")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--force-export", action="store_true")
    args = parser.parse_args()

    configure_logging()
    username = args.username.strip().lower()
    time_class = args.time_class.strip().lower()
    db_path = Path(args.db_path)
    out_path = Path(args.output)
    time_classes = None if time_class == "all" else [time_class]

    repo = Repository(db_path)

    t0 = time.monotonic()
    print(f"[CLOUD UPDATE] Sync incrementale Chess.com per '{username}'...", flush=True)
    with ChessComClient() as client:
        new_games = client.sync_player_data(username, repo)
    print(f"[CLOUD UPDATE] Sync completata in {time.monotonic() - t0:.1f}s (+{new_games} nuove partite).", flush=True)

    pending = repo.get_unanalyzed_standard_games(username, time_classes=time_classes)
    print(f"[CLOUD UPDATE] Partite {time_class} da analizzare con Stockfish: {len(pending)}", flush=True)

    analyzed = 0
    if pending:
        sf_path, sf_name = verify_stockfish_uci()
        print(f"[CLOUD UPDATE] Motore: {sf_name} ({sf_path}) | workers={args.workers}", flush=True)
        analyzed = analyze_games_batch(
            pending,
            repo,
            binary_path=sf_path,
            workers=max(1, args.workers),
            fast_depth=config.STOCKFISH_FAST_DEPTH,
            fast_movetime_ms=config.STOCKFISH_FAST_MOVETIME_MS,
            batch_commit_size=config.ANALYSIS_BATCH_COMMIT_SIZE,
        )
        print(f"[CLOUD UPDATE] Analizzate e salvate {analyzed} nuove partite.", flush=True)

    if new_games == 0 and analyzed == 0 and not args.force_export and out_path.is_file():
        print("[CLOUD UPDATE] Nessuna nuova partita trovata: nessuna rigenerazione necessaria.", flush=True)
        return 0

    reviews_dir = out_path.parent / "reviews"
    payload = _build_payload(username, time_class, db_path, reviews_dir)
    html_text = (
        _render_html(payload)
        .replace("__GAME_REVIEW_CSS__", GAME_REVIEW_CSS)
        .replace("__GAME_REVIEW_JS__", GAME_REVIEW_JS)
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_text, encoding="utf-8")
    generate_pwa_assets(
        out_path.parent,
        username,
        cache_version=datetime.now(tz=timezone.utc).strftime("v%Y%m%d%H%M"),
    )
    digest_md = render_weekly_digest_markdown(payload.get("weekly_digest"), username)
    (out_path.parent / "weekly_digest.md").write_text(digest_md, encoding="utf-8")
    gh_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_summary:
        with Path(gh_summary).open("a", encoding="utf-8") as fh:
            fh.write("\n" + digest_md + "\n")
    print(
        f"[CLOUD UPDATE] Rigenerato {out_path} ({out_path.stat().st_size / 1024.0:.1f} KB) | "
        f"analizzate={payload['meta']['counts']['analyzed']}/{payload['meta']['counts']['total']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
