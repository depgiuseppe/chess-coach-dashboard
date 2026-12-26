"""Tab 4 — Hall of Fame: Migliori Tattiche (con spiegazione e navigazione mosse PV)."""

from __future__ import annotations

from datetime import datetime, timezone

import chess
import chess.svg
import streamlit as st

from chess_coach.analytics.longitudinal import (
    explain_tactic_italian,
    format_gap_italian,
)
from chess_coach.models import TacticTag, TopTacticItem


def _build_pv_boards(
    fen_before: str,
    played_move_uci: str,
    pv_san: tuple[str, ...],
    player_color: str,
) -> list[tuple[str, str]]:
    """Build list of (label, svg) frames along the PV line."""
    orientation = chess.BLACK if player_color == "black" else chess.WHITE
    board = chess.Board(fen_before)
    frames: list[tuple[str, str]] = []

    init_arrows = []
    if played_move_uci:
        try:
            mv = chess.Move.from_uci(played_move_uci)
            if mv in board.legal_moves:
                init_arrows.append(chess.svg.Arrow(mv.from_square, mv.to_square, color="#16a34a"))
        except ValueError:
            pass
    frames.append(
        (
            "Posizione iniziale (freccia verde = mossa giocata)",
            chess.svg.board(board=board, arrows=init_arrows, orientation=orientation, size=330),
        )
    )

    for idx, san in enumerate(pv_san, start=1):
        try:
            mv = board.parse_san(san)
        except ValueError:
            break
        move_num = board.fullmove_number
        prefix = f"{move_num}." if board.turn == chess.WHITE else f"{move_num}..."
        board.push(mv)
        frames.append(
            (
                f"Mossa {idx}/{len(pv_san)}: {prefix} {san}",
                chess.svg.board(board=board, lastmove=mv, orientation=orientation, size=330),
            )
        )
    return frames


def render_tab_tactics(tactics: list[TopTacticItem]) -> None:
    st.subheader("Hall of Fame: Migliori Tattiche")
    st.info(
        "**Legenda tag:** "
        "`SACRIFICE` = sacrificio di materiale con vantaggio mantenuto · "
        "`FORCED_MATE` = sequenza di matto forzato · "
        "`TACTICAL_SWING` = ribaltamento netto della partita · "
        "`ONLY_MOVE` = unica mossa forte rispetto alle alternative."
    )

    if not tactics:
        st.info(
            "Nessuna tattica evidenziata ancora. Esegui l'analisi Stockfish (con passaggio "
            "MultiPV=2) per popolare la Hall of Fame."
        )
        return

    years = sorted(
        {
            datetime.fromtimestamp(t.end_time, tz=timezone.utc).year
            for t in tactics
            if t.end_time > 0
        },
        reverse=True,
    )
    f1, f2 = st.columns(2)
    with f1:
        year_choice = st.selectbox(
            "Filtra per anno:",
            ["Tutti"] + [str(y) for y in years],
            key="tab4_year_filter",
        )
    with f2:
        tag_choice = st.selectbox(
            "Filtra per tag tattico:",
            ["Tutti"] + [tag.value for tag in TacticTag],
            key="tab4_tag_filter",
        )

    filtered = [
        t
        for t in tactics
        if (
            year_choice == "Tutti"
            or (
                t.end_time > 0
                and str(datetime.fromtimestamp(t.end_time, tz=timezone.utc).year) == year_choice
            )
        )
        and (tag_choice == "Tutti" or t.tactic_tag.value == tag_choice)
    ]

    if not filtered:
        st.info("Nessuna tattica corrisponde ai filtri selezionati.")
        return

    st.caption(f"Mostrate le migliori {min(len(filtered), 20)} tattiche su {len(filtered)} trovate.")

    for idx, item in enumerate(filtered[:20], start=1):
        dt_str = (
            datetime.fromtimestamp(item.end_time, tz=timezone.utc).strftime("%d/%m/%Y")
            if item.end_time > 0
            else "N/D"
        )
        title = (
            f"#{idx} [{item.tactic_tag.value}] {item.fullmove}. "
            f"{item.played_move_san} — vs {item.opponent_username} ({item.opponent_rating}) · {dt_str}"
        )
        with st.expander(title, expanded=(idx <= 3)):
            left, right = st.columns([1.15, 1.35])
            frames = _build_pv_boards(
                item.fen_before,
                item.played_move_uci,
                item.pv_san,
                item.player_color,
            )
            state_key = f"tac_step_{item.game_url}_{item.ply}"
            step = int(st.session_state.get(state_key, 0))
            step = max(0, min(step, len(frames) - 1))

            with left:
                label, svg = frames[step]
                st.markdown(svg, unsafe_allow_html=True)
                st.caption(label)
                b1, b2, b3, b4 = st.columns(4)
                if b1.button("⏮", key=f"{state_key}_first", help="Posizione iniziale"):
                    st.session_state[state_key] = 0
                    st.rerun()
                if b2.button("◀", key=f"{state_key}_prev", help="Mossa precedente"):
                    st.session_state[state_key] = max(0, step - 1)
                    st.rerun()
                if b3.button("▶", key=f"{state_key}_next", help="Mossa successiva"):
                    st.session_state[state_key] = min(len(frames) - 1, step + 1)
                    st.rerun()
                if b4.button("⏭", key=f"{state_key}_last", help="Ultima mossa della linea"):
                    st.session_state[state_key] = len(frames) - 1
                    st.rerun()
            with right:
                st.success(explain_tactic_italian(item))
                st.markdown(f"**Mossa giocata:** `{item.played_move_san}` ({item.player_color})")
                st.markdown(
                    f"**Valutazione prima → dopo:** `{item.eval_before_cp / 100:+.2f}` → "
                    f"`{item.eval_after_cp / 100:+.2f}`"
                )
                second_str = item.second_best_move_san or "N/D"
                st.markdown(
                    f"**Gap vs 2ª scelta (`{second_str}`):** `{format_gap_italian(item.multipv_gap_cp)}`"
                )
                if item.pv_san:
                    st.markdown(f"**Linea principale:** `{' '.join(item.pv_san)}`")
                st.markdown(f"**Apertura:** {item.opening_name or item.eco or 'N/D'}")
                st.markdown(f"[Apri partita su Chess.com]({item.game_url})")
