"""Tab 7 — Coach, Piano di Miglioramento, Export & Allenatore Puzzle Personali."""

from __future__ import annotations

from typing import Any

import chess
import chess.svg
import streamlit as st

from chess_coach.analytics.coaching import export_longitudinal_report
from chess_coach.models import (
    CoachingRecommendation,
    ErrorEvolutionItem,
    OpeningRecurringMistakeItem,
    PersonalPuzzle,
)


def render_tab_coach(
    username: str,
    overview_kpis: dict[str, Any],
    error_evolution: list[ErrorEvolutionItem],
    recurring_openings: list[OpeningRecurringMistakeItem],
    recommendations: list[CoachingRecommendation],
    puzzles: list[PersonalPuzzle],
) -> None:
    st.subheader("Coach, Piano di Miglioramento & Puzzle Personali")

    st.markdown("#### Top 5 Priorità di Allenamento")
    if not recommendations:
        st.info(
            "Dati insufficienti per generare priorità personalizzate. Sincronizza e analizza "
            "più partite con Stockfish."
        )
    else:
        for rec in recommendations:
            with st.container(border=True):
                st.markdown(f"**#{rec.rank} — {rec.title}**  `{rec.area}` · Impatto stimato: `{rec.estimated_impact_score:.1f}`")
                st.write(f"**Evidenza:** {rec.evidence_summary}")
                st.write(f"**Piano d'azione:** {rec.action_plan}")
                st.caption(f"Esercizio consigliato: {rec.drill_description}")

    col_exp1, _ = st.columns([1.2, 2.8])
    with col_exp1:
        if st.button("Esporta Report Markdown & CSV", key="tab7_export_btn"):
            md_path, csv_path = export_longitudinal_report(
                username=username,
                overview_kpis=overview_kpis,
                error_evolution=error_evolution,
                recurring_openings=recurring_openings,
                recommendations=recommendations,
            )
            st.success(f"Report esportati in `data/exports/`: `{md_path.name}` e `{csv_path.name}`")

    st.divider()
    st.markdown("#### Allenatore Puzzle Personali")
    if not puzzles:
        st.info("Nessun puzzle personale disponibile. Analizza le partite con Stockfish per generarli.")
        return

    puzzle_labels = [
        f"{p.puzzle_id} · [{p.source_type}] mossa {p.fullmove} ({p.opening_name or p.eco or 'N/D'}) — evita {p.played_move_san}"
        for p in puzzles
    ]
    selected_idx = st.selectbox(
        "Seleziona un puzzle tratto dalle tue partite:",
        options=list(range(len(puzzles))),
        format_func=lambda i: puzzle_labels[i],
        key="tab7_puzzle_selector",
    )
    puzzle = puzzles[selected_idx]

    left, right = st.columns([1.05, 1.35])
    with left:
        board = chess.Board(puzzle.fen_before)
        reveal_key = f"reveal_puzzle_{puzzle.puzzle_id}"
        revealed = bool(st.session_state.get(reveal_key, False))
        arrows: list[chess.svg.Arrow] = []
        if revealed:
            try:
                sol_mv = chess.Move.from_uci(puzzle.solution_move_uci)
                if sol_mv in board.legal_moves:
                    arrows.append(chess.svg.Arrow(sol_mv.from_square, sol_mv.to_square, color="#16a34a"))
            except ValueError:
                pass
            try:
                err_mv = chess.Move.from_uci(puzzle.played_move_uci)
                if err_mv in board.legal_moves:
                    arrows.append(chess.svg.Arrow(err_mv.from_square, err_mv.to_square, color="#dc2626"))
            except ValueError:
                pass
        svg = chess.svg.board(
            board=board,
            arrows=arrows,
            orientation=chess.BLACK if puzzle.player_color == "black" else chess.WHITE,
            size=360,
        )
        st.markdown(svg, unsafe_allow_html=True)

    with right:
        st.markdown(
            f"**Tocca al:** `{'Bianco' if puzzle.player_color == 'white' else 'Nero'}` | "
            f"**Fonte:** `{puzzle.source_type}` | **vs** `{puzzle.opponent_username}`"
        )
        st.info(puzzle.hint_text)
        guess = st.text_input(
            "Inserisci la mossa migliore (SAN es. Nf3 o UCI es. g1f3):",
            key=f"guess_{puzzle.puzzle_id}",
        ).strip()
        btn_c1, btn_c2 = st.columns(2)
        with btn_c1:
            if st.button("Verifica mossa", key=f"check_{puzzle.puzzle_id}"):
                if not guess:
                    st.warning("Inserisci una mossa da verificare.")
                elif guess.lower() in (
                    puzzle.solution_move_san.lower(),
                    puzzle.solution_move_uci.lower(),
                ):
                    st.success(f"Esatto! {puzzle.solution_move_san} è la mossa migliore!")
                    st.session_state[reveal_key] = True
                else:
                    st.error(f"Non è {guess}. Riprova oppure mostra la soluzione.")
        with btn_c2:
            if st.button("Mostra soluzione", key=f"show_{puzzle.puzzle_id}"):
                st.session_state[reveal_key] = True
                st.rerun()

        if st.session_state.get(reveal_key, False):
            st.success(f"**Soluzione Stockfish:** `{puzzle.solution_move_san}`")
            if puzzle.solution_pv_san:
                st.markdown(f"**Continuazione:** `{' '.join(puzzle.solution_pv_san)}`")
            st.write(puzzle.explanation)
            if puzzle.game_url:
                st.markdown(f"[Apri partita originale su Chess.com]({puzzle.game_url})")
