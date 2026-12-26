"""Incremental Chess.com Public API client using httpx with retry/backoff.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

import io
import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import chess
import chess.pgn
import httpx

from chess_coach import config
from chess_coach.env_check import check_disk_space
from chess_coach.errors import (
    ChessComApiError,
    JobCancelledError,
    RateLimitError,
    map_httpx_error,
)
from chess_coach.models import GameRecord, PlayerProfile, PlayerStats
from chess_coach.storage.repository import Repository

logger = logging.getLogger("chess_coach.clients.chesscom")

_DRAW_RESULTS: frozenset[str] = frozenset(
    {
        "agreed",
        "repetition",
        "stalemate",
        "insufficient",
        "50move",
        "timevsinsufficient",
    }
)


def _sleep_with_cancel(seconds: float, cancel_event: threading.Event | None) -> None:
    if seconds <= 0:
        return
    if cancel_event is None:
        time.sleep(seconds)
        return
    if cancel_event.wait(timeout=seconds):
        raise JobCancelledError("Sincronizzazione Chess.com annullata dall'utente.")


def _parse_time_control(tc: str) -> tuple[int, int]:
    cleaned = (tc or "").strip()
    if not cleaned or "/" in cleaned:
        return 0, 0
    if "+" in cleaned:
        left, right = cleaned.split("+", 1)
        try:
            return int(left), int(right)
        except ValueError:
            return 0, 0
    try:
        return int(cleaned), 0
    except ValueError:
        return 0, 0


def _result_to_score(result: str) -> float:
    if result == "win":
        return 1.0
    if result in _DRAW_RESULTS:
        return 0.5
    return 0.0


def _extract_archive_month(archive_url: str) -> str:
    parts = archive_url.rstrip("/").split("/")
    if len(parts) >= 2 and parts[-2].isdigit() and parts[-1].isdigit():
        return f"{parts[-2]}-{parts[-1].zfill(2)}"
    return "1970-01"


def _extract_pgn_style_features(
    pgn_text: str,
    player_color: str,
) -> tuple[str, str, int, str, int | None]:
    """Extract (eco, opening_name, total_plies, castling_side, queen_trade_fullmove)."""
    if not pgn_text or not pgn_text.strip():
        return "", "", 0, "none", None

    try:
        game = chess.pgn.read_game(io.StringIO(pgn_text))
    except Exception:
        return "", "", 0, "none", None

    if game is None:
        return "", "", 0, "none", None

    eco = game.headers.get("ECO", "").strip()
    opening_name = game.headers.get("Opening", "").strip()
    if not opening_name and "ECOUrl" in game.headers:
        slug = game.headers["ECOUrl"].rstrip("/").split("/")[-1]
        opening_name = slug.replace("-", " ").title()

    board = game.board()
    target_color = chess.WHITE if player_color == "white" else chess.BLACK
    castling_side = "none"
    queen_trade_fullmove: int | None = None
    total_plies = 0

    for move in game.mainline_moves():
        total_plies += 1
        mover = board.turn
        if mover == target_color and board.is_castling(move) and castling_side == "none":
            castling_side = "kingside" if board.is_kingside_castling(move) else "queenside"
        board.push(move)

        if queen_trade_fullmove is None:
            white_q = len(board.pieces(chess.QUEEN, chess.WHITE))
            black_q = len(board.pieces(chess.QUEEN, chess.BLACK))
            if white_q == 0 and black_q == 0:
                queen_trade_fullmove = (total_plies + 1) // 2

    return eco, opening_name, total_plies, castling_side, queen_trade_fullmove


def _stat_block(raw: dict[str, Any], key: str) -> tuple[int | None, int | None, int, int, int]:
    block = raw.get(key)
    if not isinstance(block, dict):
        return None, None, 0, 0, 0
    last_rating = block.get("last", {}).get("rating") if isinstance(block.get("last"), dict) else None
    best_rating = block.get("best", {}).get("rating") if isinstance(block.get("best"), dict) else None
    record = block.get("record") if isinstance(block.get("record"), dict) else {}
    return (
        int(last_rating) if last_rating is not None else None,
        int(best_rating) if best_rating is not None else None,
        int(record.get("win", 0) or 0),
        int(record.get("loss", 0) or 0),
        int(record.get("draw", 0) or 0),
    )


class ChessComClient:
    """HTTP client for public Chess.com endpoints with retry, backoff, and delta sync."""

    def __init__(
        self,
        *,
        base_url: str = config.CHESSCOM_BASE_URL,
        user_agent: str = config.CHESSCOM_USER_AGENT,
        timeout_seconds: float = config.HTTP_TIMEOUT_SECONDS,
        max_retries: int = config.HTTP_MAX_RETRIES,
        backoff_base_seconds: float = config.HTTP_BACKOFF_BASE_SECONDS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self._client = httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            timeout=self.timeout_seconds,
            transport=transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ChessComClient:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def _get_json(
        self,
        url: str,
        *,
        cancel_event: threading.Event | None = None,
        allow_404_empty: bool = False,
    ) -> dict[str, Any]:
        last_error: ChessComApiError | None = None

        for attempt in range(self.max_retries):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("Richiesta annullata dall'utente.")

            try:
                response = self._client.get(url)
            except httpx.HTTPError as exc:
                last_error = map_httpx_error(exc, url=url)
                if attempt + 1 < self.max_retries:
                    delay = self.backoff_base_seconds * (2**attempt)
                    logger.warning("Errore di rete su %s (%s). Retry tra %.2fs", url, exc, delay)
                    _sleep_with_cancel(delay, cancel_event)
                    continue
                raise last_error from exc

            if response.status_code == 200:
                try:
                    data = response.json()
                except ValueError as exc:
                    raise ChessComApiError(
                        user_message=f"Risposta JSON non valida da Chess.com ({url}).",
                        code="CHESSCOM_INVALID_JSON",
                        status_code=200,
                        cause=exc,
                    ) from exc
                if not isinstance(data, dict):
                    raise ChessComApiError(
                        user_message=f"Formato payload inatteso da Chess.com ({url}).",
                        code="CHESSCOM_INVALID_PAYLOAD",
                        status_code=200,
                    )
                return data

            if response.status_code == 404 and allow_404_empty:
                return {}

            if response.status_code == 429:
                retry_header = response.headers.get("Retry-After")
                retry_after: float | None = None
                if retry_header:
                    try:
                        retry_after = float(retry_header)
                    except ValueError:
                        retry_after = None
                if attempt + 1 < self.max_retries:
                    delay = (
                        retry_after
                        if retry_after is not None and retry_after > 0
                        else self.backoff_base_seconds * (2**attempt)
                    )
                    logger.warning("HTTP 429 su %s. Retry tra %.2fs", url, delay)
                    _sleep_with_cancel(delay, cancel_event)
                    continue
                raise RateLimitError(
                    user_message=f"Limite richieste Chess.com superato (429) su {url}.",
                    retry_after=retry_after,
                )

            if response.status_code in (500, 502, 503, 504):
                if attempt + 1 < self.max_retries:
                    delay = self.backoff_base_seconds * (2**attempt)
                    logger.warning("HTTP %s su %s. Retry tra %.2fs", response.status_code, url, delay)
                    _sleep_with_cancel(delay, cancel_event)
                    continue
                raise ChessComApiError(
                    user_message=f"Errore server Chess.com (HTTP {response.status_code}) su {url}.",
                    code="CHESSCOM_SERVER_ERROR",
                    status_code=response.status_code,
                )

            status_exc = httpx.HTTPStatusError(
                f"HTTP {response.status_code}",
                request=response.request,
                response=response,
            )
            raise map_httpx_error(status_exc, url=url)

        if last_error is not None:
            raise last_error
        raise ChessComApiError(user_message=f"Richiesta fallita verso {url}.")

    def fetch_profile(
        self,
        username: str,
        *,
        clubs: list[dict[str, Any]] | None = None,
        tournaments: dict[str, Any] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> PlayerProfile:
        uname = username.strip().lower()
        data = self._get_json(f"{self.base_url}/player/{uname}", cancel_event=cancel_event)
        clubs_data = clubs if clubs is not None else self.fetch_clubs(uname, cancel_event=cancel_event)
        tourn_data = (
            tournaments
            if tournaments is not None
            else self.fetch_tournaments(uname, cancel_event=cancel_event)
        )
        now_ts = int(datetime.now(tz=timezone.utc).timestamp())
        return PlayerProfile(
            username=str(data.get("username", uname)),
            player_id=int(data["player_id"]) if data.get("player_id") is not None else None,
            url=str(data.get("url", f"https://www.chess.com/member/{uname}")),
            name=str(data.get("name", "")),
            title=str(data.get("title", "")),
            country=str(data.get("country", "")).rstrip("/").split("/")[-1],
            location=str(data.get("location", "")),
            avatar=str(data.get("avatar", "")),
            followers=int(data.get("followers", 0) or 0),
            joined=int(data.get("joined", 0) or 0),
            last_online=int(data.get("last_online", 0) or 0),
            status=str(data.get("status", "")),
            is_streamer=bool(data.get("is_streamer", False)),
            clubs_json=json.dumps(clubs_data, ensure_ascii=False),
            tournaments_json=json.dumps(tourn_data, ensure_ascii=False),
            fetched_at=now_ts,
        )

    def fetch_stats(
        self,
        username: str,
        *,
        cancel_event: threading.Event | None = None,
    ) -> PlayerStats:
        uname = username.strip().lower()
        raw = self._get_json(f"{self.base_url}/player/{uname}/stats", cancel_event=cancel_event)
        r_last, r_best, r_w, r_l, r_d = _stat_block(raw, "chess_rapid")
        b_last, b_best, b_w, b_l, b_d = _stat_block(raw, "chess_blitz")
        bu_last, bu_best, bu_w, bu_l, bu_d = _stat_block(raw, "chess_bullet")
        d_last, d_best, d_w, d_l, d_d = _stat_block(raw, "chess_daily")

        tactics_highest = None
        tactics_block = raw.get("tactics")
        if isinstance(tactics_block, dict) and isinstance(tactics_block.get("highest"), dict):
            val = tactics_block["highest"].get("rating")
            tactics_highest = int(val) if val is not None else None

        pr_best = None
        pr_block = raw.get("puzzle_rush")
        if isinstance(pr_block, dict) and isinstance(pr_block.get("best"), dict):
            val = pr_block["best"].get("score")
            pr_best = int(val) if val is not None else None

        now_ts = int(datetime.now(tz=timezone.utc).timestamp())
        return PlayerStats(
            username=uname,
            rapid_last=r_last,
            rapid_best=r_best,
            rapid_wins=r_w,
            rapid_losses=r_l,
            rapid_draws=r_d,
            blitz_last=b_last,
            blitz_best=b_best,
            blitz_wins=b_w,
            blitz_losses=b_l,
            blitz_draws=b_d,
            bullet_last=bu_last,
            bullet_best=bu_best,
            bullet_wins=bu_w,
            bullet_losses=bu_l,
            bullet_draws=bu_d,
            daily_last=d_last,
            daily_best=d_best,
            daily_wins=d_w,
            daily_losses=d_l,
            daily_draws=d_d,
            tactics_highest=tactics_highest,
            puzzle_rush_best=pr_best,
            raw_json=json.dumps(raw, ensure_ascii=False),
            fetched_at=now_ts,
        )

    def fetch_clubs(
        self,
        username: str,
        *,
        cancel_event: threading.Event | None = None,
    ) -> list[dict[str, Any]]:
        uname = username.strip().lower()
        data = self._get_json(
            f"{self.base_url}/player/{uname}/clubs",
            cancel_event=cancel_event,
            allow_404_empty=True,
        )
        clubs = data.get("clubs", [])
        return clubs if isinstance(clubs, list) else []

    def fetch_tournaments(
        self,
        username: str,
        *,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        uname = username.strip().lower()
        data = self._get_json(
            f"{self.base_url}/player/{uname}/tournaments",
            cancel_event=cancel_event,
            allow_404_empty=True,
        )
        return {
            "finished": data.get("finished", []) if isinstance(data.get("finished"), list) else [],
            "in_progress": (
                data.get("in_progress", []) if isinstance(data.get("in_progress"), list) else []
            ),
            "registered": (
                data.get("registered", []) if isinstance(data.get("registered"), list) else []
            ),
        }

    def fetch_archive_urls(
        self,
        username: str,
        *,
        cancel_event: threading.Event | None = None,
    ) -> list[str]:
        uname = username.strip().lower()
        data = self._get_json(
            f"{self.base_url}/player/{uname}/games/archives",
            cancel_event=cancel_event,
        )
        archives = data.get("archives", [])
        return [str(u) for u in archives] if isinstance(archives, list) else []

    def fetch_monthly_games(
        self,
        archive_url: str,
        *,
        cancel_event: threading.Event | None = None,
    ) -> list[dict[str, Any]]:
        data = self._get_json(archive_url, cancel_event=cancel_event)
        games = data.get("games", [])
        return games if isinstance(games, list) else []

    def parse_game_record(
        self,
        raw: dict[str, Any],
        username: str,
        archive_month: str,
    ) -> GameRecord | None:
        """Convert a raw Chess.com game JSON dictionary into an immutable GameRecord."""
        game_url = str(raw.get("url", "")).strip()
        if not game_url:
            return None

        white = raw.get("white") if isinstance(raw.get("white"), dict) else {}
        black = raw.get("black") if isinstance(raw.get("black"), dict) else {}
        white_user = str(white.get("username", ""))
        black_user = str(black.get("username", ""))
        uname_lower = username.strip().lower()

        if white_user.lower() == uname_lower:
            player_color = "white"
            player_rating = int(white.get("rating", 0) or 0)
            player_result = str(white.get("result", ""))
            opponent_username = black_user
            opponent_rating = int(black.get("rating", 0) or 0)
            opponent_result = str(black.get("result", ""))
        elif black_user.lower() == uname_lower:
            player_color = "black"
            player_rating = int(black.get("rating", 0) or 0)
            player_result = str(black.get("result", ""))
            opponent_username = white_user
            opponent_rating = int(white.get("rating", 0) or 0)
            opponent_result = str(white.get("result", ""))
        else:
            return None

        pgn_text = str(raw.get("pgn", ""))
        eco, opening_name, total_plies, castling_side, queen_trade_fullmove = (
            _extract_pgn_style_features(pgn_text, player_color)
        )
        if not eco and raw.get("eco"):
            eco = str(raw["eco"]).rstrip("/").split("/")[-1][:16]

        accuracies = raw.get("accuracies") if isinstance(raw.get("accuracies"), dict) else {}
        acc_w = accuracies.get("white")
        acc_b = accuracies.get("black")
        acc_player_raw = acc_w if player_color == "white" else acc_b
        acc_opp_raw = acc_b if player_color == "white" else acc_w

        tc = str(raw.get("time_control", ""))
        init_s, inc_s = _parse_time_control(tc)

        return GameRecord(
            game_url=game_url,
            uuid=str(raw.get("uuid", "")),
            username=uname_lower,
            pgn=pgn_text,
            time_class=str(raw.get("time_class", "rapid")),
            time_control=tc,
            initial_seconds=init_s,
            increment_seconds=inc_s,
            rated=bool(raw.get("rated", False)),
            rules=str(raw.get("rules", "chess")),
            end_time=int(raw.get("end_time", 0) or 0),
            archive_month=archive_month,
            player_color=player_color,
            player_rating=player_rating,
            opponent_username=opponent_username,
            opponent_rating=opponent_rating,
            player_result=player_result,
            opponent_result=opponent_result,
            score=_result_to_score(player_result),
            eco=eco,
            opening_name=opening_name,
            chesscom_accuracy_player=(
                float(acc_player_raw) if acc_player_raw is not None else None
            ),
            chesscom_accuracy_opponent=float(acc_opp_raw) if acc_opp_raw is not None else None,
            total_plies=total_plies,
            castling_side=castling_side,
            queen_trade_fullmove=queen_trade_fullmove,
            analyzed=False,
        )

    def sync_player_data(
        self,
        username: str,
        repo: Repository,
        *,
        cancel_event: threading.Event | None = None,
        progress_callback: Callable[[int, int, str], None] | None = None,
    ) -> int:
        """Incrementally sync profile, stats, clubs, tournaments, and all game archives."""
        check_disk_space(target_dir=repo.db_path.parent)
        uname = username.strip().lower()

        if progress_callback:
            progress_callback(0, 1, f"Scaricamento profilo, statistiche, club e tornei di {uname}...")

        clubs = self.fetch_clubs(uname, cancel_event=cancel_event)
        tournaments = self.fetch_tournaments(uname, cancel_event=cancel_event)
        profile = self.fetch_profile(
            uname,
            clubs=clubs,
            tournaments=tournaments,
            cancel_event=cancel_event,
        )
        repo.save_profile(profile)

        stats = self.fetch_stats(uname, cancel_event=cancel_event)
        repo.save_stats(stats)

        archive_urls = self.fetch_archive_urls(uname, cancel_event=cancel_event)
        closed_synced = repo.get_closed_synced_archives(uname)
        current_ym = datetime.now(tz=timezone.utc).strftime("%Y-%m")

        to_fetch = [url for url in archive_urls if url not in closed_synced]
        total_archives = len(to_fetch)
        new_games_total = 0

        if progress_callback:
            progress_callback(
                0,
                max(1, total_archives),
                f"Archivi da sincronizzare: {total_archives}/{len(archive_urls)} (mesi chiusi saltati).",
            )

        for idx, archive_url in enumerate(to_fetch, start=1):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("Sincronizzazione annullata dall'utente.")

            month = _extract_archive_month(archive_url)
            raw_games = self.fetch_monthly_games(archive_url, cancel_event=cancel_event)
            parsed_records: list[GameRecord] = []
            for raw_game in raw_games:
                if not isinstance(raw_game, dict):
                    continue
                rec = self.parse_game_record(raw_game, uname, month)
                if rec is not None:
                    parsed_records.append(rec)

            inserted = repo.upsert_games(parsed_records)
            new_games_total += inserted
            is_closed = month < current_ym
            repo.mark_archive_synced(
                username=uname,
                archive_url=archive_url,
                archive_month=month,
                is_closed=is_closed,
                games_count=len(parsed_records),
            )
            if progress_callback:
                progress_callback(
                    idx,
                    max(1, total_archives),
                    f"Mese {month}: {len(parsed_records)} partite lette (+{inserted} nuove).",
                )

        logger.info(
            "Sync completato per %s: %d archivi controllati, %d nuove partite.",
            uname,
            total_archives,
            new_games_total,
        )
        return new_games_total
