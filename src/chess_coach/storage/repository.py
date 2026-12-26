"""SQLite persistence repository for Chess.com Longitudinal Analytics & Coaching Suite.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from chess_coach import config
from chess_coach.errors import map_sqlite_error
from chess_coach.models import (
    GameAnalysisSummary,
    GamePhase,
    GameRecord,
    MoveAnalysis,
    MoveQuality,
    PlayerProfile,
    PlayerStats,
    TacticTag,
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS player_profiles (
    username TEXT PRIMARY KEY,
    player_id INTEGER,
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    title TEXT NOT NULL,
    country TEXT NOT NULL,
    location TEXT NOT NULL,
    avatar TEXT NOT NULL,
    followers INTEGER NOT NULL,
    joined INTEGER NOT NULL,
    last_online INTEGER NOT NULL,
    status TEXT NOT NULL,
    is_streamer INTEGER NOT NULL,
    clubs_json TEXT NOT NULL,
    tournaments_json TEXT NOT NULL,
    fetched_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS player_stats (
    username TEXT PRIMARY KEY,
    rapid_last INTEGER,
    rapid_best INTEGER,
    rapid_wins INTEGER NOT NULL,
    rapid_losses INTEGER NOT NULL,
    rapid_draws INTEGER NOT NULL,
    blitz_last INTEGER,
    blitz_best INTEGER,
    blitz_wins INTEGER NOT NULL,
    blitz_losses INTEGER NOT NULL,
    blitz_draws INTEGER NOT NULL,
    bullet_last INTEGER,
    bullet_best INTEGER,
    bullet_wins INTEGER NOT NULL,
    bullet_losses INTEGER NOT NULL,
    bullet_draws INTEGER NOT NULL,
    daily_last INTEGER,
    daily_best INTEGER,
    daily_wins INTEGER NOT NULL,
    daily_losses INTEGER NOT NULL,
    daily_draws INTEGER NOT NULL,
    tactics_highest INTEGER,
    puzzle_rush_best INTEGER,
    raw_json TEXT NOT NULL,
    fetched_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS synced_archives (
    archive_url TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    archive_month TEXT NOT NULL,
    is_closed INTEGER NOT NULL,
    games_count INTEGER NOT NULL,
    etag TEXT,
    synced_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
    game_url TEXT PRIMARY KEY,
    uuid TEXT NOT NULL,
    username TEXT NOT NULL,
    pgn TEXT NOT NULL,
    time_class TEXT NOT NULL,
    time_control TEXT NOT NULL,
    initial_seconds INTEGER NOT NULL,
    increment_seconds INTEGER NOT NULL,
    rated INTEGER NOT NULL,
    rules TEXT NOT NULL,
    end_time INTEGER NOT NULL,
    archive_month TEXT NOT NULL,
    player_color TEXT NOT NULL,
    player_rating INTEGER NOT NULL,
    opponent_username TEXT NOT NULL,
    opponent_rating INTEGER NOT NULL,
    player_result TEXT NOT NULL,
    opponent_result TEXT NOT NULL,
    score REAL NOT NULL,
    eco TEXT NOT NULL,
    opening_name TEXT NOT NULL,
    chesscom_accuracy_player REAL,
    chesscom_accuracy_opponent REAL,
    total_plies INTEGER NOT NULL,
    castling_side TEXT NOT NULL,
    queen_trade_fullmove INTEGER,
    analyzed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS move_analyses (
    game_url TEXT NOT NULL,
    ply INTEGER NOT NULL,
    fullmove INTEGER NOT NULL,
    mover_color TEXT NOT NULL,
    is_player_move INTEGER NOT NULL,
    fen_before TEXT NOT NULL,
    epd_before TEXT NOT NULL,
    fen_after TEXT NOT NULL,
    played_move_uci TEXT NOT NULL,
    played_move_san TEXT NOT NULL,
    best_move_uci TEXT NOT NULL,
    best_move_san TEXT NOT NULL,
    pv_san_json TEXT NOT NULL,
    eval_before_cp INTEGER NOT NULL,
    eval_after_cp INTEGER NOT NULL,
    mate_before INTEGER,
    mate_after INTEGER,
    cpl INTEGER NOT NULL,
    win_prob_before REAL NOT NULL,
    win_prob_after REAL NOT NULL,
    move_accuracy REAL NOT NULL,
    move_quality TEXT NOT NULL,
    game_phase TEXT NOT NULL,
    missed_mate INTEGER NOT NULL,
    hanging_piece INTEGER NOT NULL,
    material_delta INTEGER NOT NULL,
    clock_remaining_s REAL,
    time_spent_s REAL,
    is_zeitnot INTEGER NOT NULL,
    tactic_tag TEXT,
    tactic_score REAL,
    multipv_gap_cp INTEGER,
    second_best_move_san TEXT,
    PRIMARY KEY (game_url, ply),
    FOREIGN KEY (game_url) REFERENCES games(game_url) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS game_summaries (
    game_url TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    end_time INTEGER NOT NULL,
    player_moves_count INTEGER NOT NULL,
    acpl_overall REAL NOT NULL,
    acpl_opening REAL,
    acpl_middlegame REAL,
    acpl_endgame REAL,
    accuracy_overall REAL NOT NULL,
    best_count INTEGER NOT NULL,
    excellent_count INTEGER NOT NULL,
    good_count INTEGER NOT NULL,
    inaccuracy_count INTEGER NOT NULL,
    mistake_count INTEGER NOT NULL,
    blunder_count INTEGER NOT NULL,
    opening_blunders INTEGER NOT NULL,
    middlegame_blunders INTEGER NOT NULL,
    endgame_blunders INTEGER NOT NULL,
    hanging_piece_blunders INTEGER NOT NULL,
    missed_mates_count INTEGER NOT NULL,
    zeitnot_moves_count INTEGER NOT NULL,
    zeitnot_blunders_count INTEGER NOT NULL,
    positive_sacrifices_count INTEGER NOT NULL,
    reached_winning_advantage INTEGER NOT NULL,
    converted_winning_advantage INTEGER NOT NULL,
    reached_losing_disadvantage INTEGER NOT NULL,
    saved_losing_disadvantage INTEGER NOT NULL,
    decided_phase TEXT NOT NULL,
    analyzed_at INTEGER NOT NULL,
    FOREIGN KEY (game_url) REFERENCES games(game_url) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_games_user_time ON games(username, time_class, end_time);
CREATE INDEX IF NOT EXISTS idx_games_user_analyzed ON games(username, rules, analyzed, end_time);
CREATE INDEX IF NOT EXISTS idx_games_eco ON games(eco, player_color);
CREATE INDEX IF NOT EXISTS idx_moves_epd ON move_analyses(epd_before, is_player_move, fullmove);
CREATE INDEX IF NOT EXISTS idx_moves_tactic ON move_analyses(tactic_tag, is_player_move);
CREATE INDEX IF NOT EXISTS idx_summaries_user_time ON game_summaries(username, end_time);
"""


