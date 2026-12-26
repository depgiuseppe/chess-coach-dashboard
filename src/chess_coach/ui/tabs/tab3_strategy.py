"""Tab 3 — Nuove Strategie Adottate & Stile di Gioco."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from chess_coach.models import StrategyShiftItem


def render_tab_strategy(
    strategy_shifts: list[StrategyShiftItem],
    style_evolution: list[dict[str, Any]],
) -> None:
    st.subheader("Nuove Strategie Adottate & Evoluzione dello Stile")

    st.markdown("#### Timeline del Repertorio ECO")
    st.info(
        "**Come leggere le etichette (confronto tra periodo iniziale e ultime 200 partite):**\n"
        "- **🆕 Nuova Strategia**: aperture introdotte di recente (almeno 15 partite nel blocco recente).\n"
        "- **📚 Linea Storica**: aperture giocate con costanza dall'inizio fino a oggi.\n"
        "- **⏹️ Abbandonata**: aperture che giocavi molto all'inizio ma che oggi non giochi quasi più."
    )
    if not strategy_shifts:
        st.info(
            "Nessuna apertura raggiunge ancora la soglia minima di partite per rilevare "
            "cambi di strategia con i filtri attuali."
        )
    else:
        shift_badges = {
            "NEW_STRATEGY": "🆕 Nuova Strategia",
            "ABANDONED": "⏹️ Abbandonata",
            "HISTORICAL": "📚 Linea Storica",
        }
        rows = []
        for s in strategy_shifts:
            first_str = (
                datetime.fromtimestamp(s.first_seen_ts, tz=timezone.utc).strftime("%Y-%m")
                if s.first_seen_ts > 0
                else "N/D"
            )
            last_str = (
                datetime.fromtimestamp(s.last_seen_ts, tz=timezone.utc).strftime("%Y-%m")
                if s.last_seen_ts > 0
                else "N/D"
            )
            rows.append(
                {
                    "Tipo": shift_badges.get(s.shift_type, s.shift_type),
                    "ECO": s.eco,
                    "Apertura": s.opening_name,
                    "Colore": "Bianco" if s.player_color == "white" else "Nero",
                    "Iniziali": s.early_games,
                    "Recenti": s.recent_games,
                    "Score Iniz. %": f"{s.early_winrate:.1f}" if s.early_winrate is not None else "N/D",
                    "Score Rec. %": f"{s.recent_winrate:.1f}" if s.recent_winrate is not None else "N/D",
                    "Periodo": f"{first_str} → {last_str}",
                    "Nota": s.summary_note,
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("#### Evoluzione dello Stile (estratti dai PGN)")
    st.caption(
        "💡 Mostra come cambia il tuo stile: sicurezza del re (arrocco corto/lungo/centro), "
        "cambio donne precoce (gioco più posizionale), durata media delle partite e sacrifici positivi."
    )
    if not style_evolution:
        st.info("Nessun dato stilistico disponibile.")
        return

    df_style = pd.DataFrame(style_evolution)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("##### Arrocco Corto vs Lungo vs Re al Centro (%)")
        fig_cast = go.Figure()
        fig_cast.add_trace(
            go.Bar(x=df_style["period"], y=df_style["kingside_castle_pct"], name="Arrocco corto (O-O)")
        )
        fig_cast.add_trace(
            go.Bar(x=df_style["period"], y=df_style["queenside_castle_pct"], name="Arrocco lungo (O-O-O)")
        )
        fig_cast.add_trace(
            go.Bar(x=df_style["period"], y=df_style["center_king_pct"], name="Re al centro")
        )
        fig_cast.update_layout(
            barmode="stack",
            xaxis_title="Trimestre",
            yaxis_title="% Partite",
            height=300,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_cast, use_container_width=True)

    with c2:
        st.markdown("##### Cambio Donne Precoce (≤ mossa 15) & Fase Decisiva (%)")
        fig_dec = go.Figure()
        fig_dec.add_trace(
            go.Scatter(
                x=df_style["period"],
                y=df_style["early_queen_trade_pct"],
                mode="lines+markers",
                name="Cambio donne ≤ mossa 15",
            )
        )
        fig_dec.add_trace(
            go.Scatter(
                x=df_style["period"],
                y=df_style["decided_in_endgame_pct"],
                mode="lines+markers",
                name="Decise in finale",
            )
        )
        fig_dec.add_trace(
            go.Scatter(
                x=df_style["period"],
                y=df_style["decided_in_middlegame_pct"],
                mode="lines+markers",
                name="Decise in mediogioco",
            )
        )
        fig_dec.update_layout(
            xaxis_title="Trimestre",
            yaxis_title="%",
            height=300,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_dec, use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        st.markdown("##### Lunghezza Media Partite (mosse)")
        fig_len = go.Figure(
            go.Scatter(
                x=df_style["period"],
                y=df_style["avg_fullmoves"],
                mode="lines+markers",
                name="Mosse medie",
            )
        )
        fig_len.update_layout(height=260, margin={"l": 10, "r": 10, "t": 15, "b": 10})
        st.plotly_chart(fig_len, use_container_width=True)

    with c4:
        st.markdown("##### Frequenza Sacrifici Positivi (per partita analizzata)")
        fig_sac = go.Figure(
            go.Bar(
                x=df_style["period"],
                y=df_style["positive_sacrifices_per_game"],
                name="Sacrifici positivi",
            )
        )
        fig_sac.update_layout(height=260, margin={"l": 10, "r": 10, "t": 15, "b": 10})
        st.plotly_chart(fig_sac, use_container_width=True)
