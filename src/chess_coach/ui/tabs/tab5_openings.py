"""Tab 5 — Repertorio Aperture (ECO) & Errori Ricorrenti per Posizione Esatta (prime 12 mosse)."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from chess_coach.analytics.opening_mistakes import render_opening_mistake_svg
from chess_coach.models import OpeningRecurringMistakeItem, OpeningStats


def render_tab_openings(
    eco_stats: list[OpeningStats],
    recurring_mistakes: list[OpeningRecurringMistakeItem],
) -> None:
    st.subheader("Repertorio Aperture (ECO) & Errori Ricorrenti in Apertura")

    st.markdown("#### Sezione 1 — Statistiche ECO (Bianco & Nero)")
    if not eco_stats:
        st.info("Nessuna partita disponibile per il calcolo del repertorio ECO.")
    else:
        badge_map = {
            "PUNTO_DI_FORZA": "🟢 Punto di Forza",
            "APERTURA_KILLER": "🔴 Apertura Killer",
            "CAMPIONE_RIDOTTO": "⚪ Campione ridotto",
            "NEUTRA": "🟡 Neutra",
        }
        color_filter = st.radio(
            "Filtra colore:",
            ["Tutti", "Bianco", "Nero"],
            horizontal=True,
            key="tab5_color_filter",
        )
        rows = []
        for s in eco_stats:
            if color_filter == "Bianco" and s.player_color != "white":
                continue
            if color_filter == "Nero" and s.player_color != "black":
                continue
            rows.append(
                {
                    "Stato": badge_map.get(s.classification_badge, s.classification_badge),
                    "ECO": s.eco,
                    "Apertura": s.opening_name,
                    "Colore": "Bianco" if s.player_color == "white" else "Nero",
                    "Partite": s.games_count,
                    "W %": s.win_pct,
                    "D %": s.draw_pct,
                    "L %": s.loss_pct,
                    "Score %": s.score_pct,
                    "ACPL": s.avg_acpl if s.avg_acpl is not None else "N/D",
                    "Acc %": s.avg_accuracy if s.avg_accuracy is not None else "N/D",
                    "Δ Elo netto": f"{s.net_elo_delta:+d}",
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("#### Sezione 2 — Errori Ricorrenti per Posizione Esatta (Prime 12 Mosse)")
    st.caption(
        "Raggruppati per posizione esatta normalizzata EPD (cattura anche trasposizioni di ordine mosse). "
        "Freccia **rossa**: mossa sbagliata che ripeti. Freccia **verde**: miglior mossa di Stockfish."
    )

    if not recurring_mistakes:
        st.info(
            "Nessun errore ricorrente in apertura oltre soglia (almeno 3 occorrenze e perdita "
            "media ≥ 50 cp entro mossa 12) con i filtri attuali."
        )
        return

    for idx, item in enumerate(recurring_mistakes, start=1):
        color_lbl = "Bianco" if item.player_color == "white" else "Nero"
        header = (
            f"#{idx} — {item.opening_name} ({item.eco}, {color_lbl}, mossa ~{item.typical_fullmove}): "
            f"evita '{item.played_move_san}' ({item.occurrences}x, -{item.avg_cpl:.0f} cp medi, "
            f"impatto {item.total_impact_cpl:.0f} cp)"
        )
        with st.expander(header, expanded=(idx <= 2)):
            left, right = st.columns([1.05, 1.35])
            with left:
                svg = render_opening_mistake_svg(
                    epd=item.epd,
                    wrong_move_uci=item.played_move_uci,
                    best_move_uci=item.recommended_move_uci,
                    player_color=item.player_color,
                    size=360,
                )
                st.markdown(svg, unsafe_allow_html=True)
                st.caption("🔴 Mossa errata ricorrente · 🟢 Correzione Stockfish")
            with right:
                st.error(f"**Mossa ricorrente da correggere:** `{item.played_move_san}`")
                st.success(f"**Mossa raccomandata Stockfish:** `{item.recommended_move_san}`")
                pv_str = " ".join(item.recommended_pv_san) if item.recommended_pv_san else item.recommended_move_san
                st.markdown(f"**Linea correttiva (6 semimosse SAN):** `{pv_str}`")
                st.markdown(
                    f"**Ripetuta:** `{item.occurrences}` volte | **Perdita media:** `-{item.avg_cpl:.1f} cp` | "
                    f"**Winrate/Score quando giocata:** `{item.winrate_when_played:.1f}%`"
                )
                last_dt = (
                    datetime.fromtimestamp(item.last_seen_timestamp, tz=timezone.utc).strftime("%d/%m/%Y")
                    if item.last_seen_timestamp > 0
                    else "N/D"
                )
                st.markdown(f"**Ultima occorrenza:** {last_dt} | **EPD:** `{item.epd}`")
                st.info(item.corrective_note)
                if item.sample_game_urls:
                    links = " · ".join(
                        f"[Partita {i}]({url})" for i, url in enumerate(item.sample_game_urls, start=1)
                    )
                    st.markdown(f"**Partite di esempio:** {links}")
