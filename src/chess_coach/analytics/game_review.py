"""Rich Chess.com-style move-by-move Game Review & Tactical/Positional Coach AI engine.

Analyzes real board geometry on every move (development, center control, king safety,
open files, forks, pins, hanging pieces with exact squares, passed pawns, endgame king
activity, and concrete reasons why Stockfish's alternative was stronger).
Optionally merges cached Gemini 3.8 Flash narrative comments when available.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

import chess

from chess_coach import config
from chess_coach.analytics.metrics import compute_win_probability
from chess_coach.models import GamePhase, GameRecord, MoveAnalysis, MoveQuality, TacticTag

_PIECE_IT_INDEF: dict[int, str] = {
    chess.PAWN: "un pedone",
    chess.KNIGHT: "un cavallo",
    chess.BISHOP: "un alfiere",
    chess.ROOK: "una torre",
    chess.QUEEN: "la donna",
    chess.KING: "il re",
}

_PIECE_IT_DEF: dict[int, str] = {
    chess.PAWN: "il pedone",
    chess.KNIGHT: "il cavallo",
    chess.BISHOP: "l'alfiere",
    chess.ROOK: "la torre",
    chess.QUEEN: "la donna",
    chess.KING: "il re",
}

_CENTER_SQUARES: frozenset[int] = frozenset({chess.D4, chess.E4, chess.D5, chess.E5})
_EXTENDED_CENTER: frozenset[int] = frozenset(
    {
        chess.C3, chess.D3, chess.E3, chess.F3,
        chess.C4, chess.D4, chess.E4, chess.F4,
        chess.C5, chess.D5, chess.E5, chess.F5,
        chess.C6, chess.D6, chess.E6, chess.F6,
    }
)


def short_fen(fen: str) -> str:
    """Keep first 4 FEN fields for compact client-side board rendering."""
    parts = fen.strip().split()
    return " ".join(parts[:4]) if len(parts) >= 4 else fen.strip()


def _eval_to_white_cp_and_mate(
    eval_after_cp: int,
    mate_after: int | None,
    mover_color: str,
    played_san: str = "",
) -> tuple[int, int | None]:
    sign = 1 if mover_color == "white" else -1
    if played_san.endswith("#"):
        return sign * config.MATE_SCORE_CP, 0
    w_cp = sign * int(eval_after_cp)
    w_mate = (sign * int(mate_after)) if mate_after is not None else None
    return w_cp, w_mate


def classify_chesscom_move(m: MoveAnalysis) -> tuple[str, str, str]:
    """Return (quality_key, symbol, italian_label) mimicking Chess.com Game Review."""
    if m.tactic_tag == TacticTag.SACRIFICE:
        return "brilliant", "!!", "Brillante"
    if m.tactic_tag in (TacticTag.ONLY_MOVE, TacticTag.FORCED_MATE, TacticTag.TACTICAL_SWING):
        return "great", "!", "Grande mossa"
    if m.move_quality == MoveQuality.BEST:
        return "best", "★", "Migliore"
    if m.move_quality == MoveQuality.EXCELLENT:
        return "excellent", "✓", "Eccellente"
    if m.move_quality == MoveQuality.GOOD:
        return "good", "✓", "Buona"
    if m.move_quality == MoveQuality.INACCURACY:
        return "inaccuracy", "?!", "Imprecisione"
    if m.move_quality == MoveQuality.MISTAKE:
        return "mistake", "?", "Errore"
    return "blunder", "??", "Errore grave"


def _is_passed_pawn(board: chess.Board, sq: int, color: chess.Color) -> bool:
    file_idx = chess.square_file(sq)
    rank_idx = chess.square_rank(sq)
    opp = not color
    for opp_sq in board.pieces(chess.PAWN, opp):
        of = chess.square_file(opp_sq)
        orank = chess.square_rank(opp_sq)
        if abs(of - file_idx) <= 1:
            if (color == chess.WHITE and orank > rank_idx) or (
                color == chess.BLACK and orank < rank_idx
            ):
                return False
    return True


def _find_fork_targets(board_after: chess.Board, to_sq: int, mover: chess.Color) -> list[str]:
    """Return Italian descriptions of high-value opponent pieces simultaneously attacked from to_sq."""
    opp = not mover
    targets: list[str] = []
    for sq in board_after.attacks(to_sq):
        p = board_after.piece_at(sq)
        if p is None or p.color != opp:
            continue
        val = config.PIECE_MATERIAL_VALUES.get(p.piece_type, 0)
        if p.piece_type == chess.KING or val >= 3:
            targets.append(f"{_PIECE_IT_DEF[p.piece_type]} in {chess.square_name(sq)}")
    return targets


def _find_new_pin(board_before: chess.Board, board_after: chess.Board, mover: chess.Color) -> str:
    opp = not mover
    for sq in chess.SQUARES:
        p = board_after.piece_at(sq)
        if p is None or p.color != opp or p.piece_type in (chess.KING, chess.PAWN):
            continue
        if board_after.is_pinned(opp, sq) and not board_before.is_pinned(opp, sq):
            return f"{_PIECE_IT_DEF[p.piece_type]} in {chess.square_name(sq)}"
    return ""


def _find_newly_hanging_own_piece(
    board_before: chess.Board,
    board_after: chess.Board,
    mover: chess.Color,
) -> str:
    """Identify the most valuable own piece left undefended and attacked after the move."""
    opp = not mover
    worst_val = 0
    worst_desc = ""
    for sq in chess.SQUARES:
        p = board_after.piece_at(sq)
        if p is None or p.color != mover or p.piece_type == chess.KING:
            continue
        val = config.PIECE_MATERIAL_VALUES.get(p.piece_type, 0)
        if val < 3:
            continue
        attacked = board_after.is_attacked_by(opp, sq)
        defended = board_after.is_attacked_by(mover, sq)
        if attacked and not defended:
            was_already_hanging = board_before.is_attacked_by(opp, sq) and not board_before.is_attacked_by(mover, sq)
            if not was_already_hanging or val > worst_val:
                if val > worst_val:
                    worst_val = val
                    worst_desc = f"{_PIECE_IT_DEF[p.piece_type]} in {chess.square_name(sq)}"
    return worst_desc


def _analyze_move_semantics(
    board_before: chess.Board,
    move: chess.Move,
    san: str,
    fullmove: int,
    phase: GamePhase,
) -> dict[str, Any]:
    """Extract rich concrete chess concepts for a given move on board_before."""
    mover = board_before.turn
    opp = not mover
    piece = board_before.piece_at(move.from_square)
    piece_type = piece.piece_type if piece else chess.PAWN
    to_name = chess.square_name(move.to_square)
    from_rank = chess.square_rank(move.from_square)
    back_rank = 0 if mover == chess.WHITE else 7

    captured = board_before.piece_at(move.to_square)
    is_ep = board_before.is_en_passant(move)
    is_capture = captured is not None or is_ep
    captured_name = (
        "un pedone (en passant)"
        if is_ep
        else (_PIECE_IT_INDEF.get(captured.piece_type, "un pezzo") if captured else "")
    )
    is_castle_k = board_before.is_kingside_castling(move)
    is_castle_q = board_before.is_queenside_castling(move)
    is_promo = move.promotion is not None

    # Check if this move rescues an own piece that was under attack on from_square
    rescued_piece = (
        piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        and board_before.is_attacked_by(opp, move.from_square)
    )

    board_after = board_before.copy(stack=False)
    board_after.push(move)

    is_check = board_after.is_check()
    is_mate = board_after.is_checkmate()
    fork_targets = _find_fork_targets(board_after, move.to_square, mover)
    new_pin = _find_new_pin(board_before, board_after, mover)
    hung_own = _find_newly_hanging_own_piece(board_before, board_after, mover)

    # Positional cues
    is_dev = (
        fullmove <= 12
        and piece_type in (chess.KNIGHT, chess.BISHOP)
        and from_rank == back_rank
        and not is_capture
    )
    is_center_pawn = piece_type == chess.PAWN and move.to_square in _CENTER_SQUARES
    is_rook_open_file = False
    if piece_type == chess.ROOK:
        f_idx = chess.square_file(move.to_square)
        own_pawns_on_file = any(
            chess.square_file(sq) == f_idx for sq in board_after.pieces(chess.PAWN, mover)
        )
        is_rook_open_file = not own_pawns_on_file

    is_passed_push = piece_type == chess.PAWN and _is_passed_pawn(board_after, move.to_square, mover)
    is_endgame_king_center = (
        phase == GamePhase.ENDGAME
        and piece_type == chess.KING
        and move.to_square in _EXTENDED_CENTER
    )
    is_queen_trade = captured is not None and captured.piece_type == chess.QUEEN and piece_type == chess.QUEEN

    return {
        "piece_type": piece_type,
        "piece_def": _PIECE_IT_DEF.get(piece_type, "il pezzo"),
        "to_name": to_name,
        "is_capture": is_capture,
        "captured_name": captured_name,
        "is_castle_k": is_castle_k,
        "is_castle_q": is_castle_q,
        "is_promo": is_promo,
        "is_check": is_check,
        "is_mate": is_mate,
        "rescued_piece": rescued_piece,
        "fork_targets": fork_targets,
        "new_pin": new_pin,
        "hung_own": hung_own,
        "is_dev": is_dev,
        "is_center_pawn": is_center_pawn,
        "is_rook_open_file": is_rook_open_file,
        "is_passed_push": is_passed_push,
        "is_endgame_king_center": is_endgame_king_center,
        "is_queen_trade": is_queen_trade,
        "board_after": board_after,
    }


def _describe_played_intent(sem: dict[str, Any], san: str) -> str:
    """Turn board semantics of the played move into natural Italian chess prose."""
    if sem["is_mate"]:
        return f"Scacco matto con {san}!"
    if sem["is_castle_k"]:
        return "Metti il re al sicuro con l'arrocco corto e attivi subito la torre."
    if sem["is_castle_q"]:
        return "Arrocco lungo: proteggi il re sul lato di donna e porti la torre al centro."
    if sem["is_promo"]:
        return f"Promuovi il pedone in {sem['to_name']} creando un vantaggio decisivo."
    if sem["is_queen_trade"]:
        return f"Cambi le donne in {sem['to_name']}, semplificando la posizione verso il finale."

    parts: list[str] = []
    if sem["is_capture"]:
        parts.append(f"Catturi {sem['captured_name']} in {sem['to_name']}")
    elif sem["rescued_piece"]:
        parts.append(f"Metti al sicuro {sem['piece_def']} spostandolo in {sem['to_name']}")
    elif sem["is_dev"]:
        parts.append(f"Sviluppi {sem['piece_def']} in {sem['to_name']} migliorando il coordinamento dei pezzi")
    elif sem["is_center_pawn"]:
        parts.append(f"Conquisti spazio al centro spingendo il pedone in {sem['to_name']}")
    elif sem["is_rook_open_file"]:
        parts.append(f"Porti la torre sulla colonna aperta/semi-aperta in {sem['to_name']}")
    elif sem["is_passed_push"]:
        parts.append(f"Avanzi un pedone passato in {sem['to_name']} verso la promozione")
    elif sem["is_endgame_king_center"]:
        parts.append(f"Attivi il re verso il centro ({sem['to_name']}), fondamentale nel finale")
    else:
        parts.append(f"Muovi {sem['piece_def']} in {sem['to_name']}")

    if len(sem["fork_targets"]) >= 2:
        parts.append(f"creando un doppio attacco su {sem['fork_targets'][0]} e {sem['fork_targets'][1]}")
    elif sem["new_pin"]:
        parts.append(f"inchiodando {sem['new_pin']}")
    elif sem["is_check"]:
        parts.append("dando scacco al re avversario")
    elif len(sem["fork_targets"]) == 1 and not sem["is_capture"]:
        parts.append(f"minacciando {sem['fork_targets'][0]}")

    sentence = ", ".join(parts) + "."
    return sentence[0].upper() + sentence[1:]


def _describe_why_best_move(board_before: chess.Board, best_uci: str, best_san: str, fullmove: int, phase: GamePhase) -> str:
    """Explain concretely WHY Stockfish preferred best_move over the played move."""
    if not best_uci or not best_san:
        return ""
    try:
        mv = chess.Move.from_uci(best_uci)
        if mv not in board_before.legal_moves:
            return f"Era preferibile {best_san}."
    except ValueError:
        return f"Era preferibile {best_san}."

    bsem = _analyze_move_semantics(board_before, mv, best_san, fullmove, phase)
    if bsem["is_mate"]:
        return f"Con {best_san} davi scacco matto immediato!"
    if bsem["is_castle_k"] or bsem["is_castle_q"]:
        return f"Era meglio {best_san} per mettere subito il re al sicuro prima di aprire il gioco."
    if len(bsem["fork_targets"]) >= 2:
        return (
            f"Con {best_san} avresti trovato un doppio attacco su "
            f"{bsem['fork_targets'][0]} e {bsem['fork_targets'][1]}."
        )
    if bsem["new_pin"]:
        return f"Con {best_san} avresti inchiodato {bsem['new_pin']} guadagnando forte iniziativa."
    if bsem["is_capture"]:
        extra = " con scacco" if bsem["is_check"] else ""
        return f"Era meglio {best_san}, catturando {bsem['captured_name']} in {bsem['to_name']}{extra}."
    if bsem["rescued_piece"]:
        return f"Conveniva {best_san} per salvare {bsem['piece_def']} minacciato."
    if bsem["is_dev"]:
        return f"Era più naturale {best_san} per completare lo sviluppo dei pezzi."
    if bsem["is_center_pawn"]:
        return f"Con {best_san} avresti lottato subito per il controllo del centro."
    if bsem["is_rook_open_file"]:
        return f"Con {best_san} avresti attivato la torre su una colonna aperta."
    if bsem["is_passed_push"]:
        return f"Con {best_san} avresti spinto il pedone passato mettendo pressione all'avversario."
    if bsem["is_check"]:
        return f"Con {best_san} avresti dato scacco prendendo l'iniziativa."
    if bsem["fork_targets"]:
        return f"Era più incisiva {best_san}, mettendo subito pressione su {bsem['fork_targets'][0]}."
    return f"La continuazione più precisa era {best_san}."


def build_rich_coach_comment(
    m: MoveAnalysis,
    q_key: str,
    board_before: chess.Board | None,
    sem: dict[str, Any] | None,
) -> str:
    """Build a detailed, natural Italian AI Coach explanation for any move."""
    zeitnot_note = (
        f" (giocata con soli {m.clock_remaining_s:.0f}s sull'orologio)"
        if m.is_zeitnot and m.clock_remaining_s is not None
        else ""
    )
    loss_pawns = m.cpl / 100.0
    intent = _describe_played_intent(sem, m.played_move_san) if sem else f"Giochi {m.played_move_san}."
    why_best = (
        _describe_why_best_move(board_before, m.best_move_uci, m.best_move_san, m.fullmove, m.game_phase)
        if board_before is not None and m.best_move_uci != m.played_move_uci
        else ""
    )
    pv_preview = " ".join(m.pv_san[:4]) if m.pv_san else m.best_move_san

    if sem and sem["is_mate"]:
        return f"Scacco matto con {m.played_move_san}! Chiudi la partita con precisione."

    if q_key == "brilliant":
        return (
            f"Colpo brillante! {intent} Sacrifichi materiale per un'iniziativa concreta "
            f"(valutazione {m.eval_after_cp / 100.0:+.2f}). Continuazione: {pv_preview}."
        )
    if q_key == "great":
        if m.tactic_tag == TacticTag.FORCED_MATE:
            return f"Grande mossa! {intent} Avvii una sequenza di scacco matto forzato ({pv_preview})!"
        if m.tactic_tag == TacticTag.TACTICAL_SWING:
            return (
                f"Grande ribaltamento! {intent} Eri in difficoltà ({m.eval_before_cp / 100.0:+.2f}) "
                f"e ribalti la partita a {m.eval_after_cp / 100.0:+.2f}."
            )
        alt = m.second_best_move_san or "le altre mosse"
        return (
            f"Unica mossa vincente! {intent} Qualsiasi alternativa come {alt} avrebbe "
            f"lasciato controgioco o perso vantaggio."
        )
    if q_key == "best":
        return f"{intent} È esattamente la scelta ideale in questa posizione.{zeitnot_note}"
    if q_key == "excellent":
        return f"{intent} Scelta molto precisa che mantiene solida la posizione.{zeitnot_note}"
    if q_key == "good":
        tip = f" {why_best}" if why_best else ""
        return f"{intent} Mossa giocabile.{tip}{zeitnot_note}"
    if q_key == "inaccuracy":
        hung = f" Attenzione: espone {sem['hung_own']}." if sem and sem["hung_own"] else ""
        return (
            f"{intent} Imprecisione (-{loss_pawns:.2f} pedoni){zeitnot_note}.{hung} "
            f"{why_best or f'Era più precisa {m.best_move_san}.'}"
        )
    if q_key == "mistake":
        hung = f" Lascia vulnerabile {sem['hung_own']}." if sem and sem["hung_own"] else ""
        if m.eval_before_cp >= config.WINNING_ADVANTAGE_CP and m.eval_after_cp < 150:
            return (
                f"{intent} Peccato: avevi partita vinta (+{m.eval_before_cp / 100.0:.1f}), "
                f"ma questa mossa (-{loss_pawns:.2f}) riapre il gioco{zeitnot_note}.{hung} {why_best}"
            )
        return (
            f"{intent} Errore (-{loss_pawns:.2f} pedoni){zeitnot_note}.{hung} "
            f"{why_best} (linea: {pv_preview})."
        )

    # Blunder
    if m.missed_mate:
        return (
            f"{intent} Matto mancato{zeitnot_note}! Avevi una combinazione vincente di scacco matto: "
            f"{why_best or f'dovevi giocare {m.best_move_san}'} (linea: {pv_preview})."
        )
    hung_txt = ""
    if sem and sem["hung_own"]:
        hung_txt = f" Così lasci indifeso {sem['hung_own']}, catturabile dall'avversario!"
    elif m.hanging_piece:
        hung_txt = " Così lasci un pezzo in presa!"

    if m.eval_before_cp >= config.WINNING_ADVANTAGE_CP and m.eval_after_cp < 100:
        return (
            f"{intent} Errore grave da posizione vinta (-{loss_pawns:.2f} pedoni){zeitnot_note}.{hung_txt} "
            f"{why_best} (linea: {pv_preview})."
        )
    return (
        f"{intent} Errore grave (-{loss_pawns:.2f} pedoni){zeitnot_note}.{hung_txt} "
        f"{why_best} (linea: {pv_preview})."
    )


def estimate_game_elo(accuracy: float, opp_rating: int) -> int:
    """Chess.com-style estimated single-game Elo from accuracy and opponent rating."""
    base = opp_rating if opp_rating > 0 else 1500
    offset = (accuracy - 78.0) * 26.0
    return int(round(max(400, min(3200, base + offset))))


def phase_grade(acpl: float | None) -> dict[str, Any]:
    if acpl is None:
        return {"label": "N/D", "cls": "b-gray", "acpl": None}
    if acpl <= 25:
        return {"label": "Eccellente", "cls": "b-green", "acpl": acpl}
    if acpl <= 45:
        return {"label": "Solido", "cls": "b-green", "acpl": acpl}
    if acpl <= 75:
        return {"label": "Discreto", "cls": "b-amber", "acpl": acpl}
    return {"label": "Da rivedere", "cls": "b-red", "acpl": acpl}


def _build_best_pv_steps(fen_before: str, pv_san: tuple[str, ...]) -> list[dict[str, str]]:
    if not pv_san:
        return []
    try:
        board = chess.Board(fen_before)
    except ValueError:
        return []
    steps: list[dict[str, str]] = []
    for san in pv_san[:5]:
        try:
            mv = board.parse_san(san)
        except ValueError:
            break
        num = board.fullmove_number
        prefix = f"{num}." if board.turn == chess.WHITE else f"{num}..."
        uci = mv.uci()
        board.push(mv)
        steps.append({"san": f"{prefix} {san}", "uci": uci, "fen": short_fen(board.fen())})
    return steps


def build_single_game_review(
    game: GameRecord,
    moves: Sequence[MoveAnalysis],
    *,
    ai_comments: dict[int, str] | None = None,
) -> dict[str, Any] | None:
    """Build a complete Chess.com-style review payload for one analyzed game."""
    if not moves:
        return None

    ai_map = ai_comments or {}

    def _empty_counts() -> dict[str, int]:
        return {
            "brilliant": 0,
            "great": 0,
            "best": 0,
            "excellent": 0,
            "good": 0,
            "inaccuracy": 0,
            "mistake": 0,
            "blunder": 0,
        }

    white_counts = _empty_counts()
    black_counts = _empty_counts()
    white_accs: list[float] = []
    black_accs: list[float] = []
    white_phase_cpl: dict[str, list[int]] = {"OPENING": [], "MIDDLEGAME": [], "ENDGAME": []}
    black_phase_cpl: dict[str, list[int]] = {"OPENING": [], "MIDDLEGAME": [], "ENDGAME": []}

    compact_moves: list[dict[str, Any]] = []
    best_tactic_idx: int | None = None
    biggest_blunder_idx: int | None = None
    biggest_blunder_cpl = -1
    missed_mate_idx: int | None = None

    for idx, m in enumerate(moves, start=1):
        q_key, symbol, label_it = classify_chesscom_move(m)
        if m.mover_color == "white":
            white_counts[q_key] += 1
            white_accs.append(m.move_accuracy)
            white_phase_cpl[m.game_phase.value].append(m.cpl)
        else:
            black_counts[q_key] += 1
            black_accs.append(m.move_accuracy)
            black_phase_cpl[m.game_phase.value].append(m.cpl)

        if m.is_player_move:
            if q_key in ("brilliant", "great") and best_tactic_idx is None:
                best_tactic_idx = idx
            if m.missed_mate and missed_mate_idx is None:
                missed_mate_idx = idx
            if m.move_quality == MoveQuality.BLUNDER and m.cpl > biggest_blunder_cpl:
                biggest_blunder_cpl = m.cpl
                biggest_blunder_idx = idx

        w_cp, w_mate = _eval_to_white_cp_and_mate(
            m.eval_after_cp, m.mate_after, m.mover_color, m.played_move_san
        )
        wp_white = compute_win_probability(w_cp)

        board_b: chess.Board | None = None
        sem: dict[str, Any] | None = None
        try:
            board_b = chess.Board(m.fen_before)
            mv_obj = chess.Move.from_uci(m.played_move_uci)
            if mv_obj in board_b.legal_moves:
                sem = _analyze_move_semantics(board_b, mv_obj, m.played_move_san, m.fullmove, m.game_phase)
        except Exception:
            board_b = None
            sem = None

        is_check = sem["is_check"] if sem else ("+" in m.played_move_san or "#" in m.played_move_san)
        is_capture = sem["is_capture"] if sem else ("x" in m.played_move_san)

        ai_override = ai_map.get(m.ply)
        if ai_override:
            comment = ai_override
            cmt_src = "gemini"
        else:
            comment = build_rich_coach_comment(m, q_key, board_b, sem)
            cmt_src = "coach"

        best_pv_steps: list[dict[str, str]] = []
        if q_key in ("inaccuracy", "mistake", "blunder", "brilliant", "great") and m.pv_san:
            best_pv_steps = _build_best_pv_steps(m.fen_before, m.pv_san)

        compact_moves.append(
            {
                "ply": m.ply,
                "fm": m.fullmove,
                "c": "w" if m.mover_color == "white" else "b",
                "san": m.played_move_san,
                "uci": m.played_move_uci,
                "bsan": m.best_move_san,
                "buci": m.best_move_uci,
                "fen": short_fen(m.fen_after),
                "fen_b": short_fen(m.fen_before),
                "wcp": w_cp,
                "wm": w_mate,
                "wpw": round(wp_white, 1),
                "cpl": m.cpl,
                "q": q_key,
                "sym": symbol,
                "ql": label_it,
                "chk": is_check,
                "cap": is_capture,
                "cmt": comment,
                "src": cmt_src,
                "bpv": best_pv_steps,
            }
        )

    w_acc = round(sum(white_accs) / len(white_accs), 1) if white_accs else 0.0
    b_acc = round(sum(black_accs) / len(black_accs), 1) if black_accs else 0.0

    def _avg_or_none(vals: list[int]) -> float | None:
        return round(sum(vals) / len(vals), 1) if vals else None

    player_phase_cpl = white_phase_cpl if game.player_color == "white" else black_phase_cpl
    w_rating = game.player_rating if game.player_color == "white" else game.opponent_rating
    b_rating = game.opponent_rating if game.player_color == "white" else game.player_rating
    w_name = game.username if game.player_color == "white" else game.opponent_username
    b_name = game.opponent_username if game.player_color == "white" else game.username

    dt_str = (
        datetime.fromtimestamp(game.end_time, tz=timezone.utc).strftime("%d/%m/%Y")
        if game.end_time > 0
        else "N/D"
    )
    res_it = "Vittoria" if game.score == 1.0 else ("Patta" if game.score == 0.5 else "Sconfitta")

    return {
        "id": game.uuid or game.game_url.split("/")[-1],
        "url": game.game_url,
        "month": game.archive_month,
        "date": dt_str,
        "end_time": game.end_time,
        "tc": game.time_control,
        "res": res_it,
        "score": game.score,
        "pcolor": "w" if game.player_color == "white" else "b",
        "wname": w_name,
        "bname": b_name,
        "wr": w_rating,
        "br": b_rating,
        "eco": game.eco or "N/D",
        "opening": game.opening_name or game.eco or "Apertura",
        "wacc": w_acc,
        "bacc": b_acc,
        "w_elo_est": estimate_game_elo(w_acc, b_rating),
        "b_elo_est": estimate_game_elo(b_acc, w_rating),
        "wcounts": white_counts,
        "bcounts": black_counts,
        "phases": {
            ph: phase_grade(_avg_or_none(player_phase_cpl[ph]))
            for ph in ("OPENING", "MIDDLEGAME", "ENDGAME")
        },
        "key_moments": {
            "tactic": best_tactic_idx,
            "blunder": biggest_blunder_idx,
            "missed_mate": missed_mate_idx,
        },
        "has_gemini": bool(ai_map),
        "start_fen": short_fen(chess.STARTING_FEN),
        "moves": compact_moves,
    }