def _build_game_filter_clause(
    username: str,
    *,
    alias: str = "",
    time_classes: Sequence[str] | None = None,
    start_ts: int | None = None,
    end_ts: int | None = None,
    player_color: str | None = None,
    rated_only: bool | None = None,
    min_opp_rating: int | None = None,
    max_opp_rating: int | None = None,
    rules: str | None = "chess",
    analyzed_only: bool = False,
) -> tuple[str, list[object]]:
    """Build a parameterized WHERE clause shared across game, summary, and move queries."""
    prefix = f"{alias}." if alias else ""
    clauses: list[str] = [f"LOWER({prefix}username) = LOWER(?)"]
    params: list[object] = [username.strip()]

    if rules is not None:
        clauses.append(f"{prefix}rules = ?")
        params.append(rules)
    if time_classes:
        placeholders = ",".join("?" for _ in time_classes)
        clauses.append(f"{prefix}time_class IN ({placeholders})")
        params.extend(time_classes)
    if start_ts is not None:
        clauses.append(f"{prefix}end_time >= ?")
        params.append(int(start_ts))
    if end_ts is not None:
        clauses.append(f"{prefix}end_time <= ?")
        params.append(int(end_ts))
    if player_color in ("white", "black"):
        clauses.append(f"{prefix}player_color = ?")
        params.append(player_color)
    if rated_only is not None:
        clauses.append(f"{prefix}rated = ?")
        params.append(1 if rated_only else 0)
    if min_opp_rating is not None:
        clauses.append(f"{prefix}opponent_rating >= ?")
        params.append(int(min_opp_rating))
    if max_opp_rating is not None:
        clauses.append(f"{prefix}opponent_rating <= ?")
        params.append(int(max_opp_rating))
    if analyzed_only:
        clauses.append(f"{prefix}analyzed = 1")

    return " AND ".join(clauses), params


