"""Environment verification utilities (Stockfish UCI handshake, disk space, safe export paths)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from chess_coach import config
from chess_coach.errors import (
    DiskSpaceError,
    StockfishNotFoundError,
    StockfishRuntimeError,
    ValidationError,
)

_FALLBACK_STOCKFISH_PATHS: tuple[str, ...] = (
    "/opt/homebrew/bin/stockfish",
    "/usr/local/bin/stockfish",
)


def find_stockfish_binary(custom_path: str | None = None) -> str:
    """Locate an executable Stockfish binary without invoking a shell."""
    candidates: list[str] = []
    if custom_path:
        candidates.append(custom_path)
    which_sf = shutil.which("stockfish")
    if which_sf:
        candidates.append(which_sf)
    candidates.extend(_FALLBACK_STOCKFISH_PATHS)

    for candidate in candidates:
        p = Path(candidate)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)

    raise StockfishNotFoundError(
        user_message=(
            "Binario Stockfish non trovato. Su macOS Apple Silicon installalo con "
            "'brew install stockfish' oppure verifica che sia presente nel PATH."
        )
    )


def verify_stockfish_uci(
    binary_path: str | None = None,
    timeout: float = config.STOCKFISH_UCI_TIMEOUT_SECONDS,
) -> tuple[str, str]:
    """Run a real uci/isready/quit handshake against Stockfish without shell=True."""
    resolved = find_stockfish_binary(binary_path)
    try:
        completed = subprocess.run(
            [resolved],
            input="uci\nisready\nquit\n",
            text=True,
            capture_output=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except FileNotFoundError as exc:
        raise StockfishNotFoundError(
            user_message=f"Binario Stockfish non eseguibile: {resolved}",
            cause=exc,
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise StockfishRuntimeError(
            user_message=f"Timeout durante l'handshake UCI con Stockfish ({timeout:.1f}s).",
            code="STOCKFISH_UCI_TIMEOUT",
            cause=exc,
        ) from exc
    except OSError as exc:
        raise StockfishRuntimeError(
            user_message=f"Impossibile avviare Stockfish ({resolved}): {exc}",
            cause=exc,
        ) from exc

    stdout = completed.stdout or ""
    if "uciok" not in stdout or "readyok" not in stdout:
        raise StockfishRuntimeError(
            user_message=(
                f"Handshake UCI non riuscito per {resolved} "
                f"(exit={completed.returncode}, manca 'uciok'/'readyok')."
            ),
            code="STOCKFISH_UCI_HANDSHAKE_FAILED",
        )

    engine_name = "Stockfish"
    for line in stdout.splitlines():
        if line.startswith("id name "):
            engine_name = line[len("id name ") :].strip()
            break

    return resolved, engine_name


def check_disk_space(
    target_dir: Path = config.DATA_DIR,
    min_free_mb: int = config.MIN_FREE_DISK_MB,
) -> int:
    """Verify at least min_free_mb of free disk space is available at target_dir."""
    probe_dir = target_dir if target_dir.exists() else target_dir.parent
    probe_dir.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(probe_dir)
    free_mb = int(usage.free // (1024 * 1024))
    if free_mb < min_free_mb:
        raise DiskSpaceError(
            user_message=(
                f"Spazio libero insufficiente ({free_mb} MB disponibili, "
                f"minimo richiesto {min_free_mb} MB)."
            )
        )
    return free_mb


def validate_export_path(
    target_path: Path,
    exports_dir: Path = config.EXPORTS_DIR,
) -> Path:
    """Ensure an export destination resolves strictly within exports_dir."""
    resolved_exports = exports_dir.resolve()
    resolved_exports.mkdir(parents=True, exist_ok=True)

    candidate = target_path if target_path.is_absolute() else (resolved_exports / target_path)
    resolved_target = candidate.resolve()

    if not resolved_target.is_relative_to(resolved_exports) or resolved_target == resolved_exports:
        raise ValidationError(
            user_message=f"Percorso di export non consentito fuori da {resolved_exports}: {target_path}",
            code="INVALID_EXPORT_PATH",
        )
    return resolved_target


def run_environment_checks(
    *,
    custom_stockfish_path: str | None = None,
    target_dir: Path = config.DATA_DIR,
    min_free_mb: int = config.MIN_FREE_DISK_MB,
    verify_uci: bool = True,
) -> dict[str, str | int | bool]:
    """Execute Stockfish and disk-space checks, returning a structured status summary."""
    result: dict[str, str | int | bool] = {
        "stockfish_ok": False,
        "stockfish_path": "",
        "stockfish_name": "",
        "stockfish_error": "",
        "disk_ok": False,
        "free_disk_mb": 0,
        "disk_error": "",
    }

    try:
        free_mb = check_disk_space(target_dir=target_dir, min_free_mb=min_free_mb)
        result["disk_ok"] = True
        result["free_disk_mb"] = free_mb
    except DiskSpaceError as exc:
        result["disk_error"] = exc.user_message

    try:
        if verify_uci:
            sf_path, sf_name = verify_stockfish_uci(binary_path=custom_stockfish_path)
        else:
            sf_path = find_stockfish_binary(custom_path=custom_stockfish_path)
            sf_name = Path(sf_path).name
        result["stockfish_ok"] = True
        result["stockfish_path"] = sf_path
        result["stockfish_name"] = sf_name
    except (StockfishNotFoundError, StockfishRuntimeError) as exc:
        result["stockfish_error"] = exc.user_message

    return result
