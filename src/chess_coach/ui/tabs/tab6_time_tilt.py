"""Tab 6 — Tempo & Psicologia (Tilt Detector)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

_DAY_NAMES = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]


def render_tab_time_tilt(tilt_analytics: dict[str, Any]) -> None:
    st.subheader("Tempo & Psicologia (Tilt Detector)")

    avg_time = tilt_analytics.get("avg_time_by_phase", {})
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Tempo Medio Impiegato per Mossa (s)")
        df_t = pd.DataFrame(
            [
                {"Fase": "Apertura", "Secondi": avg_time.get("OPENING", 0.0)},
                {"Fase": "Mediogioco", "Secondi": avg_time.get("MIDDLEGAME", 0.0)},
                {"Fase": "Finale", "Secondi": avg_time.get("ENDGAME", 0.0)},
            ]
        )
        fig_t = px.bar(df_t, x="Fase", y="Secondi", color="Fase")
        fig_t.update_layout(height=280, margin={"l": 10, "r": 10, "t": 15, "b": 10}, showlegend=False)
        st.plotly_chart(fig_t, use_container_width=True)

    with c2:
        st.markdown("#### Correlazione Zeitnot vs Blunder")
        z_rate = float(tilt_analytics.get("zeitnot_blunder_rate_pct", 0.0))
        n_rate = float(tilt_analytics.get("normal_blunder_rate_pct", 0.0))
        df_z = pd.DataFrame(
            [
                {
                    "Condizione": "Tempo normale",
                    "Tasso Blunder %": n_rate,
                    "Mosse": tilt_analytics.get("normal_moves", 0),
                },
                {
                    "Condizione": "Zeitnot (<30s o <10%)",
                    "Tasso Blunder %": z_rate,
                    "Mosse": tilt_analytics.get("zeitnot_moves", 0),
                },
            ]
        )
        fig_z = px.bar(df_z, x="Condizione", y="Tasso Blunder %", text="Tasso Blunder %", color="Condizione")
        fig_z.update_layout(height=280, margin={"l": 10, "r": 10, "t": 15, "b": 10}, showlegend=False)
        st.plotly_chart(fig_z, use_container_width=True)

    st.divider()
    st.markdown("#### Tilt Detector (Mente fresca vs ≥2 Sconfitte Consecutive in ≤30 min)")
    st.caption(
        "💡 Confronta il tuo rendimento a mente fresca con quello dopo 2 o più sconfitte consecutive "
        "entro 30 minuti. Se il winrate cala o i blunder aumentano, fai una pausa di 30 minuti dopo 2 sconfitte!"
    )
    fresh = tilt_analytics.get("fresh_stats", {})
    tilted = tilt_analytics.get("tilted_stats", {})

    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Partite a Mente Fresca", fresh.get("games", 0), f"Win: {fresh.get('win_pct', 0.0):.1f}%")
    t2.metric(
        "Partite in Tilt",
        tilted.get("games", 0),
        f"Win: {tilted.get('win_pct', 0.0):.1f}%",
    )
    t3.metric(
        "ACPL Fresco vs Tilt",
        f"{fresh.get('avg_acpl') if fresh.get('avg_acpl') is not None else 'N/D'}",
        f"Tilt: {tilted.get('avg_acpl') if tilted.get('avg_acpl') is not None else 'N/D'}",
    )
    t4.metric(
        "Blunder/Partita Fresco vs Tilt",
        f"{fresh.get('blunders_per_game') if fresh.get('blunders_per_game') is not None else 'N/D'}",
        f"Tilt: {tilted.get('blunders_per_game') if tilted.get('blunders_per_game') is not None else 'N/D'}",
    )

    st.divider()
    st.markdown("#### Heatmap Giorno / Ora UTC — Score Medio (%)")
    st.caption(
        "💡 Ogni cella è un'ora della settimana (UTC, +1h/+2h per l'Italia): verde = vinci spesso, rosso = stanchezza."
    )
    winrate_matrix = tilt_analytics.get("heatmap_winrate", [])
    if winrate_matrix:
        z_vals = [[cell if cell is not None else float("nan") for cell in row] for row in winrate_matrix]
        fig_hm = go.Figure(
            data=go.Heatmap(
                z=z_vals,
                x=[f"{h:02d}" for h in range(24)],
                y=_DAY_NAMES,
                colorscale="RdYlGn",
                zmin=0,
                zmax=100,
                colorbar={"title": "Winrate %"},
            )
        )
        fig_hm.update_layout(
            xaxis_title="Ora (UTC)",
            yaxis_title="Giorno",
            height=300,
            margin={"l": 10, "r": 10, "t": 15, "b": 10},
        )
        st.plotly_chart(fig_hm, use_container_width=True)