def _row_to_game(row: sqlite3.Row) -> GameRecord:
    return GameRecord(
        game_url=str(row["game_url"]),
        uuid=str(row["uuid"]),
        username=str(row["username"]),
        pgn=str(row["pgn"]),
        time_class=str(row["time_class"]),
        time_control=str(row["time_control"]),
        initial_seconds=int(row["initial_seconds"]),
        increment_seconds=int(row["increment_seconds"]),
        rated=bool(row["rated"]),
        rules=str(row["rules"]),
        end_time=int(row["end_time"]),
        archive_month=str(row["archive_month"]),
        player_color=str(row["player_color"]),
        player_rating=int(row["player_rating"]),
        opponent_username=str(row["opponent_username"]),
        opponent_rating=int(row["opponent_rating"]),
        player_result=str(row["player_result"]),
        opponent_result=str(row["opponent_result"]),
        score=float(row["score"]),
        eco=str(row["eco"]),
        opening_name=str(row["opening_name"]),
        chesscom_accuracy_player=(
            float(row["chesscom_accuracy_player"])
            if row["chesscom_accuracy_player"] is not None
            else None
        ),
        chesscom_accuracy_opponent=(
            float(row["chesscom_accuracy_opponent"])
            if row["chesscom_accuracy_opponent"] is not None
            else None
        ),
        total_plies=int(row["total_plies"]),
        castling_side=str(row["castling_side"]),
        queen_trade_fullmove=(
            int(row["queen_trade_fullmove"])
            if row["queen_trade_fullmove"] is not None
            else None
        ),
        analyzed=bool(row["analyzed"]),
    )


def _row_to_move(row: sqlite3.Row) -> MoveAnalysis:
    pv_raw = row["pv_san_json"]
    try:
        pv_list = json.loads(pv_raw) if pv_raw else []
    except json.JSONDecodeError:
        pv_list = []
    tactic_raw = row["tactic_tag"]
    tactic_tag = TacticTag(str(tactic_raw)) if tactic_raw else None
    return MoveAnalysis(
        game_url=str(row["game_url"]),
        ply=int(row["ply"]),
        fullmove=int(row["fullmove"]),
        mover_color=str(row["mover_color"]),
        is_player_move=bool(row["is_player_move"]),
        fen_before=str(row["fen_before"]),
        epd_before=str(row["epd_before"]),
        fen_after=str(row["fen_after"]),
        played_move_uci=str(row["played_move_uci"]),
        played_move_san=str(row["played_move_san"]),
        best_move_uci=str(row["best_move_uci"]),
        best_move_san=str(row["best_move_san"]),
        pv_san=tuple(str(m) for m in pv_list),
        eval_before_cp=int(row["eval_before_cp"]),
        eval_after_cp=int(row["eval_after_cp"]),
        mate_before=int(row["mate_before"]) if row["mate_before"] is not None else None,
        mate_after=int(row["mate_after"]) if row["mate_after"] is not None else None,
        cpl=int(row["cpl"]),
        win_prob_before=float(row["win_prob_before"]),
        win_prob_after=float(row["win_prob_after"]),
        move_accuracy=float(row["move_accuracy"]),
        move_quality=MoveQuality(str(row["move_quality"])),
        game_phase=GamePhase(str(row["game_phase"])),
        missed_mate=bool(row["missed_mate"]),
        hanging_piece=bool(row["hanging_piece"]),
        material_delta=int(row["material_delta"]),
        clock_remaining_s=(
            float(row["clock_remaining_s"]) if row["clock_remaining_s"] is not None else None
        ),
        time_spent_s=float(row["time_spent_s"]) if row["time_spent_s"] is not None else None,
        is_zeitnot=bool(row["is_zeitnot"]),
        tactic_tag=tactic_tag,
        tactic_score=float(row["tactic_score"]) if row["tactic_score"] is not None else None,
        multipv_gap_cp=int(row["multipv_gap_cp"]) if row["multipv_gap_cp"] is not None else None,
        second_best_move_san=(
            str(row["second_best_move_san"]) if row["second_best_move_san"] is not None else None
        ),
    )


def _row_to_summary(row: sqlite3.Row) -> GameAnalysisSummary:
    return GameAnalysisSummary(
        game_url=str(row["game_url"]),
        username=str(row["username"]),
        end_time=int(row["end_time"]),
        player_moves_count=int(row["player_moves_count"]),
        acpl_overall=float(row["acpl_overall"]),
        acpl_opening=float(row["acpl_opening"]) if row["acpl_opening"] is not None else None,
        acpl_middlegame=(
            float(row["acpl_middlegame"]) if row["acpl_middlegame"] is not None else None
        ),
        acpl_endgame=float(row["acpl_endgame"]) if row["acpl_endgame"] is not None else None,
        accuracy_overall=float(row["accuracy_overall"]),
        best_count=int(row["best_count"]),
        excellent_count=int(row["excellent_count"]),
        good_count=int(row["good_count"]),
        inaccuracy_count=int(row["inaccuracy_count"]),
        mistake_count=int(row["mistake_count"]),
        blunder_count=int(row["blunder_count"]),
        opening_blunders=int(row["opening_blunders"]),
        middlegame_blunders=int(row["middlegame_blunders"]),
        endgame_blunders=int(row["endgame_blunders"]),
        hanging_piece_blunders=int(row["hanging_piece_blunders"]),
        missed_mates_count=int(row["missed_mates_count"]),
        zeitnot_moves_count=int(row["zeitnot_moves_count"]),
        zeitnot_blunders_count=int(row["zeitnot_blunders_count"]),
        positive_sacrifices_count=int(row["positive_sacrifices_count"]),
        reached_winning_advantage=bool(row["reached_winning_advantage"]),
        converted_winning_advantage=bool(row["converted_winning_advantage"]),
        reached_losing_disadvantage=bool(row["reached_losing_disadvantage"]),
        saved_losing_disadvantage=bool(row["saved_losing_disadvantage"]),
        decided_phase=GamePhase(str(row["decided_phase"])),
        analyzed_at=int(row["analyzed_at"]),
    )


