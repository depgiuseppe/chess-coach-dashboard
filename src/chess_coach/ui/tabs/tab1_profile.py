"""Tab 1 — Profilo & Panoramica Chess.com."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from chess_coach.models import GameRecord, PlayerProfile, PlayerStats


def render_tab_profile(
    profile: PlayerProfile | None,
    stats: PlayerStats | None,
    overview_kpis: dict[str, Any],
    games: list[GameRecord],
) -> None:
    st.subheader("Profilo & Panoramica Chess.com")

    if profile is not None:
        header_cols = st.columns([1, 4])
        with header_cols[0]:
            if profile.avatar:
                st.image(profile.avatar, width=96)
        with header_cols[1]:
            display_name = profile.name or profile.username
            title_badge = f"[{profile.title}] " if profile.title else ""
            st.markdown(f"### {title_badge}{display_name} (`{profile.username}`)")
            joined_str = (
                datetime.fromtimestamp(profile.joined, tz=timezone.utc).strftime("%d/%m/%Y")
                if profile.joined > 0
                else "N/D"
            )
            st.caption(
                f"Paese: {profile.country or 'N/D'} | Follower: {profile.followers} | "
                f"Iscritto dal: {joined_str} | [Profilo Chess.com]({profile.url})"
            )

    if stats is not None:
        st.markdown("#### Statistiche Ufficiali Chess.com")
        sc1, sc2, sc3, sc4, sc5 = st.columns(5)
        sc1.metric(
            "Rapid (Attuale / Picco)",
            f"{stats.rapid_last or 'N/D'}",
            f"Best: {stats.rapid_best or 'N/D'}",
        )
        sc2.metric(
            "Blitz (Attuale / Picco)",
            f"{stats.blitz_last or 'N/D'}",
            f"Best: {stats.blitz_best or 'N/D'}",
        )
        sc3.metric(
            "Bullet (Attuale / Picco)",
            f"{stats.bullet_last or 'N/D'}",
            f"Best: {stats.bullet_best or 'N/D'}",
        )
        sc4.metric("Daily", f"{stats.daily_last or 'N/D'}", f"Best: {stats.daily_best or 'N/D'}")
        sc5.metric(
            "Tactics / Puzzle Rush",
            f"{stats.tactics_highest or 'N/D'}",
            f"Rush: {stats.puzzle_rush_best or 'N/D'}",
        )

    if not games:
        st.info(
            "Nessuna partita trovata con i filtri selezionati. Usa la sidebar per eseguire la "
            "sincronizzazione incrementale da Chess.com."
        )
        return

    st.divider()
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Partite Filtrate", overview_kpis["total_games"])
    k2.metric(
        "Analizzate (Stockfish)",
        f"{overview_kpis['analyzed_games']}",
    )
    k3.metric(
        "Vittorie / Patte / Sconfitte",
        f"{overview_kpis['wins']} / {overview_kpis['draws']} / {overview_kpis['losses']}",
        f"Winrate: {overview_kpis['win_pct']:.1f}%",
    )
    k4.metric(
        "Picco Elo (Filtri)",
        f"{overview_kpis['peak_rating'] or 'N/D'}",
        overview_kpis.get("peak_date") or None,
    )
    k5.metric(
        "Performance Rating",
        f"{overview_kpis['performance_rating'] or 'N/D'}",
        (
            f"Acc: {overview_kpis['avg_accuracy']:.1f}% | ACPL: {overview_kpis['avg_acpl']:.1f}"
            if overview_kpis.get("avg_accuracy") is not None
            else None
        ),
    )

    elo_series = overview_kpis.get("elo_series", [])
    if elo_series:
        st.markdown("#### Curva Elo Storica con Media Mobile (20 partite)")
        df_elo = pd.DataFrame(elo_series)
        df_elo["dt"] = pd.to_datetime(df_elo["end_time"], unit="s", utc=True)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=df_elo["dt"],
                y=df_elo["rating"],
                mode="lines",
                name="Elo",
                line={"color": "#2563eb", "width": 1.5},
            )
        )
        fig.add_trace(
            go.Scatter(
                x=df_elo["dt"],
                y=df_elo["ma_20"],
                mode="lines",
                name="Media mobile 20",
                line={"color": "#f97316", "width": 2.5},
            )
        )
        fig.update_layout(
            xaxis_title="Data",
            yaxis_title="Rating Elo",
            height=340,
            margin={"l": 10, "r": 10, "t": 20, "b": 10},
        )
        st.plotly_chart(fig, use_container_width=True)

    c_left, c_right = st.columns(2)
    with c_left:
        st.markdown("#### Distribuzione Risultati Dettagliati")
        res_map = overview_kpis.get("result_breakdown", {})
        if res_map:
            df_res = pd.DataFrame(
                [{"Esito": k, "Partite": v} for k, v in res_map.items()]
            )
            fig_res = px.pie(
                df_res,
                names="Esito",
                values="Partite",
                hole=0.4,
            )
            fig_res.update_layout(height=300, margin={"l": 10, "r": 10, "t": 10, "b": 10})
            st.plotly_chart(fig_res, use_container_width=True)

    with c_right:
        st.markdown("#### Bianco vs Nero")
        split = overview_kpis.get("color_split", {})
        rows = []
        for label, key in (("⚪ Bianco", "white"), ("⚫ Nero", "black")):
            s = split.get(key, {})
            rows.append(
                {
                    "Colore": label,
                    "Partite": s.get("games", 0),
                    "Vittorie %": s.get("win_pct", 0.0),
                    "Patte %": s.get("draw_pct", 0.0),
                    "Sconfitte %": s.get("loss_pct", 0.0),
                    "Perf Elo": s.get("perf_rating") or "N/D",
                    "Acc %": s.get("avg_accuracy") if s.get("avg_accuracy") is not None else "N/D",
                    "ACPL": s.get("avg_acpl") if s.get("avg_acpl") is not None else "N/D",
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    if profile is not None:
        try:
            clubs = json.loads(profile.clubs_json) if profile.clubs_json else []
            tournaments = json.loads(profile.tournaments_json) if profile.tournaments_json else {}
        except json.JSONDecodeError:
            clubs, tournaments = [], {}

        if clubs or tournaments:
            with st.expander("Club & Tornei Chess.com"):
                t_finished = tournaments.get("finished", []) if isinstance(tournaments, dict) else []
                st.write(f"**Club iscritti:** {len(clubs)} | **Tornei conclusi:** {len(t_finished)}")
                if clubs:
                    club_names = [
                        c.get("name", c.get("@id", "")) for c in clubs[:15] if isinstance(c, dict)
                    ]
                    st.write("Club:", ", ".join(filter(None, club_names)))
