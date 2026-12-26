"""Frozen configuration contract for Chess.com Longitudinal Analytics & Coaching Suite.

All thresholds define continuous, gap-free, non-overlapping intervals.
No other module may invent configuration constants outside this contract.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Paths & Server ---
PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = PROJECT_ROOT / "data"
DB_PATH: Path = DATA_DIR / "chess_coach.db"
LEGACY_DB_PATH: Path = DATA_DIR / "chess_history.db"
EXPORTS_DIR: Path = DATA_DIR / "exports"
LOGS_DIR: Path = PROJECT_ROOT / "logs"
LOG_FILE_PATH: Path = LOGS_DIR / "chess_coach.log"
STREAMLIT_HOST: str = "127.0.0.1"
STREAMLIT_PORT: int = 8501

# --- Chess.com Public API ---
DEFAULT_USERNAME: str = "giuseppedepascali"
CHESSCOM_BASE_URL: str = "https://api.chess.com/pub"
CHESSCOM_USER_AGENT: str = "ChessCoachLocal/2.1 (username: giuseppedepascali)"
HTTP_TIMEOUT_SECONDS: float = 15.0
HTTP_MAX_RETRIES: int = 4
HTTP_BACKOFF_BASE_SECONDS: float = 1.5
MIN_FREE_DISK_MB: int = 1000

# --- Stockfish Engine (Apple Silicon ~2600+ games) ---
STOCKFISH_WORKERS: int = 4
STOCKFISH_THREADS_PER_WORKER: int = 1
STOCKFISH_HASH_MB_PER_WORKER: int = 128
STOCKFISH_FAST_DEPTH: int = 12
STOCKFISH_FAST_MOVETIME_MS: int = 80
STOCKFISH_DEEP_DEPTH: int = 16
STOCKFISH_UCI_TIMEOUT_SECONDS: float = 10.0
ANALYSIS_BATCH_COMMIT_SIZE: int = 10
DEFAULT_PV_LENGTH_PLIES: int = 4
TACTIC_MIN_NON_PAWN_PIECES: int = 2

# --- UI Polling & Score Bounds ---
POLL_INTERVAL_SECONDS: float = 1.0
MATE_SCORE_CP: int = 10000
CPL_CAP: int = 1000

# --- Move Quality Classification (continuous upper bounds, cpl >= 0) ---
# BEST:       0 <= cpl <= 10
# EXCELLENT: 10 <  cpl <= 25
# GOOD:      25 <  cpl <= 50
# INACCURACY:50 <  cpl <= 100
# MISTAKE:  100 <  cpl <= 200
# BLUNDER:  cpl > 200
CPL_BEST_MAX: int = 10
CPL_EXCELLENT_MAX: int = 25
CPL_GOOD_MAX: int = 50
CPL_INACCURACY_MAX: int = 100
CPL_MISTAKE_MAX: int = 200

# --- Tactical Highlight Detection (GREAT_TACTIC / BRILLIANT) ---
TACTIC_MIN_MULTIPV_GAP_CP: int = 200
TACTIC_SACRIFICE_MIN_MATERIAL_DROP: int = 2
TACTIC_SACRIFICE_MIN_EVAL_AFTER_CP: int = -50

# --- Recurring Opening Mistakes (Exact EPD Position) ---
OPENING_MAX_FULLMOVE: int = 12
OPENING_RECURRING_MIN_OCCURRENCES: int = 3
OPENING_RECURRING_MIN_AVG_CPL: float = 50.0
OPENING_PV_LENGTH_PLIES: int = 6

# --- Game Phases, Time Pressure & Tilt ---
ENDGAME_MAX_NON_KING_MATERIAL_PER_SIDE: int = 13
ZEITNOT_ABSOLUTE_SECONDS: float = 30.0
ZEITNOT_RELATIVE_RATIO: float = 0.10
TILT_STREAK_MIN_LOSSES: int = 2
TILT_MAX_GAP_SECONDS: int = 1800
WINNING_ADVANTAGE_CP: int = 300
LOSING_DISADVANTAGE_CP: int = -300

# --- Longitudinal Analysis & Error Evolution ---
# RESOLVED:   delta_pct <= -35.0
# IMPROVING: -35.0 < delta_pct <= -15.0
# STABLE:    -15.0 < delta_pct <= 15.0
# REGRESSING: delta_pct > 15.0
LONGITUDINAL_WINDOW_GAMES: int = 200
ERROR_TREND_RESOLVED_PCT: float = -35.0
ERROR_TREND_IMPROVING_PCT: float = -15.0
ERROR_TREND_REGRESSING_PCT: float = 15.0
NEW_STRATEGY_MIN_GAMES: int = 15

# --- Logging & Material Values ---
LOG_MAX_BYTES: int = 5 * 1024 * 1024
LOG_BACKUP_COUNT: int = 3
PIECE_MATERIAL_VALUES: dict[int, int] = {
    1: 1,  # Pawn
    2: 3,  # Knight
    3: 3,  # Bishop
    4: 5,  # Rook
    5: 9,  # Queen
    6: 0,  # King
}


def get_db_path() -> Path:
    """Return active SQLite database path, honoring CHESS_COACH_DB_PATH override."""
    override = os.environ.get("CHESS_COACH_DB_PATH", "").strip()
    if override:
        return Path(override)
    return DB_PATH
