"""Tab 2 — Evoluzione nel Tempo & Errori Risolti vs Persistenti."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from chess_coach.models import ErrorEvolutionItem


def render_tab_evolution(
    timeseries: dict[str, list[dict[str, Any]]],
    error_evolution: list[ErrorEvolutionItem],
) -> None:
    st.subheader("Evoluzione nel Tempo & Errori Risolti")

    by_quarter = timeseries.get("by_quarter", [])
    by_block = timeseries.get("by_block", [])
    if not by_quarter and not by_block:
        st.info("Analizza le partite con Stockfish per sbloccare le serie longitudinali.")
        return

    mode = st.radio(
        "Aggregazione temporale:",
        ["Per Trimestre", "Per Blocchi da 200 Partite"],
        horizontal=True,
        key="tab2_agg_mode",
    )
    series = by_quarter if mode == "Per Trimestre" else by_block
    df = pd.DataFrame(series)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Accuratezza Media (%)")
        st.caption("💡 Più la linea sale, più giochi vicino alle scelte ottimali di Stockfish (0–100%).")
        fig_acc = px.line(df, x="period", y="accuracy", markers=True)
        fig_acc.update_layout(
            xaxis_title="Periodo",
            yaxis_title="Accuracy %",
            height=290,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_acc, use_container_width=True)

    with c2:
        st.markdown("#### ACPL per Fase (Apertura / Mediogioco / Finale)")
        st.caption("💡 Centesimi di pedone persi in media a mossa: più è basso, meglio giochi!")
        fig_acpl = go.Figure()
        for col, label, color in (
            ("acpl_opening", "Apertura", "#16a34a"),
            ("acpl_middlegame", "Mediogioco", "#2563eb"),
            ("acpl_endgame", "Finale", "#dc2626"),
        ):
            if col in df.columns:
                fig_acpl.add_trace(
                    go.Scatter(
                        x=df["period"],
                        y=df[col],
                        mode="lines+markers",
                        name=label,
                        line={"color": color},
                    )
                )
        fig_acpl.update_layout(
            xaxis_title="Periodo",
            yaxis_title="ACPL (più basso è meglio)",
            height=290,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_acpl, use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        st.markdown("#### Blunder per Partita & Zeitnot Blunder")
        fig_bl = go.Figure()
        fig_bl.add_trace(
            go.Bar(x=df["period"], y=df["blunders_per_game"], name="Blunder totali/partita")
        )
        fig_bl.add_trace(
            go.Scatter(
                x=df["period"],
                y=df["zeitnot_blunders_per_game"],
                mode="lines+markers",
                name="Blunder in Zeitnot/partita",
                line={"color": "#ea580c"},
            )
        )
        fig_bl.update_layout(
            xaxis_title="Periodo",
            yaxis_title="Media per partita",
            height=290,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_bl, use_container_width=True)

    with c4:
        st.markdown("#### Conversione da +3.0 & Salvataggio da -3.0 (%)")
        fig_cs = go.Figure()
        fig_cs.add_trace(
            go.Scatter(
                x=df["period"],
                y=df["conversion_rate_pct"],
                mode="lines+markers",
                name="Conversione da +3.0",
                line={"color": "#16a34a"},
            )
        )
        fig_cs.add_trace(
            go.Scatter(
                x=df["period"],
                y=df["save_rate_pct"],
                mode="lines+markers",
                name="Salvataggio da -3.0",
                line={"color": "#9333ea"},
            )
        )
        fig_cs.update_layout(
            xaxis_title="Periodo",
            yaxis_title="%",
            height=290,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_cs, use_container_width=True)

    st.divider()
    st.markdown("#### Tabella Errori Risolti vs Persistenti (8 Categorie)")
    st.caption(
        "💡 Confronta le prime 200 partite con le ultime 200: 🟢 RESOLVED (calo ≥35%), "
        "🟡 IMPROVING (calo 15–35%), ⚪ STABLE (invariato), 🔴 REGRESSING (in aumento)."
    )
    if not error_evolution:
        st.info("Servono almeno 2 partite analizzate per confrontare il periodo iniziale e quello recente.")
        return

    status_badge = {
        "RESOLVED": "🟢 RESOLVED",
        "IMPROVING": "🟡 IMPROVING",
        "STABLE": "⚪ STABLE",
        "REGRESSING": "🔴 REGRESSING",
    }
    rows = [
        {
            "Categoria": e.category_label,
            "Baseline": f"{e.baseline_rate:.2f} (N={e.baseline_games})",
            "Recente": f"{e.recent_rate:.2f} (N={e.recent_games})",
            "Variazione %": f"{e.delta_pct:+.1f}%",
            "Stato": status_badge.get(e.status.value, e.status.value),
            "Unità": e.unit_label,
            "Lettura": e.interpretation,
        }
        for e in error_evolution
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
