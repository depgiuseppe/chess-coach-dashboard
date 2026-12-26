"""Tab 8 — Revisione Partita mossa per mossa (stile Chess.com) su tutte le partite analizzate."""

from __future__ import annotations

import math

import chess
import chess.svg
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from chess_coach.analytics.ai_coach_gemini import (
    find_agy_binary,
    generate_gemini_game_comments,
    get_cached_ai_comments,
)
from chess_coach.analytics.game_review import build_single_game_review
from chess_coach.models import GameRecord
from chess_coach.storage.repository import Repository


def _eval_bar_html(wcp: int, wmate: int | None, flipped: bool) -> str:
    if wmate is not None:
        white_pct = 96.0 if wmate > 0 else 4.0
        lbl = f"M{abs(wmate)}"
        white_winning = wmate > 0
    else:
        clamped = max(-700, min(700, wcp))
        white_pct = max(4.0, min(96.0, 50.0 + 46.0 * math.tanh(clamped / 320.0)))
        lbl = f"{wcp / 100.0:+.2f}"
        white_winning = wcp >= 0

    left_pct = (100.0 - white_pct) if not flipped else white_pct
    left_col = "#262421" if not flipped else "#f8fafc"
    right_col = "#f8fafc" if not flipped else "#262421"
    who = "Bianco" if white_winning else "Nero"
    return (
        f'<div style="margin:6px 0 10px 0;">'
        f'<div style="display:flex;justify-content:space-between;font-size:0.82rem;font-weight:700;">'
        f'<span>{"⚫ Nero" if not flipped else "⚪ Bianco"}</span>'
        f'<span>Vantaggio: {lbl} ({who})</span>'
        f'<span>{"⚪ Bianco" if not flipped else "⚫ Nero"}</span></div>'
        f'<div style="width:100%;height:14px;border-radius:6px;overflow:hidden;border:1px solid #cbd5e1;display:flex;">'
        f'<div style="width:{left_pct:.1f}%;background:{left_col};"></div>'
        f'<div style="width:{100.0 - left_pct:.1f}%;background:{right_col};"></div>'
        f"</div></div>"
    )


