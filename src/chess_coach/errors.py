"""Frozen exception hierarchy for Chess Coach.

This module intentionally does NOT import from models.py.
Every third-party exception from httpx, chess.engine, and sqlite3 is mapped
explicitly into an AppError subclass.
"""

from __future__ import annotations

import sqlite3

import chess.engine
import httpx


class AppError(Exception):
    """Base application error carrying a stable code and user-friendly message."""

    def __init__(
        self,
        code: str,
        user_message: str,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message
        self.cause = cause


class ChessComApiError(AppError):
    """Error raised when communicating with the Chess.com public API."""

    def __init__(
        self,
        user_message: str,
        *,
        code: str = "CHESSCOM_API_ERROR",
        status_code: int | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code=code, user_message=user_message, cause=cause)
        self.status_code = status_code


class RateLimitError(ChessComApiError):
    """Error raised when Chess.com API rate limits persist after retries."""

    def __init__(
        self,
        user_message: str = "Limite richieste Chess.com superato (HTTP 429). Riprova tra qualche minuto.",
        *,
        retry_after: float | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(
            user_message=user_message,
            code="CHESSCOM_RATE_LIMIT",
            status_code=429,
            cause=cause,
        )
        self.retry_after = retry_after


class StockfishNotFoundError(AppError):
    """Error raised when no executable Stockfish binary can be located."""

    def __init__(
        self,
        user_message: str = "Binario Stockfish non trovato nel sistema.",
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code="STOCKFISH_NOT_FOUND", user_message=user_message, cause=cause)


class StockfishRuntimeError(AppError):
    """Error raised when Stockfish crashes, times out, or fails UCI handshake."""

    def __init__(
        self,
        user_message: str = "Errore di esecuzione del motore Stockfish.",
        *,
        code: str = "STOCKFISH_RUNTIME_ERROR",
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code=code, user_message=user_message, cause=cause)


class DatabaseError(AppError):
    """Error raised on SQLite persistence or query failure."""

    def __init__(
        self,
        user_message: str = "Errore del database SQLite locale.",
        *,
        code: str = "DATABASE_ERROR",
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code=code, user_message=user_message, cause=cause)


class DiskSpaceError(AppError):
    """Error raised when free disk space falls below MIN_FREE_DISK_MB."""

    def __init__(
        self,
        user_message: str = "Spazio libero su disco insufficiente per completare l'operazione.",
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code="DISK_SPACE_LOW", user_message=user_message, cause=cause)


class ValidationError(AppError):
    """Error raised on invalid input, path traversal attempt, or malformed data."""

    def __init__(
        self,
        user_message: str = "Dati o percorso di input non validi.",
        *,
        code: str = "VALIDATION_ERROR",
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code=code, user_message=user_message, cause=cause)


class JobCancelledError(AppError):
    """Error raised internally to signal clean cooperative job cancellation."""

    def __init__(
        self,
        user_message: str = "Operazione annullata dall'utente.",
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(code="JOB_CANCELLED", user_message=user_message, cause=cause)


def map_httpx_error(exc: BaseException, url: str = "") -> ChessComApiError:
    """Map an httpx exception into a ChessComApiError or RateLimitError."""
    suffix = f" ({url})" if url else ""
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status == 429:
            retry_header = exc.response.headers.get("Retry-After")
            retry_after: float | None = None
            if retry_header:
                try:
                    retry_after = float(retry_header)
                except ValueError:
                    retry_after = None
            return RateLimitError(
                user_message=f"Limite richieste Chess.com raggiunto (429){suffix}.",
                retry_after=retry_after,
                cause=exc,
            )
        if status == 404:
            return ChessComApiError(
                user_message=f"Risorsa Chess.com non trovata (404){suffix}.",
                code="CHESSCOM_NOT_FOUND",
                status_code=404,
                cause=exc,
            )
        return ChessComApiError(
            user_message=f"Errore HTTP {status} da Chess.com{suffix}.",
            code="CHESSCOM_HTTP_ERROR",
            status_code=status,
            cause=exc,
        )
    if isinstance(exc, httpx.TimeoutException):
        return ChessComApiError(
            user_message=f"Timeout durante la connessione a Chess.com{suffix}.",
            code="CHESSCOM_TIMEOUT",
            cause=exc,
        )
    if isinstance(exc, httpx.RequestError):
        return ChessComApiError(
            user_message=f"Errore di rete verso Chess.com{suffix}: {exc}",
            code="CHESSCOM_NETWORK_ERROR",
            cause=exc,
        )
    return ChessComApiError(
        user_message=f"Errore API Chess.com imprevisto{suffix}: {exc}",
        cause=exc,
    )


def map_engine_error(exc: BaseException) -> AppError:
    """Map a python-chess engine exception into StockfishNotFoundError or StockfishRuntimeError."""
    if isinstance(exc, FileNotFoundError):
        return StockfishNotFoundError(
            user_message=f"Eseguibile Stockfish non trovato: {exc}",
            cause=exc,
        )
    if isinstance(exc, chess.engine.EngineTerminatedError):
        return StockfishRuntimeError(
            user_message="Il processo Stockfish è terminato in modo imprevisto.",
            code="STOCKFISH_TERMINATED",
            cause=exc,
        )
    if isinstance(exc, chess.engine.EngineError):
        return StockfishRuntimeError(
            user_message=f"Errore del protocollo UCI Stockfish: {exc}",
            code="STOCKFISH_UCI_ERROR",
            cause=exc,
        )
    if isinstance(exc, TimeoutError):
        return StockfishRuntimeError(
            user_message="Timeout nella risposta del motore Stockfish.",
            code="STOCKFISH_TIMEOUT",
            cause=exc,
        )
    return StockfishRuntimeError(
        user_message=f"Errore imprevisto del motore Stockfish: {exc}",
        cause=exc,
    )


def map_sqlite_error(exc: BaseException, context: str = "") -> DatabaseError:
    """Map a sqlite3 exception into a DatabaseError."""
    suffix = f" ({context})" if context else ""
    if isinstance(exc, sqlite3.IntegrityError):
        return DatabaseError(
            user_message=f"Violazione di integrità nel database SQLite{suffix}: {exc}",
            code="DATABASE_INTEGRITY_ERROR",
            cause=exc,
        )
    if isinstance(exc, sqlite3.OperationalError):
        return DatabaseError(
            user_message=f"Errore operativo SQLite{suffix}: {exc}",
            code="DATABASE_OPERATIONAL_ERROR",
            cause=exc,
        )
    return DatabaseError(
        user_message=f"Errore database SQLite{suffix}: {exc}",
        cause=exc,
    )
