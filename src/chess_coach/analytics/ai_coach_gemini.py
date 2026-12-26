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
from typing import Any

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


def _connect_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.execute("PRAGMA busy_timeout = 30000;")
    return conn


def find_agy_binary() -> str | None:
    found = shutil.which("agy")
    if found:
        return found
    for cand in _AGY_FALLBACK_PATHS:
        if Path(cand).is_file():
            return cand
    return None


def _ensure_ai_table(db_path: Path) -> None:
    conn = _connect_db(db_path)
    try:
        with conn:
            conn.execute(_AI_TABLE_SQL)
    finally:
        conn.close()


def get_cached_ai_comments(db_path: Path, game_url: str) -> dict[int, str]:
    """Return cached {ply: comment_text} for a single game."""
    _ensure_ai_table(db_path)
    conn = _connect_db(db_path)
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
    conn = _connect_db(db_path)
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
    rows_to_write = [
        (game_url, int(ply), txt.strip(), model_name)
        for ply, txt in comments.items()
        if isinstance(txt, str) and txt.strip()
    ]
    if not rows_to_write:
        return 0
    _ensure_ai_table(db_path)
    now_ts = int(datetime.now(tz=timezone.utc).timestamp())
    conn = _connect_db(db_path)
    try:
        with conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO ai_move_comments
                    (game_url, ply, comment_text, model_name, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(u, p, t, m, now_ts) for u, p, t, m in rows_to_write],
            )
    finally:
        conn.close()
    return len(rows_to_write)


def extract_json_dict(raw: str) -> dict[str, Any]:
    """Robustly extract a JSON object from LLM text, handling markdown fences and trailing prose."""
    cleaned = raw.lstrip("\ufeff").strip()
    if not cleaned:
        raise RuntimeError("Risposta Gemini vuota.")

    candidates: list[str] = []
    # Prefer fenced code blocks (```json ... ``` or ``` ... ```) if present
    for fence_match in re.finditer(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL | re.IGNORECASE):
        block = fence_match.group(1).strip()
        if block:
            candidates.append(block)
    candidates.append(cleaned)

    decoder = json.JSONDecoder()
    for cand in candidates:
        # 1) Direct parse
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict) and obj:
                return obj
        except json.JSONDecodeError:
            pass

        # 2) Strip trailing commas before closing brace and retry
        no_trailing = re.sub(r",\s*}", "}", cand)
        try:
            obj = json.loads(no_trailing)
            if isinstance(obj, dict) and obj:
                return obj
        except json.JSONDecodeError:
            pass

        # 3) Incremental raw_decode from the first '{'
        start_idx = cand.find("{")
        while start_idx != -1:
            try:
                obj, _ = decoder.raw_decode(cand, start_idx)
                if isinstance(obj, dict) and obj:
                    return obj
            except json.JSONDecodeError:
                pass
            start_idx = cand.find("{", start_idx + 1)

        # 4) Greedy brace match with trailing-comma cleanup as final fallback
        brace_match = re.search(r"\{.*\}", no_trailing, re.DOTALL)
        if brace_match:
            try:
                obj = json.loads(brace_match.group(0))
                if isinstance(obj, dict) and obj:
                    return obj
            except json.JSONDecodeError:
                pass

    raise RuntimeError("Risposta Gemini non contiene un oggetto JSON valido.")


def generate_gemini_game_comments(
    db_path: Path,
    game: GameRecord,
    moves: Sequence[MoveAnalysis],
    *,
    timeout_seconds: int = 140,
    effort: str = "medium",
    model: str | None = None,
) -> dict[int, str]:
    """Generate Italian GM-Coach commentary for every move of a game using Gemini via agy."""
    agy_bin = find_agy_binary()
    if not agy_bin:
        raise RuntimeError("CLI 'agy' non trovato nel sistema.")
    if not moves:
        return {}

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
        "Sei un Grande Maestro e Coach di scacchi italiano (stile Revisione Partita di Chess.com).\n"
        f"Partita: {game.opening_name or game.eco} ({game.time_control}). Giocatore tracciato (TU): {game.username} "
        f"({game.player_color}, rating {game.player_rating}) vs {game.opponent_username} ({game.opponent_rating}).\n"
        "Scrivi un commento didattico, naturale e concreto in italiano (1-2 frasi brevi) per OGNI semimossa (ply):\n"
        "- Per i momenti chiave (BLUNDER, MISTAKE, INACCURACY, tattiche, MATTO_MANCATO, PEZZO_IN_PRESA, ZEITNOT), "
        "spiega con chiarezza cosa va storto o perché il colpo funziona, e l'idea concreta dietro la mossa migliore di Stockfish.\n"
        "- Per le mosse solide/istruttorie, evidenzia il piano strategico (sviluppo, controllo del centro, sicurezza del re, "
        "colonne aperte, struttura pedonale, attività nel finale) senza limitarti a ripetere i numeri di valutazione.\n"
        "Rispondi ESCLUSIVAMENTE con un oggetto JSON valido dove le chiavi sono i numeri di ply come stringa "
        '("1", "2", ...) e i valori sono le stringhe dei commenti, senza markdown, senza backtick e senza testo extra.\n\n'
        + "\n".join(move_lines)
    )

    cmd = [
        agy_bin,
        "--effort",
        effort,
        "--disable-slash-commands",
        "--output-format",
        "text",
        "--print-timeout",
        f"{timeout_seconds}s",
    ]
    if model:
        cmd.extend(["--model", model])
    cmd.extend(["-p", prompt])

    completed = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_seconds + 20,
        check=False,
    )
    if completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "").strip()[:300]
        raise RuntimeError(f"Errore agy ({completed.returncode}): {err}")

    parsed = extract_json_dict(completed.stdout or "")

    valid_plies = {m.ply for m in moves}
    comments: dict[int, str] = {}
    for k, v in parsed.items():
        try:
            ply_int = int(k)
        except (TypeError, ValueError):
            continue
        if ply_int not in valid_plies:
            continue
        if isinstance(v, str) and v.strip():
            comments[ply_int] = v.strip()

    if not comments:
        raise RuntimeError("Nessun commento valido estratto per i ply della partita.")

    save_ai_comments(db_path, game.game_url, comments, model_name=model or _AGY_DEFAULT_MODEL)
    return comments