def render_tab_game_review(repo: Repository, games: list[GameRecord]) -> None:
    st.subheader("🎬 Revisione Partita mossa per mossa (stile Chess.com)")
    analyzed_games = sorted((g for g in games if g.analyzed), key=lambda g: g.end_time, reverse=True)
    if not analyzed_games:
        st.info("Nessuna partita analizzata disponibile con i filtri attuali.")
        return

    st.caption(
        f"💡 Puoi rivedere mossa dopo mossa tutte le **{len(analyzed_games)}** partite analizzate, "
        "con barra del vantaggio Bianco/Nero, commento del Coach su ogni mossa e linea migliore di Stockfish."
    )

    f1, f2 = st.columns([2, 1])
    search_q = f1.text_input("🔍 Cerca avversario, apertura o ECO:", key="tab8_search").strip().lower()
    res_filter = f2.selectbox("Esito:", ["Tutti", "Vittoria", "Patta", "Sconfitta"], key="tab8_res")

    filtered = []
    for g in analyzed_games:
        res_it = "Vittoria" if g.score == 1.0 else ("Patta" if g.score == 0.5 else "Sconfitta")
        if res_filter != "Tutti" and res_it != res_filter:
            continue
        if search_q and not (
            search_q in g.opponent_username.lower()
            or search_q in g.opening_name.lower()
            or search_q in g.eco.lower()
        ):
            continue
        filtered.append(g)

    if not filtered:
        st.info("Nessuna partita trovata con questa ricerca.")
        return

    shown = filtered[:250]
    labels = [
        f"{'🏆' if g.score == 1.0 else ('🤝' if g.score == 0.5 else '❌')} "
        f"{'⚪' if g.player_color == 'white' else '⚫'} vs {g.opponent_username} ({g.opponent_rating}) "
        f"· {g.opening_name or g.eco or 'N/D'} [{g.archive_month}]"
        for g in shown
    ]
    sel_idx = st.selectbox(
        f"Seleziona partita ({len(filtered)} disponibili):",
        options=list(range(len(shown))),
        format_func=lambda i: labels[i],
        key="tab8_game_sel",
    )
    game = shown[sel_idx]
    moves = repo.get_moves_for_game(game.game_url)
    cached_ai = get_cached_ai_comments(repo.db_path, game.game_url)
    review = build_single_game_review(game, moves, ai_comments=cached_ai)
    if review is None:
        st.warning("Mosse non disponibili per questa partita.")
        return

    ai_bar1, ai_bar2 = st.columns([2.2, 1.2])
    with ai_bar1:
        if cached_ai:
            st.success(f"🤖 Commenti narrativi **Gemini 3.8 Flash** attivi ({len(cached_ai)} mosse salvate in cache).")
        else:
            st.caption("🧠 Commenti tattico-posizionali Coach AI attivi su tutte le mosse. Puoi anche generare una narrazione estesa con Gemini 3.8 Flash.")
    with ai_bar2:
        if find_agy_binary() and st.button(
            "🤖 Genera commenti AI (Gemini 3.8 Flash)",
            key=f"tab8_gen_ai_{game.uuid or sel_idx}",
            use_container_width=True,
        ):
            with st.spinner("Gemini 3.8 Flash sta scrivendo i commenti da Maestro per tutta la partita..."):
                try:
                    generate_gemini_game_comments(repo.db_path, game, moves)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Errore generazione Gemini 3.8 Flash: {exc}")

    rev_moves = review["moves"]
    total_plies = len(rev_moves)
    state_game_key = "tab8_curr_game_url"
    ply_key = "tab8_curr_ply"
    pv_mode_key = "tab8_pv_step"
    if st.session_state.get(state_game_key) != game.game_url:
        st.session_state[state_game_key] = game.game_url
        st.session_state[ply_key] = 0
        st.session_state[pv_mode_key] = -1

    ply = max(0, min(total_plies, int(st.session_state.get(ply_key, 0))))
    mv = rev_moves[ply - 1] if ply > 0 else None
    flipped = review["pcolor"] == "b"

    left, right = st.columns([1.1, 1.3])
    with left:
        pv_step = int(st.session_state.get(pv_mode_key, -1))
        arrows: list[chess.svg.Arrow] = []
        last_mv: chess.Move | None = None

        if mv is not None and pv_step >= 0 and mv.get("bpv"):
            steps = mv["bpv"]
            pv_step = min(pv_step, len(steps) - 1)
            step_obj = steps[pv_step]
            board = chess.Board(f"{step_obj['fen']} 0 1")
            try:
                last_mv = chess.Move.from_uci(step_obj["uci"])
            except ValueError:
                last_mv = None
            st.info(f"👁️ Linea Stockfish ({pv_step + 1}/{len(steps)}): **{step_obj['san']}**")
        else:
            fen_show = f"{mv['fen']} 0 1" if mv is not None else chess.STARTING_FEN
            board = chess.Board(fen_show)
            if mv is not None:
                try:
                    last_mv = chess.Move.from_uci(mv["uci"])
                except ValueError:
                    last_mv = None
                if mv["q"] in ("inaccuracy", "mistake", "blunder") and mv["buci"] and mv["buci"] != mv["uci"]:
                    try:
                        bm = chess.Move.from_uci(mv["buci"])
                        arrows.append(chess.svg.Arrow(bm.from_square, bm.to_square, color="#16a34a"))
                    except ValueError:
                        pass

        svg = chess.svg.board(
            board=board,
            lastmove=last_mv,
            arrows=arrows,
            orientation=chess.BLACK if flipped else chess.WHITE,
            size=400,
        )
        st.markdown(svg, unsafe_allow_html=True)
        st.markdown(
            _eval_bar_html(
                mv["wcp"] if mv else 0,
                mv["wm"] if mv else None,
                flipped,
            ),
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4 = st.columns(4)
        if c1.button("⏮ Inizio", key="tab8_first", use_container_width=True):
            st.session_state[ply_key] = 0
            st.session_state[pv_mode_key] = -1
            st.rerun()
        if c2.button("◀ Indietro", key="tab8_prev", use_container_width=True):
            st.session_state[ply_key] = max(0, ply - 1)
            st.session_state[pv_mode_key] = -1
            st.rerun()
        if c3.button("▶ Avanti", key="tab8_next", type="primary", use_container_width=True):
            st.session_state[ply_key] = min(total_plies, ply + 1)
            st.session_state[pv_mode_key] = -1
            st.rerun()
        if c4.button("⏭ Fine", key="tab8_last", use_container_width=True):
            st.session_state[ply_key] = total_plies
            st.session_state[pv_mode_key] = -1
            st.rerun()

        slider_ply = st.slider(
            "Vai alla semimossa:",
            0,
            total_plies,
            value=ply,
            key="tab8_ply_slider",
        )
        if slider_ply != ply:
            st.session_state[ply_key] = slider_ply
            st.session_state[pv_mode_key] = -1
            st.rerun()

    with right:
        if mv is not None:
            turn_dot = "." if mv["c"] == "w" else "..."
            st.markdown(f"### `{mv['sym']}` {mv['fm']}{turn_dot} `{mv['san']}` — **{mv['ql']}**")
            if mv["q"] in ("blunder", "mistake"):
                st.error(mv["cmt"])
            elif mv["q"] == "inaccuracy":
                st.warning(mv["cmt"])
            else:
                st.success(mv["cmt"])

            if mv.get("bpv"):
                p_c1, p_c2, p_c3 = st.columns(3)
                if p_c1.button("👁️ Linea migliore", key="tab8_pv_show", use_container_width=True):
                    st.session_state[pv_mode_key] = 0
                    st.rerun()
                if p_c2.button("▶ Mossa linea", key="tab8_pv_next", use_container_width=True):
                    cur = int(st.session_state.get(pv_mode_key, -1))
                    st.session_state[pv_mode_key] = min(len(mv["bpv"]) - 1, cur + 1)
                    st.rerun()
                if p_c3.button("↩️ Partita", key="tab8_pv_exit", use_container_width=True):
                    st.session_state[pv_mode_key] = -1
                    st.rerun()
        else:
            st.info(f"Posizione iniziale — **{review['opening']}**. Usa **▶ Avanti** o i momenti chiave sotto.")

        km = review["key_moments"]
        km_cols = st.columns(3)
        if km.get("tactic") and km_cols[0].button(f"⭐ Tattica (#{km['tactic']})", key="tab8_km_t"):
            st.session_state[ply_key] = km["tactic"]
            st.session_state[pv_mode_key] = -1
            st.rerun()
        if km.get("blunder") and km_cols[1].button(f"?? Blunder (#{km['blunder']})", key="tab8_km_b"):
            st.session_state[ply_key] = km["blunder"]
            st.session_state[pv_mode_key] = -1
            st.rerun()
        if km.get("missed_mate") and km_cols[2].button(f"⚡ Matto (#{km['missed_mate']})", key="tab8_km_m"):
            st.session_state[ply_key] = km["missed_mate"]
            st.session_state[pv_mode_key] = -1
            st.rerun()

        ys = [0.0] + [max(-8.0, min(8.0, m["wcp"] / 100.0)) for m in rev_moves]
        fig = go.Figure(
            go.Scatter(
                x=list(range(len(ys))),
                y=ys,
                mode="lines",
                fill="tozeroy",
                line={"color": "#059669", "width": 2},
            )
        )
        fig.add_vline(x=ply, line_color="#f97316", line_dash="dash")
        fig.update_layout(
            height=170,
            margin={"l": 10, "r": 10, "t": 10, "b": 10},
            yaxis={"range": [-8.2, 8.2], "title": "Eval"},
        )
        st.plotly_chart(fig, use_container_width=True)

        a1, a2 = st.columns(2)
        a1.metric(
            f"⚪ {review['wname']}",
            f"{review['wacc']:.1f}%",
            f"Elo stimato: {review['w_elo_est']}",
        )
        a2.metric(
            f"⚫ {review['bname']}",
            f"{review['bacc']:.1f}%",
            f"Elo stimato: {review['b_elo_est']}",
        )

        q_labels = [
            ("brilliant", "!! Brillante"),
            ("great", "! Grande mossa"),
            ("best", "★ Migliore"),
            ("excellent", "✓ Eccellente"),
            ("good", "✓ Buona"),
            ("inaccuracy", "?! Imprecisione"),
            ("mistake", "? Errore"),
            ("blunder", "?? Errore grave"),
        ]
        df_q = pd.DataFrame(
            [
                {
                    "Qualità": lbl,
                    "Bianco": review["wcounts"][k],
                    "Nero": review["bcounts"][k],
                }
                for k, lbl in q_labels
            ]
        )
        st.dataframe(df_q, use_container_width=True, hide_index=True)
        st.markdown(f"[Apri partita su Chess.com]({game.game_url})")