def _score_from_result(result: str) -> float:
    if result == "win":
        return 1.0
    if result in {
        "agreed",
        "repetition",
        "stalemate",
        "insufficient",
        "50move",
        "timevsinsufficient",
    }:
        return 0.5
    return 0.0


def _parse_time_control_parts(time_control: str) -> tuple[int, int]:
    tc = (time_control or "").strip()
    if not tc or "/" in tc:
        return 0, 0
    if "+" in tc:
        base_str, inc_str = tc.split("+", 1)
        try:
            return int(base_str), int(inc_str)
        except ValueError:
            return 0, 0
    try:
        return int(tc), 0
    except ValueError:
        return 0, 0


class Repository:
    """Thread-safe SQLite repository storing Chess.com data and Stockfish analyses."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else config.get_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self, context: str = "sqlite") -> Iterator[sqlite3.Connection]:
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=15.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 10000;")
            yield conn
        except sqlite3.Error as exc:
            raise map_sqlite_error(exc, context=context) from exc
        finally:
            if conn is not None:
                conn.close()

    def initialize(self) -> None:
        """Create schema and indexes; import legacy v1 games if DB is empty."""
        with self._connect("initialize") as conn:
            with conn:
                conn.executescript(_SCHEMA_SQL)
        if self.db_path.resolve() == config.DB_PATH.resolve():
            self._maybe_import_legacy_db()

    def _maybe_import_legacy_db(self) -> None:
        legacy_path = config.LEGACY_DB_PATH
        if not legacy_path.is_file():
            return
        with self._connect("check_empty_for_legacy_import") as conn:
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM games").fetchone()
            if count_row is not None and int(count_row["cnt"]) > 0:
                return

        legacy_conn: sqlite3.Connection | None = None
        try:
            legacy_conn = sqlite3.connect(f"file:{legacy_path}?mode=ro", uri=True)
            legacy_conn.row_factory = sqlite3.Row
            tables = {
                str(r["name"])
                for r in legacy_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "games" not in tables:
                return
            rows = legacy_conn.execute("SELECT * FROM games").fetchall()
        except sqlite3.Error:
            return
        finally:
            if legacy_conn is not None:
                legacy_conn.close()

        imported: list[GameRecord] = []
        default_user = config.DEFAULT_USERNAME
        for row in rows:
            white_user = str(row["white_username"] or "")
            black_user = str(row["black_username"] or "")
            if white_user.lower() == default_user.lower():
                player_color = "white"
                player_rating = int(row["white_rating"] or 0)
                opp_user = black_user
                opp_rating = int(row["black_rating"] or 0)
                player_res = str(row["white_result"] or "")
                opp_res = str(row["black_result"] or "")
            elif black_user.lower() == default_user.lower():
                player_color = "black"
                player_rating = int(row["black_rating"] or 0)
                opp_user = white_user
                opp_rating = int(row["white_rating"] or 0)
                player_res = str(row["black_result"] or "")
                opp_res = str(row["white_result"] or "")
            else:
                continue

            raw_id = str(row["id"] or "")
            game_url = (
                raw_id
                if raw_id.startswith("http")
                else f"https://www.chess.com/game/live/{raw_id}"
            )
            end_time = int(row["end_time"] or 0)
            archive_month = (
                datetime.fromtimestamp(end_time, tz=timezone.utc).strftime("%Y-%m")
                if end_time > 0
                else "1970-01"
            )
            tc = str(row["time_control"] or "")
            init_s, inc_s = _parse_time_control_parts(tc)
            imported.append(
                GameRecord(
                    game_url=game_url,
                    uuid=raw_id,
                    username=default_user,
                    pgn=str(row["pgn"] or ""),
                    time_class=str(row["time_class"] or "rapid"),
                    time_control=tc,
                    initial_seconds=init_s,
                    increment_seconds=inc_s,
                    rated=True,
                    rules="chess",
                    end_time=end_time,
                    archive_month=archive_month,
                    player_color=player_color,
                    player_rating=player_rating,
                    opponent_username=opp_user,
                    opponent_rating=opp_rating,
                    player_result=player_res,
                    opponent_result=opp_res,
                    score=_score_from_result(player_res),
                    eco=str(row["eco"] or ""),
                    opening_name=str(row["opening_name"] or ""),
                    chesscom_accuracy_player=None,
                    chesscom_accuracy_opponent=None,
                    total_plies=int(row["ply_count"] or 0),
                    castling_side="unknown",
                    queen_trade_fullmove=None,
                    analyzed=False,
                )
            )
        if imported:
            self.upsert_games(imported)

    # --- Profile & Stats ---

    def save_profile(self, profile: PlayerProfile) -> None:
        with self._connect("save_profile") as conn:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO player_profiles (
                        username, player_id, url, name, title, country, location, avatar,
                        followers, joined, last_online, status, is_streamer,
                        clubs_json, tournaments_json, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        profile.username.lower(),
                        profile.player_id,
                        profile.url,
                        profile.name,
                        profile.title,
                        profile.country,
                        profile.location,
                        profile.avatar,
                        profile.followers,
                        profile.joined,
                        profile.last_online,
                        profile.status,
                        1 if profile.is_streamer else 0,
                        profile.clubs_json,
                        profile.tournaments_json,
                        profile.fetched_at,
                    ),
                )

    def get_profile(self, username: str) -> PlayerProfile | None:
        with self._connect("get_profile") as conn:
            row = conn.execute(
                "SELECT * FROM player_profiles WHERE LOWER(username) = LOWER(?)",
                (username.strip(),),
            ).fetchone()
        if row is None:
            return None
        return PlayerProfile(
            username=str(row["username"]),
            player_id=int(row["player_id"]) if row["player_id"] is not None else None,
            url=str(row["url"]),
            name=str(row["name"]),
            title=str(row["title"]),
            country=str(row["country"]),
            location=str(row["location"]),
            avatar=str(row["avatar"]),
            followers=int(row["followers"]),
            joined=int(row["joined"]),
            last_online=int(row["last_online"]),
            status=str(row["status"]),
            is_streamer=bool(row["is_streamer"]),
            clubs_json=str(row["clubs_json"]),
            tournaments_json=str(row["tournaments_json"]),
            fetched_at=int(row["fetched_at"]),
        )

    def save_stats(self, stats: PlayerStats) -> None:
        with self._connect("save_stats") as conn:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO player_stats (
                        username,
                        rapid_last, rapid_best, rapid_wins, rapid_losses, rapid_draws,
                        blitz_last, blitz_best, blitz_wins, blitz_losses, blitz_draws,
                        bullet_last, bullet_best, bullet_wins, bullet_losses, bullet_draws,
                        daily_last, daily_best, daily_wins, daily_losses, daily_draws,
                        tactics_highest, puzzle_rush_best, raw_json, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        stats.username.lower(),
                        stats.rapid_last,
                        stats.rapid_best,
                        stats.rapid_wins,
                        stats.rapid_losses,
                        stats.rapid_draws,
                        stats.blitz_last,
                        stats.blitz_best,
                        stats.blitz_wins,
                        stats.blitz_losses,
                        stats.blitz_draws,
                        stats.bullet_last,
                        stats.bullet_best,
                        stats.bullet_wins,
                        stats.bullet_losses,
                        stats.bullet_draws,
                        stats.daily_last,
                        stats.daily_best,
                        stats.daily_wins,
                        stats.daily_losses,
                        stats.daily_draws,
                        stats.tactics_highest,
                        stats.puzzle_rush_best,
                        stats.raw_json,
                        stats.fetched_at,
                    ),
                )

    def get_stats(self, username: str) -> PlayerStats | None:
        with self._connect("get_stats") as conn:
            row = conn.execute(
                "SELECT * FROM player_stats WHERE LOWER(username) = LOWER(?)",
                (username.strip(),),
            ).fetchone()
        if row is None:
            return None
        return PlayerStats(
            username=str(row["username"]),
            rapid_last=int(row["rapid_last"]) if row["rapid_last"] is not None else None,
            rapid_best=int(row["rapid_best"]) if row["rapid_best"] is not None else None,
            rapid_wins=int(row["rapid_wins"]),
            rapid_losses=int(row["rapid_losses"]),
            rapid_draws=int(row["rapid_draws"]),
            blitz_last=int(row["blitz_last"]) if row["blitz_last"] is not None else None,
            blitz_best=int(row["blitz_best"]) if row["blitz_best"] is not None else None,
            blitz_wins=int(row["blitz_wins"]),
            blitz_losses=int(row["blitz_losses"]),
            blitz_draws=int(row["blitz_draws"]),
            bullet_last=int(row["bullet_last"]) if row["bullet_last"] is not None else None,
            bullet_best=int(row["bullet_best"]) if row["bullet_best"] is not None else None,
            bullet_wins=int(row["bullet_wins"]),
            bullet_losses=int(row["bullet_losses"]),
            bullet_draws=int(row["bullet_draws"]),
            daily_last=int(row["daily_last"]) if row["daily_last"] is not None else None,
            daily_best=int(row["daily_best"]) if row["daily_best"] is not None else None,
            daily_wins=int(row["daily_wins"]),
            daily_losses=int(row["daily_losses"]),
            daily_draws=int(row["daily_draws"]),
            tactics_highest=(
                int(row["tactics_highest"]) if row["tactics_highest"] is not None else None
            ),
            puzzle_rush_best=(
                int(row["puzzle_rush_best"]) if row["puzzle_rush_best"] is not None else None
            ),
            raw_json=str(row["raw_json"]),
            fetched_at=int(row["fetched_at"]),
        )

    # --- Archive Incremental Tracking ---

    def get_closed_synced_archives(self, username: str) -> set[str]:
        with self._connect("get_closed_synced_archives") as conn:
            rows = conn.execute(
                """
                SELECT archive_url FROM synced_archives
                WHERE LOWER(username) = LOWER(?) AND is_closed = 1
                """,
                (username.strip(),),
            ).fetchall()
        return {str(r["archive_url"]) for r in rows}

    def mark_archive_synced(
        self,
        username: str,
        archive_url: str,
        archive_month: str,
        is_closed: bool,
        games_count: int,
        etag: str | None = None,
    ) -> None:
        now_ts = int(datetime.now(tz=timezone.utc).timestamp())
        with self._connect("mark_archive_synced") as conn:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO synced_archives (
                        archive_url, username, archive_month, is_closed,
                        games_count, etag, synced_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        archive_url,
                        username.lower(),
                        archive_month,
                        1 if is_closed else 0,
                        int(games_count),
                        etag,
                        now_ts,
                    ),
                )

    # --- Games ---

    def upsert_games(self, games: Sequence[GameRecord]) -> int:
        """Insert games deduplicating by game_url; preserve analyzed=1 if already set."""
        if not games:
            return 0
        inserted = 0
        with self._connect("upsert_games") as conn:
            with conn:
                before_changes = conn.total_changes
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO games (
                        game_url, uuid, username, pgn, time_class, time_control,
                        initial_seconds, increment_seconds, rated, rules, end_time,
                        archive_month, player_color, player_rating,
                        opponent_username, opponent_rating,
                        player_result, opponent_result, score, eco, opening_name,
                        chesscom_accuracy_player, chesscom_accuracy_opponent,
                        total_plies, castling_side, queen_trade_fullmove, analyzed
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            g.game_url,
                            g.uuid,
                            g.username.lower(),
                            g.pgn,
                            g.time_class,
                            g.time_control,
                            g.initial_seconds,
                            g.increment_seconds,
                            1 if g.rated else 0,
                            g.rules,
                            g.end_time,
                            g.archive_month,
                            g.player_color,
                            g.player_rating,
                            g.opponent_username,
                            g.opponent_rating,
                            g.player_result,
                            g.opponent_result,
                            g.score,
                            g.eco,
                            g.opening_name,
                            g.chesscom_accuracy_player,
                            g.chesscom_accuracy_opponent,
                            g.total_plies,
                            g.castling_side,
                            g.queen_trade_fullmove,
                            1 if g.analyzed else 0,
                        )
                        for g in games
                    ],
                )
                inserted = conn.total_changes - before_changes
        return inserted

    def query_games(
        self,
        username: str,
        *,
        time_classes: Sequence[str] | None = None,
        start_ts: int | None = None,
        end_ts: int | None = None,
        player_color: str | None = None,
        rated_only: bool | None = None,
        min_opp_rating: int | None = None,
        max_opp_rating: int | None = None,
        rules: str | None = "chess",
        analyzed_only: bool = False,
    ) -> list[GameRecord]:
        where_sql, params = _build_game_filter_clause(
            username,
            time_classes=time_classes,
            start_ts=start_ts,
            end_ts=end_ts,
            player_color=player_color,
            rated_only=rated_only,
            min_opp_rating=min_opp_rating,
            max_opp_rating=max_opp_rating,
            rules=rules,
            analyzed_only=analyzed_only,
        )
        with self._connect("query_games") as conn:
            rows = conn.execute(
                f"SELECT * FROM games WHERE {where_sql} ORDER BY end_time ASC",
                params,
            ).fetchall()
        return [_row_to_game(r) for r in rows]

    def get_unanalyzed_standard_games(
        self,
        username: str,
        *,
        time_classes: Sequence[str] | None = None,
        limit: int | None = None,
    ) -> list[GameRecord]:
        where_sql, params = _build_game_filter_clause(
            username,
            time_classes=time_classes,
            rules="chess",
            analyzed_only=False,
        )
        sql = (
            f"SELECT * FROM games WHERE {where_sql} AND analyzed = 0 "
            "AND LENGTH(TRIM(pgn)) > 0 ORDER BY end_time DESC"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._connect("get_unanalyzed_standard_games") as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_game(r) for r in rows]

    def count_games_status(
        self,
        username: str,
        time_classes: Sequence[str] | None = None,
    ) -> dict[str, int]:
        where_sql, params = _build_game_filter_clause(
            username,
            time_classes=time_classes,
            rules="chess",
            analyzed_only=False,
        )
        with self._connect("count_games_status") as conn:
            row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN analyzed = 1 THEN 1 ELSE 0 END) AS analyzed_count,
                    SUM(CASE WHEN analyzed = 0 THEN 1 ELSE 0 END) AS pending_count
                FROM games WHERE {where_sql}
                """,
                params,
            ).fetchone()
        if row is None:
            return {"total": 0, "analyzed": 0, "pending": 0}
        return {
            "total": int(row["total"] or 0),
            "analyzed": int(row["analyzed_count"] or 0),
            "pending": int(row["pending_count"] or 0),
        }

    # --- Engine Analysis Batches & Queries ---

    def save_analyzed_batch(
        self,
        batch: Sequence[tuple[str, Sequence[MoveAnalysis], GameAnalysisSummary]],
    ) -> int:
        """Atomically persist a batch of analyzed games, move rows, and summaries."""
        if not batch:
            return 0
        with self._connect("save_analyzed_batch") as conn:
            with conn:
                for game_url, moves, summary in batch:
                    conn.execute("DELETE FROM move_analyses WHERE game_url = ?", (game_url,))
                    if moves:
                        conn.executemany(
                            """
                            INSERT INTO move_analyses (
                                game_url, ply, fullmove, mover_color, is_player_move,
                                fen_before, epd_before, fen_after,
                                played_move_uci, played_move_san, best_move_uci, best_move_san,
                                pv_san_json, eval_before_cp, eval_after_cp,
                                mate_before, mate_after, cpl,
                                win_prob_before, win_prob_after, move_accuracy,
                                move_quality, game_phase, missed_mate, hanging_piece,
                                material_delta, clock_remaining_s, time_spent_s, is_zeitnot,
                                tactic_tag, tactic_score, multipv_gap_cp, second_best_move_san
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            [
                                (
                                    m.game_url,
                                    m.ply,
                                    m.fullmove,
                                    m.mover_color,
                                    1 if m.is_player_move else 0,
                                    m.fen_before,
                                    m.epd_before,
                                    m.fen_after,
                                    m.played_move_uci,
                                    m.played_move_san,
                                    m.best_move_uci,
                                    m.best_move_san,
                                    json.dumps(list(m.pv_san)),
                                    m.eval_before_cp,
                                    m.eval_after_cp,
                                    m.mate_before,
                                    m.mate_after,
                                    m.cpl,
                                    m.win_prob_before,
                                    m.win_prob_after,
                                    m.move_accuracy,
                                    m.move_quality.value,
                                    m.game_phase.value,
                                    1 if m.missed_mate else 0,
                                    1 if m.hanging_piece else 0,
                                    m.material_delta,
                                    m.clock_remaining_s,
                                    m.time_spent_s,
                                    1 if m.is_zeitnot else 0,
                                    m.tactic_tag.value if m.tactic_tag is not None else None,
                                    m.tactic_score,
                                    m.multipv_gap_cp,
                                    m.second_best_move_san,
                                )
                                for m in moves
                            ],
                        )
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO game_summaries (
                            game_url, username, end_time, player_moves_count,
                            acpl_overall, acpl_opening, acpl_middlegame, acpl_endgame,
                            accuracy_overall, best_count, excellent_count, good_count,
                            inaccuracy_count, mistake_count, blunder_count,
                            opening_blunders, middlegame_blunders, endgame_blunders,
                            hanging_piece_blunders, missed_mates_count,
                            zeitnot_moves_count, zeitnot_blunders_count,
                            positive_sacrifices_count,
                            reached_winning_advantage, converted_winning_advantage,
                            reached_losing_disadvantage, saved_losing_disadvantage,
                            decided_phase, analyzed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            summary.game_url,
                            summary.username.lower(),
                            summary.end_time,
                            summary.player_moves_count,
                            summary.acpl_overall,
                            summary.acpl_opening,
                            summary.acpl_middlegame,
                            summary.acpl_endgame,
                            summary.accuracy_overall,
                            summary.best_count,
                            summary.excellent_count,
                            summary.good_count,
                            summary.inaccuracy_count,
                            summary.mistake_count,
                            summary.blunder_count,
                            summary.opening_blunders,
                            summary.middlegame_blunders,
                            summary.endgame_blunders,
                            summary.hanging_piece_blunders,
                            summary.missed_mates_count,
                            summary.zeitnot_moves_count,
                            summary.zeitnot_blunders_count,
                            summary.positive_sacrifices_count,
                            1 if summary.reached_winning_advantage else 0,
                            1 if summary.converted_winning_advantage else 0,
                            1 if summary.reached_losing_disadvantage else 0,
                            1 if summary.saved_losing_disadvantage else 0,
                            summary.decided_phase.value,
                            summary.analyzed_at,
                        ),
                    )
                    conn.execute("UPDATE games SET analyzed = 1 WHERE game_url = ?", (game_url,))
        return len(batch)

    def get_summaries_for_filter(
        self,
        username: str,
        *,
        time_classes: Sequence[str] | None = None,
        start_ts: int | None = None,
        end_ts: int | None = None,
        player_color: str | None = None,
        rated_only: bool | None = None,
        min_opp_rating: int | None = None,
        max_opp_rating: int | None = None,
        rules: str | None = "chess",
    ) -> dict[str, GameAnalysisSummary]:
        """Fetch GameAnalysisSummary rows joined directly against games filter."""
        where_sql, params = _build_game_filter_clause(
            username,
            alias="g",
            time_classes=time_classes,
            start_ts=start_ts,
            end_ts=end_ts,
            player_color=player_color,
            rated_only=rated_only,
            min_opp_rating=min_opp_rating,
            max_opp_rating=max_opp_rating,
            rules=rules,
            analyzed_only=True,
        )
        with self._connect("get_summaries_for_filter") as conn:
            rows = conn.execute(
                f"""
                SELECT s.* FROM game_summaries s
                INNER JOIN games g ON g.game_url = s.game_url
                WHERE {where_sql}
                ORDER BY s.end_time ASC
                """,
                params,
            ).fetchall()
        return {str(r["game_url"]): _row_to_summary(r) for r in rows}

    def get_player_moves_for_filter(
        self,
        username: str,
        *,
        time_classes: Sequence[str] | None = None,
        start_ts: int | None = None,
        end_ts: int | None = None,
        player_color: str | None = None,
        rated_only: bool | None = None,
        min_opp_rating: int | None = None,
        max_opp_rating: int | None = None,
        rules: str | None = "chess",
        max_fullmove: int | None = None,
        tactics_only: bool = False,
        min_quality: MoveQuality | None = None,
    ) -> list[MoveAnalysis]:
        """Fetch player MoveAnalysis rows via direct SQL JOIN to avoid large IN lists."""
        where_sql, params = _build_game_filter_clause(
            username,
            alias="g",
            time_classes=time_classes,
            start_ts=start_ts,
            end_ts=end_ts,
            player_color=player_color,
            rated_only=rated_only,
            min_opp_rating=min_opp_rating,
            max_opp_rating=max_opp_rating,
            rules=rules,
            analyzed_only=True,
        )
        extra: list[str] = ["m.is_player_move = 1"]
        if max_fullmove is not None:
            extra.append("m.fullmove <= ?")
            params.append(int(max_fullmove))
        if tactics_only:
            extra.append("m.tactic_tag IS NOT NULL")
        if min_quality == MoveQuality.BLUNDER:
            extra.append("m.move_quality = ?")
            params.append(MoveQuality.BLUNDER.value)

        full_where = f"{where_sql} AND {' AND '.join(extra)}"
        with self._connect("get_player_moves_for_filter") as conn:
            rows = conn.execute(
                f"""
                SELECT m.* FROM move_analyses m
                INNER JOIN games g ON g.game_url = m.game_url
                WHERE {full_where}
                ORDER BY g.end_time ASC, m.ply ASC
                """,
                params,
            ).fetchall()
        return [_row_to_move(r) for r in rows]

    def get_moves_for_game(self, game_url: str) -> list[MoveAnalysis]:
        with self._connect("get_moves_for_game") as conn:
            rows = conn.execute(
                "SELECT * FROM move_analyses WHERE game_url = ? ORDER BY ply ASC",
                (game_url,),
            ).fetchall()
        return [_row_to_move(r) for r in rows]
