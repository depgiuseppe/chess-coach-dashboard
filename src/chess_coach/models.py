"""Frozen domain models contract for Chess.com Longitudinal Analytics & Coaching Suite."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    FINISHED = "FINISHED"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


class MoveQuality(StrEnum):
    BEST = "BEST"
    EXCELLENT = "EXCELLENT"
    GOOD = "GOOD"
    INACCURACY = "INACCURACY"
    MISTAKE = "MISTAKE"
    BLUNDER = "BLUNDER"


class GamePhase(StrEnum):
    OPENING = "OPENING"
    MIDDLEGAME = "MIDDLEGAME"
    ENDGAME = "ENDGAME"


class ErrorTrendStatus(StrEnum):
    RESOLVED = "RESOLVED"
    IMPROVING = "IMPROVING"
    STABLE = "STABLE"
    REGRESSING = "REGRESSING"


class TacticTag(StrEnum):
    ONLY_MOVE = "ONLY_MOVE"
    SACRIFICE = "SACRIFICE"
    FORCED_MATE = "FORCED_MATE"
    TACTICAL_SWING = "TACTICAL_SWING"


@dataclass(frozen=True)
class PlayerProfile:
    username: str
    player_id: int | None
    url: str
    name: str
    title: str
    country: str
    location: str
    avatar: str
    followers: int
    joined: int
    last_online: int
    status: str
    is_streamer: bool
    clubs_json: str
    tournaments_json: str
    fetched_at: int


@dataclass(frozen=True)
class PlayerStats:
    username: str
    rapid_last: int | None
    rapid_best: int | None
    rapid_wins: int
    rapid_losses: int
    rapid_draws: int
    blitz_last: int | None
    blitz_best: int | None
    blitz_wins: int
    blitz_losses: int
    blitz_draws: int
    bullet_last: int | None
    bullet_best: int | None
    bullet_wins: int
    bullet_losses: int
    bullet_draws: int
    daily_last: int | None
    daily_best: int | None
    daily_wins: int
    daily_losses: int
    daily_draws: int
    tactics_highest: int | None
    puzzle_rush_best: int | None
    raw_json: str
    fetched_at: int


@dataclass(frozen=True)
class GameRecord:
    game_url: str
    uuid: str
    username: str
    pgn: str
    time_class: str
    time_control: str
    initial_seconds: int
    increment_seconds: int
    rated: bool
    rules: str
    end_time: int
    archive_month: str
    player_color: str
    player_rating: int
    opponent_username: str
    opponent_rating: int
    player_result: str
    opponent_result: str
    score: float
    eco: str
    opening_name: str
    chesscom_accuracy_player: float | None
    chesscom_accuracy_opponent: float | None
    total_plies: int
    castling_side: str
    queen_trade_fullmove: int | None
    analyzed: bool = False


@dataclass(frozen=True)
class MoveAnalysis:
    game_url: str
    ply: int
    fullmove: int
    mover_color: str
    is_player_move: bool
    fen_before: str
    epd_before: str
    fen_after: str
    played_move_uci: str
    played_move_san: str
    best_move_uci: str
    best_move_san: str
    pv_san: tuple[str, ...]
    eval_before_cp: int
    eval_after_cp: int
    mate_before: int | None
    mate_after: int | None
    cpl: int
    win_prob_before: float
    win_prob_after: float
    move_accuracy: float
    move_quality: MoveQuality
    game_phase: GamePhase
    missed_mate: bool
    hanging_piece: bool
    material_delta: int
    clock_remaining_s: float | None
    time_spent_s: float | None
    is_zeitnot: bool
    tactic_tag: TacticTag | None = None
    tactic_score: float | None = None
    multipv_gap_cp: int | None = None
    second_best_move_san: str | None = None


@dataclass(frozen=True)
class GameAnalysisSummary:
    game_url: str
    username: str
    end_time: int
    player_moves_count: int
    acpl_overall: float
    acpl_opening: float | None
    acpl_middlegame: float | None
    acpl_endgame: float | None
    accuracy_overall: float
    best_count: int
    excellent_count: int
    good_count: int
    inaccuracy_count: int
    mistake_count: int
    blunder_count: int
    opening_blunders: int
    middlegame_blunders: int
    endgame_blunders: int
    hanging_piece_blunders: int
    missed_mates_count: int
    zeitnot_moves_count: int
    zeitnot_blunders_count: int
    positive_sacrifices_count: int
    reached_winning_advantage: bool
    converted_winning_advantage: bool
    reached_losing_disadvantage: bool
    saved_losing_disadvantage: bool
    decided_phase: GamePhase
    analyzed_at: int


@dataclass(frozen=True)
class OpeningStats:
    eco: str
    opening_name: str
    player_color: str
    games_count: int
    wins: int
    draws: int
    losses: int
    win_pct: float
    draw_pct: float
    loss_pct: float
    score_pct: float
    avg_acpl: float | None
    avg_accuracy: float | None
    net_elo_delta: int
    classification_badge: str


@dataclass(frozen=True)
class OpeningRecurringMistakeItem:
    epd: str
    eco: str
    opening_name: str
    player_color: str
    typical_fullmove: int
    played_move_san: str
    played_move_uci: str
    occurrences: int
    avg_cpl: float
    total_impact_cpl: float
    winrate_when_played: float
    recommended_move_san: str
    recommended_move_uci: str
    recommended_pv_san: tuple[str, ...]
    last_seen_timestamp: int
    sample_game_urls: tuple[str, ...]
    corrective_note: str


@dataclass(frozen=True)
class ErrorEvolutionItem:
    category_key: str
    category_label: str
    baseline_games: int
    recent_games: int
    baseline_rate: float
    recent_rate: float
    delta_pct: float
    status: ErrorTrendStatus
    unit_label: str
    interpretation: str


@dataclass(frozen=True)
class StrategyShiftItem:
    eco: str
    opening_name: str
    player_color: str
    shift_type: str
    early_games: int
    recent_games: int
    total_games: int
    early_winrate: float | None
    recent_winrate: float | None
    first_seen_ts: int
    last_seen_ts: int
    summary_note: str


@dataclass(frozen=True)
class TopTacticItem:
    game_url: str
    ply: int
    fullmove: int
    player_color: str
    fen_before: str
    played_move_uci: str
    played_move_san: str
    second_best_move_san: str | None
    pv_san: tuple[str, ...]
    eval_before_cp: int
    eval_after_cp: int
    multipv_gap_cp: int | None
    tactic_tag: TacticTag
    tactic_score: float
    opponent_username: str
    opponent_rating: int
    end_time: int
    eco: str
    opening_name: str


@dataclass(frozen=True)
class CoachingRecommendation:
    rank: int
    area: str
    title: str
    estimated_impact_score: float
    evidence_summary: str
    action_plan: str
    drill_description: str
    related_epd: str | None = None


@dataclass(frozen=True)
class PersonalPuzzle:
    puzzle_id: str
    source_type: str
    game_url: str
    ply: int
    fullmove: int
    player_color: str
    fen_before: str
    epd_before: str
    played_move_san: str
    played_move_uci: str
    solution_move_san: str
    solution_move_uci: str
    solution_pv_san: tuple[str, ...]
    cpl_lost: int
    eco: str
    opening_name: str
    opponent_username: str
    end_time: int
    hint_text: str
    explanation: str


@dataclass(frozen=True)
class JobEvent:
    job_id: str
    session_id: str
    status: JobStatus
    phase: str
    completed_items: int
    total_items: int
    message: str
    timestamp: float
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class JobSnapshot:
    job_id: str
    session_id: str
    job_type: str
    username: str
    status: JobStatus
    phase: str
    completed_items: int
    total_items: int
    progress_ratio: float
    message: str
    started_at: float
    updated_at: float
    finished_at: float | None = None
    games_synced: int = 0
    games_analyzed: int = 0
    error_code: str | None = None
    error_user_message: str | None = None
    recent_logs: tuple[str, ...] = ()
