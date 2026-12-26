"""Parallel Stockfish analysis engine with atomic batch commits and clean cancellation.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

import io
import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime, timezone
from typing import Any

import chess
import chess.engine
import chess.pgn

from chess_coach import config
from chess_coach.analytics.metrics import (
    classify_move_quality,
    compute_move_accuracy,
    compute_win_probability,
)
from chess_coach.env_check import find_stockfish_binary
from chess_coach.errors import JobCancelledError, map_engine_error
from chess_coach.models import (
    GameAnalysisSummary,
    GamePhase,
    GameRecord,
    MoveAnalysis,
    MoveQuality,
    TacticTag,
)
from chess_coach.storage.repository import Repository

logger = logging.getLogger("chess_coach.engine.stockfish")

_CLK_RE = re.compile(r"\[%clk\s+(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\]")

_WORKER_CHUNK_SIZE: int = 5


def _close_engine_safely(engine: Any) -> None:
    if engine is None:
        return
    try:
        engine.quit()
    except Exception:
        try:
            engine.close()
        except Exception:
            pass


def _open_worker_engine(binary_path: str) -> chess.engine.SimpleEngine:
    engine = chess.engine.SimpleEngine.popen_uci(binary_path)
    engine.configure(
        {
            "Threads": config.STOCKFISH_THREADS_PER_WORKER,
            "Hash": config.STOCKFISH_HASH_MB_PER_WORKER,
        }
    )
    return engine


def _extract_clock_seconds(node: chess.pgn.GameNode) -> float | None:
    """Extract [%clk] remaining seconds using python-chess clock() with regex fallback."""
    try:
        clk = node.clock()
        if clk is not None:
            return float(clk)
    except Exception:
        pass
    comment = node.comment or ""
    match = _CLK_RE.search(comment)
    if not match:
        return None
    hours = int(match.group(1)) if match.group(1) else 0
    minutes = int(match.group(2))
    seconds = float(match.group(3))
    return hours * 3600.0 + minutes * 60.0 + seconds


def _non_king_material(board: chess.Board, color: chess.Color) -> int:
    total = 0
    for piece_type, value in config.PIECE_MATERIAL_VALUES.items():
        if piece_type == chess.KING:
            continue
        total += len(board.pieces(piece_type, color)) * value
    return total


def _count_non_pawn_pieces(board: chess.Board) -> int:
    total = 0
    for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        total += len(board.pieces(pt, chess.WHITE)) + len(board.pieces(pt, chess.BLACK))
    return total


def _determine_phase(board: chess.Board, fullmove: int, was_endgame: bool) -> tuple[GamePhase, bool]:
    if was_endgame:
        return GamePhase.ENDGAME, True
    white_mat = _non_king_material(board, chess.WHITE)
    black_mat = _non_king_material(board, chess.BLACK)
    if (
        white_mat <= config.ENDGAME_MAX_NON_KING_MATERIAL_PER_SIDE
        and black_mat <= config.ENDGAME_MAX_NON_KING_MATERIAL_PER_SIDE
    ):
        return GamePhase.ENDGAME, True
    if fullmove <= config.OPENING_MAX_FULLMOVE:
        return GamePhase.OPENING, False
    return GamePhase.MIDDLEGAME, False


def _score_to_cp_and_mate(score: chess.engine.PovScore, pov_color: chess.Color) -> tuple[int, int | None]:
    pov = score.pov(pov_color)
    mate_in = pov.mate()
    if mate_in is not None:
        if mate_in > 0:
            cp = config.MATE_SCORE_CP - min(abs(mate_in), 500)
        elif mate_in < 0:
            cp = -config.MATE_SCORE_CP + min(abs(mate_in), 500)
        else:
            cp = -config.MATE_SCORE_CP
        return int(cp), int(mate_in)
    raw_cp = pov.score()
    return int(raw_cp) if raw_cp is not None else 0, None


def _pv_to_san(board: chess.Board, pv_moves: Sequence[chess.Move], max_plies: int) -> tuple[str, ...]:
    san_list: list[str] = []
    temp = board.copy(stack=False)
    for mv in pv_moves[:max_plies]:
        if mv not in temp.legal_moves:
            break
        san_list.append(temp.san(mv))
        temp.push(mv)
    return tuple(san_list)


def _eval_position_with_engine(
    engine: Any,
    board: chess.Board,
    *,
    depth: int,
    movetime_s: float | None,
    multipv: int = 1,
) -> list[dict[str, Any]]:
    """Run engine analysis safely, handling terminal board states immediately."""
    if board.is_checkmate():
        return [
            {
                "score": chess.engine.PovScore(chess.engine.Mate(-0), board.turn),
                "pv": [],
            }
        ]
    if board.is_stalemate() or board.is_insufficient_material():
        return [
            {
                "score": chess.engine.PovScore(chess.engine.Cp(0), board.turn),
                "pv": [],
            }
        ]

    limit = (
        chess.engine.Limit(depth=depth, time=movetime_s)
        if movetime_s is not None
        else chess.engine.Limit(depth=depth)
    )
    raw_info = engine.analyse(board, limit, multipv=multipv)
    if isinstance(raw_info, list):
        return raw_info
    return [raw_info]


def _detect_hanging_piece(
    board_before: chess.Board,
    board_after: chess.Board,
    move: chess.Move,
    mover: chess.Color,
    cpl: int,
) -> bool:
    """Detect whether the moved piece (or an undefended major/minor) was hung on a blunder."""
    if cpl <= config.CPL_MISTAKE_MAX:
        return False
    moved_piece = board_after.piece_at(move.to_square)
    if moved_piece is not None and moved_piece.color == mover:
        val = config.PIECE_MATERIAL_VALUES.get(moved_piece.piece_type, 0)
        if val >= 3:
            attackers = board_after.attackers(not mover, move.to_square)
            defenders = board_after.attackers(mover, move.to_square)
            if attackers and not defenders:
                return True
    # Any newly undefended piece worth >= 3 attacked by opponent
    for sq in chess.SQUARES:
        piece = board_after.piece_at(sq)
        if piece is None or piece.color != mover:
            continue
        val = config.PIECE_MATERIAL_VALUES.get(piece.piece_type, 0)
        if val < 3:
            continue
        if board_after.is_attacked_by(not mover, sq) and not board_after.is_attacked_by(mover, sq):
            if not board_before.is_attacked_by(not mover, sq) or board_before.is_attacked_by(mover, sq):
                return True
    return False


def _material_drop_after_move(
    board_before: chess.Board,
    board_after: chess.Board,
    move: chess.Move,
    mover: chess.Color,
    pv_after: Sequence[chess.Move],
) -> int:
    """Estimate material sacrificed (positive int = mover sacrificed material)."""
    opp = not mover
    bal_before = _non_king_material(board_before, mover) - _non_king_material(board_before, opp)
    bal_after_imm = _non_king_material(board_after, mover) - _non_king_material(board_after, opp)

    # Direct tactical offer: moved piece is now attacked by lower-value piece or undefended
    best_drop = max(0, bal_before - bal_after_imm)
    moved_piece = board_after.piece_at(move.to_square)
    if moved_piece is not None and moved_piece.color == mover:
        moved_val = config.PIECE_MATERIAL_VALUES.get(moved_piece.piece_type, 0)
        opp_attackers = board_after.attackers(opp, move.to_square)
        if opp_attackers:
            min_att_val = min(
                config.PIECE_MATERIAL_VALUES.get(board_after.piece_at(sq).piece_type, 99)
                for sq in opp_attackers
                if board_after.piece_at(sq) is not None
            )
            defenders = board_after.attackers(mover, move.to_square)
            if not defenders:
                best_drop = max(best_drop, moved_val)
            elif moved_val - min_att_val >= config.TACTIC_SACRIFICE_MIN_MATERIAL_DROP:
                best_drop = max(best_drop, moved_val - min_att_val)

    # Also check immediate opponent capture in PV
    if pv_after:
        first_reply = pv_after[0]
        if first_reply in board_after.legal_moves and board_after.is_capture(first_reply):
            sim = board_after.copy(stack=False)
            sim.push(first_reply)
            bal_after_reply = _non_king_material(sim, mover) - _non_king_material(sim, opp)
            best_drop = max(best_drop, bal_before - bal_after_reply)

    return max(0, int(best_drop))


def _evaluate_tactic(
    engine: Any,
    board_before: chess.Board,
    board_after: chess.Board,
    move: chess.Move,
    mover: chess.Color,
    eval_before_cp: int,
    eval_after_cp: int,
    mate_after: int | None,
    pv_after: Sequence[chess.Move],
    *,
    deep_movetime_s: float | None = None,
) -> tuple[TacticTag | None, float | None, int | None, str | None]:
    """Run MultiPV=2 deep check on BEST moves in non-trivial positions."""
    if _count_non_pawn_pieces(board_before) < config.TACTIC_MIN_NON_PAWN_PIECES:
        return None, None, None, None
    if board_before.legal_moves.count() < 2:
        return None, None, None, None

    try:
        lines = _eval_position_with_engine(
            engine,
            board_before,
            depth=config.STOCKFISH_DEEP_DEPTH,
            movetime_s=deep_movetime_s,
            multipv=2,
        )
    except Exception:
        return None, None, None, None

    if not lines:
        return None, None, None, None

    top_pv = lines[0].get("pv", [])
    top_cp, top_mate = _score_to_cp_and_mate(lines[0]["score"], mover)
    if not top_pv or top_pv[0] != move:
        return None, None, None, None

    second_cp: int | None = None
    second_san: str | None = None
    multipv_gap: int | None = None
    if len(lines) >= 2:
        second_cp, _ = _score_to_cp_and_mate(lines[1]["score"], mover)
        second_pv = lines[1].get("pv", [])
        if second_pv and second_pv[0] in board_before.legal_moves:
            second_san = board_before.san(second_pv[0])
        multipv_gap = max(0, top_cp - second_cp)

    material_drop = _material_drop_after_move(board_before, board_after, move, mover, pv_after)

    if (mate_after is not None and mate_after > 0) or (top_mate is not None and top_mate > 0):
        score = float(1000.0 + (multipv_gap or 0) * 0.5)
        return TacticTag.FORCED_MATE, round(score, 1), multipv_gap, second_san

    if (
        material_drop >= config.TACTIC_SACRIFICE_MIN_MATERIAL_DROP
        and eval_after_cp >= config.TACTIC_SACRIFICE_MIN_EVAL_AFTER_CP
    ):
        score = float(500.0 + material_drop * 120.0 + (multipv_gap or 0) * 0.6)
        return TacticTag.SACRIFICE, round(score, 1), multipv_gap, second_san

    if multipv_gap is not None and multipv_gap >= config.TACTIC_MIN_MULTIPV_GAP_CP:
        score = float(multipv_gap + max(0, eval_after_cp - eval_before_cp) * 0.3)
        return TacticTag.ONLY_MOVE, round(score, 1), multipv_gap, second_san

    if eval_before_cp <= -150 and eval_after_cp >= 150:
        score = float(eval_after_cp - eval_before_cp)
        return TacticTag.TACTICAL_SWING, round(score, 1), multipv_gap, second_san

    return None, None, multipv_gap, second_san


def _build_game_summary(
    game_record: GameRecord,
    moves: Sequence[MoveAnalysis],
) -> GameAnalysisSummary:
    player_moves = [m for m in moves if m.is_player_move]
    n = len(player_moves)
    now_ts = int(datetime.now(tz=timezone.utc).timestamp())

    if n == 0:
        return GameAnalysisSummary(
            game_url=game_record.game_url,
            username=game_record.username,
            end_time=game_record.end_time,
            player_moves_count=0,
            acpl_overall=0.0,
            acpl_opening=None,
            acpl_middlegame=None,
            acpl_endgame=None,
            accuracy_overall=100.0,
            best_count=0,
            excellent_count=0,
            good_count=0,
            inaccuracy_count=0,
            mistake_count=0,
            blunder_count=0,
            opening_blunders=0,
            middlegame_blunders=0,
            endgame_blunders=0,
            hanging_piece_blunders=0,
            missed_mates_count=0,
            zeitnot_moves_count=0,
            zeitnot_blunders_count=0,
            positive_sacrifices_count=0,
            reached_winning_advantage=False,
            converted_winning_advantage=False,
            reached_losing_disadvantage=False,
            saved_losing_disadvantage=False,
            decided_phase=GamePhase.OPENING,
            analyzed_at=now_ts,
        )

    def _avg_cpl(subset: Sequence[MoveAnalysis]) -> float | None:
        return round(sum(m.cpl for m in subset) / len(subset), 2) if subset else None

    opening_mv = [m for m in player_moves if m.game_phase == GamePhase.OPENING]
    middle_mv = [m for m in player_moves if m.game_phase == GamePhase.MIDDLEGAME]
    end_mv = [m for m in player_moves if m.game_phase == GamePhase.ENDGAME]

    reached_win = any(m.eval_before_cp >= config.WINNING_ADVANTAGE_CP for m in player_moves)
    reached_loss = any(m.eval_before_cp <= config.LOSING_DISADVANTAGE_CP for m in player_moves)

    return GameAnalysisSummary(
        game_url=game_record.game_url,
        username=game_record.username,
        end_time=game_record.end_time,
        player_moves_count=n,
        acpl_overall=round(sum(m.cpl for m in player_moves) / n, 2),
        acpl_opening=_avg_cpl(opening_mv),
        acpl_middlegame=_avg_cpl(middle_mv),
        acpl_endgame=_avg_cpl(end_mv),
        accuracy_overall=round(sum(m.move_accuracy for m in player_moves) / n, 2),
        best_count=sum(1 for m in player_moves if m.move_quality == MoveQuality.BEST),
        excellent_count=sum(1 for m in player_moves if m.move_quality == MoveQuality.EXCELLENT),
        good_count=sum(1 for m in player_moves if m.move_quality == MoveQuality.GOOD),
        inaccuracy_count=sum(1 for m in player_moves if m.move_quality == MoveQuality.INACCURACY),
        mistake_count=sum(1 for m in player_moves if m.move_quality == MoveQuality.MISTAKE),
        blunder_count=sum(1 for m in player_moves if m.move_quality == MoveQuality.BLUNDER),
        opening_blunders=sum(
            1
            for m in player_moves
            if m.game_phase == GamePhase.OPENING and m.move_quality == MoveQuality.BLUNDER
        ),
        middlegame_blunders=sum(
            1
            for m in player_moves
            if m.game_phase == GamePhase.MIDDLEGAME and m.move_quality == MoveQuality.BLUNDER
        ),
        endgame_blunders=sum(
            1
            for m in player_moves
            if m.game_phase == GamePhase.ENDGAME and m.move_quality == MoveQuality.BLUNDER
        ),
        hanging_piece_blunders=sum(
            1 for m in player_moves if m.hanging_piece and m.move_quality == MoveQuality.BLUNDER
        ),
        missed_mates_count=sum(1 for m in player_moves if m.missed_mate),
        zeitnot_moves_count=sum(1 for m in player_moves if m.is_zeitnot),
        zeitnot_blunders_count=sum(
            1 for m in player_moves if m.is_zeitnot and m.move_quality == MoveQuality.BLUNDER
        ),
        positive_sacrifices_count=sum(
            1 for m in player_moves if m.tactic_tag == TacticTag.SACRIFICE
        ),
        reached_winning_advantage=reached_win,
        converted_winning_advantage=reached_win and game_record.score == 1.0,
        reached_losing_disadvantage=reached_loss,
        saved_losing_disadvantage=reached_loss and game_record.score >= 0.5,
        decided_phase=moves[-1].game_phase,
        analyzed_at=now_ts,
    )


def analyze_single_game(
    game_record: GameRecord,
    engine: Any,
    *,
    fast_depth: int = config.STOCKFISH_FAST_DEPTH,
    fast_movetime_ms: int | None = config.STOCKFISH_FAST_MOVETIME_MS,
) -> tuple[str, list[MoveAnalysis], GameAnalysisSummary]:
    """Analyze a single game PGN using N+1 evaluations and MultiPV=2 tactical checks."""
    movetime_s = (fast_movetime_ms / 1000.0) if fast_movetime_ms is not None else None
    deep_movetime_s = (fast_movetime_ms * 2.5 / 1000.0) if fast_movetime_ms is not None else None
    parsed = chess.pgn.read_game(io.StringIO(game_record.pgn))
    if parsed is None:
        return game_record.game_url, [], _build_game_summary(game_record, [])

    board = parsed.board()
    nodes = list(parsed.mainline())
    if not nodes:
        return game_record.game_url, [], _build_game_summary(game_record, [])

    initial_s = float(game_record.initial_seconds) if game_record.initial_seconds > 0 else 0.0
    prev_clk_by_color: dict[str, float | None] = {
        "white": initial_s if initial_s > 0 else None,
        "black": initial_s if initial_s > 0 else None,
    }

    eval_before_info = _eval_position_with_engine(
        engine,
        board,
        depth=fast_depth,
        movetime_s=movetime_s,
        multipv=1,
    )

    move_results: list[MoveAnalysis] = []
    was_endgame = False

    for ply_idx, node in enumerate(nodes, start=1):
        move = node.move
        if move is None or move not in board.legal_moves:
            break

        mover = board.turn
        mover_color = "white" if mover == chess.WHITE else "black"
        is_player_move = mover_color == game_record.player_color
        fullmove = board.fullmove_number
        fen_before = board.fen()
        epd_before = board.epd()
        played_san = board.san(move)
        played_uci = move.uci()

        game_phase, was_endgame = _determine_phase(board, fullmove, was_endgame)
        pv_limit = (
            config.OPENING_PV_LENGTH_PLIES
            if fullmove <= config.OPENING_MAX_FULLMOVE
            else config.DEFAULT_PV_LENGTH_PLIES
        )

        top_before = eval_before_info[0]
        eval_before_cp, mate_before = _score_to_cp_and_mate(top_before["score"], mover)
        before_pv = top_before.get("pv", [])
        if before_pv and before_pv[0] in board.legal_moves:
            best_move = before_pv[0]
            best_uci = best_move.uci()
            best_san = board.san(best_move)
            pv_san = _pv_to_san(board, before_pv, pv_limit)
        else:
            best_uci = played_uci
            best_san = played_san
            pv_san = (played_san,)

        board_before = board.copy(stack=False)
        bal_before = _non_king_material(board_before, mover) - _non_king_material(
            board_before, not mover
        )

        board.push(move)
        fen_after = board.fen()
        bal_after = _non_king_material(board, mover) - _non_king_material(board, not mover)
        material_delta = bal_after - bal_before

        eval_after_info = _eval_position_with_engine(
            engine,
            board,
            depth=fast_depth,
            movetime_s=movetime_s,
            multipv=1,
        )
        top_after = eval_after_info[0]
        eval_after_cp, mate_after = _score_to_cp_and_mate(top_after["score"], mover)
        pv_after = top_after.get("pv", [])

        if played_uci == best_uci:
            cpl = 0
        else:
            raw_cpl = eval_before_cp - eval_after_cp
            cpl = max(0, min(config.CPL_CAP, raw_cpl))

        win_prob_before = compute_win_probability(eval_before_cp)
        win_prob_after = compute_win_probability(eval_after_cp)
        move_accuracy = compute_move_accuracy(win_prob_before, win_prob_after)
        move_quality = classify_move_quality(cpl)

        missed_mate = (mate_before is not None and mate_before > 0) and not (
            mate_after is not None and mate_after > 0
        )
        hanging_piece = _detect_hanging_piece(board_before, board, move, mover, cpl)

        clk_rem = _extract_clock_seconds(node)
        time_spent: float | None = None
        if clk_rem is not None:
            prev_clk = prev_clk_by_color.get(mover_color)
            if prev_clk is not None:
                raw_spent = prev_clk + float(game_record.increment_seconds) - clk_rem
                time_spent = round(max(0.0, raw_spent), 2)
            prev_clk_by_color[mover_color] = clk_rem

        is_zeitnot = False
        if clk_rem is not None:
            if clk_rem <= config.ZEITNOT_ABSOLUTE_SECONDS:
                is_zeitnot = True
            elif initial_s > 0 and (clk_rem / initial_s) <= config.ZEITNOT_RELATIVE_RATIO:
                is_zeitnot = True

        tactic_tag: TacticTag | None = None
        tactic_score: float | None = None
        multipv_gap_cp: int | None = None
        second_best_san: str | None = None

        if is_player_move and move_quality == MoveQuality.BEST and played_uci == best_uci:
            tactic_tag, tactic_score, multipv_gap_cp, second_best_san = _evaluate_tactic(
                engine=engine,
                board_before=board_before,
                board_after=board,
                move=move,
                mover=mover,
                eval_before_cp=eval_before_cp,
                eval_after_cp=eval_after_cp,
                mate_after=mate_after,
                pv_after=pv_after,
                deep_movetime_s=deep_movetime_s,
            )

        move_results.append(
            MoveAnalysis(
                game_url=game_record.game_url,
                ply=ply_idx,
                fullmove=fullmove,
                mover_color=mover_color,
                is_player_move=is_player_move,
                fen_before=fen_before,
                epd_before=epd_before,
                fen_after=fen_after,
                played_move_uci=played_uci,
                played_move_san=played_san,
                best_move_uci=best_uci,
                best_move_san=best_san,
                pv_san=pv_san,
                eval_before_cp=eval_before_cp,
                eval_after_cp=eval_after_cp,
                mate_before=mate_before,
                mate_after=mate_after,
                cpl=cpl,
                win_prob_before=win_prob_before,
                win_prob_after=win_prob_after,
                move_accuracy=move_accuracy,
                move_quality=move_quality,
                game_phase=game_phase,
                missed_mate=missed_mate,
                hanging_piece=hanging_piece,
                material_delta=material_delta,
                clock_remaining_s=round(clk_rem, 2) if clk_rem is not None else None,
                time_spent_s=time_spent,
                is_zeitnot=is_zeitnot,
                tactic_tag=tactic_tag,
                tactic_score=tactic_score,
                multipv_gap_cp=multipv_gap_cp,
                second_best_move_san=second_best_san,
            )
        )
        eval_before_info = eval_after_info

    summary = _build_game_summary(game_record, move_results)
    return game_record.game_url, move_results, summary


def _worker_analyze_chunk(
    binary_path: str,
    games_chunk: list[GameRecord],
    fast_depth: int,
    fast_movetime_ms: int | None,
) -> list[tuple[str, list[MoveAnalysis], GameAnalysisSummary]]:
    """Top-level picklable chunk task ensuring SimpleEngine.quit() finishes before exit."""
    engine: chess.engine.SimpleEngine | None = None
    results: list[tuple[str, list[MoveAnalysis], GameAnalysisSummary]] = []
    try:
        engine = _open_worker_engine(binary_path)
        for game_record in games_chunk:
            for attempt in range(2):
                try:
                    if engine is None:
                        engine = _open_worker_engine(binary_path)
                    results.append(
                        analyze_single_game(
                            game_record,
                            engine,
                            fast_depth=fast_depth,
                            fast_movetime_ms=fast_movetime_ms,
                        )
                    )
                    break
                except (chess.engine.EngineTerminatedError, chess.engine.EngineError) as exc:
                    _close_engine_safely(engine)
                    engine = None
                    if attempt == 0:
                        logger.warning("Worker Stockfish riavviato dopo errore UCI: %s", exc)
                        continue
                    raise map_engine_error(exc) from exc
        return results
    except Exception as exc:
        raise map_engine_error(exc) from exc
    finally:
        _close_engine_safely(engine)


def analyze_games_batch(
    games: Sequence[GameRecord],
    repo: Repository,
    *,
    binary_path: str | None = None,
    workers: int = config.STOCKFISH_WORKERS,
    fast_depth: int = config.STOCKFISH_FAST_DEPTH,
    fast_movetime_ms: int | None = config.STOCKFISH_FAST_MOVETIME_MS,
    batch_commit_size: int = config.ANALYSIS_BATCH_COMMIT_SIZE,
    cancel_event: threading.Event | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    engine_factory: Callable[[], Any] | None = None,
) -> int:
    """Analyze games in parallel (or via injected engine_factory) with atomic SQLite batches."""
    total = len(games)
    if total == 0:
        return 0

    buffer: list[tuple[str, list[MoveAnalysis], GameAnalysisSummary]] = []
    committed_total = 0
    completed_count = 0

    def _flush_buffer() -> None:
        nonlocal committed_total
        if buffer:
            committed_total += repo.save_analyzed_batch(buffer)
            buffer.clear()

    if engine_factory is not None or workers <= 1:
        own_engine = (
            engine_factory()
            if engine_factory is not None
            else _open_worker_engine(find_stockfish_binary(binary_path))
        )
        try:
            for g in games:
                if cancel_event is not None and cancel_event.is_set():
                    _flush_buffer()
                    raise JobCancelledError(
                        f"Analisi annullata dopo {committed_total} partite salvate."
                    )
                result = analyze_single_game(
                    g,
                    own_engine,
                    fast_depth=fast_depth,
                    fast_movetime_ms=fast_movetime_ms,
                )
                buffer.append(result)
                completed_count += 1
                if len(buffer) >= batch_commit_size:
                    _flush_buffer()
                if progress_callback:
                    progress_callback(
                        completed_count,
                        total,
                        f"Analizzate {completed_count}/{total} partite (salvate: {committed_total}).",
                    )
            _flush_buffer()
            return committed_total
        finally:
            _close_engine_safely(own_engine)

    resolved_binary = find_stockfish_binary(binary_path)
    chunks = [
        list(games[i : i + _WORKER_CHUNK_SIZE])
        for i in range(0, total, _WORKER_CHUNK_SIZE)
    ]
    executor = ProcessPoolExecutor(max_workers=workers)
    cancelled = False
    try:
        futures = {
            executor.submit(
                _worker_analyze_chunk,
                resolved_binary,
                chunk,
                fast_depth,
                fast_movetime_ms,
            ): chunk
            for chunk in chunks
        }
        pending = set(futures.keys())
        while pending:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                for fut in pending:
                    fut.cancel()
                break

            done, pending = wait(pending, timeout=0.25, return_when=FIRST_COMPLETED)
            for fut in done:
                chunk_games = futures[fut]
                try:
                    chunk_results = fut.result()
                except Exception as exc:
                    raise map_engine_error(exc) from exc
                for result, game_rec in zip(chunk_results, chunk_games):
                    buffer.append(result)
                    completed_count += 1
                    if len(buffer) >= batch_commit_size:
                        _flush_buffer()
                    if progress_callback:
                        progress_callback(
                            completed_count,
                            total,
                            f"Analizzate {completed_count}/{total} partite ({game_rec.eco or 'std'}).",
                        )
        _flush_buffer()
    finally:
        if cancelled:
            executor.shutdown(wait=False, cancel_futures=True)
            procs = getattr(executor, "_processes", None)
            if isinstance(procs, dict):
                for proc in list(procs.values()):
                    try:
                        proc.terminate()
                    except Exception:
                        pass
        else:
            executor.shutdown(wait=True)

    if cancelled:
        raise JobCancelledError(f"Analisi annullata dopo {committed_total} partite salvate.")
    return committed_total
