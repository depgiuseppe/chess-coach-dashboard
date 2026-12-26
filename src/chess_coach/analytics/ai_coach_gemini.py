"""On-demand Gemini 3.8 Flash AI Coach commentary generator via local Antigravity CLI (agy).

Uses strictly the user's Antigravity subscription (no paid API keys) and caches
every generated move commentary permanently in SQLite (ai_move_comments table).

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from chess_coach.models import GameRecord, MoveAnalysis

_AGY_DEFAULT_MODEL = "Gemini 3.8 Flash (Medium)"
_AGY_FALLBACK_PATHS = ("/Users/giuseppedepascali/.local/bin/agy", "/opt/homebrew/bin/agy")

_AI_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS ai_move_comments (
    game_url TEXT NOT NULL,
    ply INTEGER NOT NULL,
    comment_text TEXT NOT NULL,
    model_name TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (game_url, ply)
);
"""


def find_agy_binary() -> str | None:
    found = shutil.which("agy")
    if found:
        return found
    for cand in _AGY_FALLBACK_PATHS:
        if Path(cand).is_file():
            return cand
    return None


def _ensure_ai_table(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        with conn:
            conn.execute(_AI_TABLE_SQL)
    finally:
        conn.close()


def get_cached_ai_comments(db_path: Path, game_url: str) -> dict[int, str]:
    """Return cached {ply: comment_text} for a single game."""
    _ensure_ai_table(db_path)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        rows = conn.execute(
            "SELECT ply, comment_text FROM ai_move_comments WHERE game_url = ?",
            (game_url,),
        ).fetchall()
    finally:
        conn.close()
    return {int(ply): str(txt) for ply, txt in rows}


def get_all_cached_ai_comments(db_path: Path) -> dict[str, dict[int, str]]:
    """Return cached {game_url: {ply: comment_text}} across all games."""
    if not db_path.is_file():
        return {}
    _ensure_ai_table(db_path)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        rows = conn.execute(
            "SELECT game_url, ply, comment_text FROM ai_move_comments"
        ).fetchall()
    finally:
        conn.close()
    out: dict[str, dict[int, str]] = {}
    for url, ply, txt in rows:
        out.setdefault(str(url), {})[int(ply)] = str(txt)
    return out


def save_ai_comments(
    db_path: Path,
    game_url: str,
    comments: dict[int, str],
    model_name: str = _AGY_DEFAULT_MODEL,
) -> int:
    if not comments:
        return 0
    _ensure_ai_table(db_path)
    now_ts = int(datetime.now(tz=timezone.utc).timestamp())
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        with conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO ai_move_comments
                    (game_url, ply, comment_text, model_name, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(game_url, int(ply), txt.strip(), model_name, now_ts) for ply, txt in comments.items() if txt.strip()],
            )
    finally:
        conn.close()
    return len(comments)


def generate_gemini_game_comments(
    db_path: Path,
    game: GameRecord,
    moves: Sequence[MoveAnalysis],
    *,
    timeout_seconds: int = 90,
) -> dict[int, str]:
    """Generate Italian GM-Coach commentary for every move of a game using Gemini 3.8 Flash via agy."""
    agy_bin = find_agy_binary()
    if not agy_bin:
        raise RuntimeError("CLI 'agy' non trovato nel sistema.")

    move_lines: list[str] = []
    for m in moves:
        who = "TU" if m.is_player_move else "AVV"
        turn_dot = "." if m.mover_color == "white" else "..."
        ev_b = f"{m.eval_before_cp / 100.0:+.2f}"
        ev_a = f"{m.eval_after_cp / 100.0:+.2f}"
        flags = []
        if m.missed_mate:
            flags.append("MATTO_MANCATO")
        if m.hanging_piece:
            flags.append("PEZZO_IN_PRESA")
        if m.tactic_tag is not None:
            flags.append(m.tactic_tag.value)
        if m.is_zeitnot:
            flags.append("ZEITNOT")
        flag_str = f" [{','.join(flags)}]" if flags else ""
        pv = " ".join(m.pv_san[:4]) if m.pv_san else m.best_move_san
        move_lines.append(
            f"ply={m.ply} | {m.fullmove}{turn_dot}{m.played_move_san} ({who}) | "
            f"qual={m.move_quality.value} cpl={m.cpl} eval={ev_b}->{ev_a} | "
            f"best={m.best_move_san} pv=({pv}){flag_str}"
        )

    prompt = (
        "Sei un Maestro Internazionale e Coach di scacchi italiano (stile Revisione Partita di Chess.com).\n"
        f"Partita: {game.opening_name or game.eco} ({game.time_control}). Giocatore tracciato (TU): {game.username} "
        f"({game.player_color}, rating {game.player_rating}) vs {game.opponent_username} ({game.opponent_rating}).\n"
        "Scrivi un commento didattico, naturale e concreto in italiano (1-2 frasi brevi) per OGNI semimossa (ply), "
        "spiegando l'idea scacchistica (sviluppo, centro, sicurezza del re, minacce tattiche, piano, o perché la mossa migliore "
        "di Stockfish era più forte) senza limitarti a ripetere i centipedoni.\n"
        "Rispondi ESCLUSIVAMENTE con un oggetto JSON valido dove le chiavi sono i numeri di ply come stringa "
        '("1", "2", ...) e i valori sono le stringhe dei commenti, senza markdown né testo extra.\n\n'
        + "\n".join(move_lines)
    )

    completed = subprocess.run(
        [
            agy_bin,
            "--effort",
            "medium",
            "--disable-slash-commands",
            "--output-format",
            "text",
            "--print-timeout",
            f"{timeout_seconds}s",
            "-p",
            prompt,
        ],
        capture_output=True,
        text=True,
        timeout=timeout_seconds + 15,
        check=False,
    )
    if completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "").strip()[:300]
        raise RuntimeError(f"Errore agy ({completed.returncode}): {err}")

    raw = (completed.stdout or "").strip()
    # Extract JSON object even if wrapped in code fences
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise RuntimeError("Risposta Gemini non contiene un JSON valido.")

    parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        raise RuntimeError("Formato JSON inatteso dalla risposta Gemini.")

    comments: dict[int, str] = {}
    for k, v in parsed.items():
        try:
            ply_int = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(v, str) and v.strip():
            comments[ply_int] = v.strip()

    save_ai_comments(db_path, game.game_url, comments, model_name=_AGY_DEFAULT_MODEL)
    return comments
