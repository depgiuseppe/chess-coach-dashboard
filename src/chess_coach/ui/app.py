"""Main reactive Streamlit dashboard for Chess.com Longitudinal Analytics & Coaching Suite.

Concurrency guarantees:
- JobManager is a process-level singleton via @st.cache_resource.
- Zero time.sleep calls anywhere in the UI.
- @st.fragment(run_every=POLL_INTERVAL_SECONDS) runs ONLY while a job is QUEUED or RUNNING,
  triggering a full st.rerun() when the job reaches a terminal state.
- Pure local dashboard with zero external messaging integrations.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from datetime import date, datetime, time as dt_time, timezone

import streamlit as st

from chess_coach import config
from chess_coach.analytics.coaching import build_top5_recommendations, extract_personal_puzzles
from chess_coach.analytics.longitudinal import (
    compute_error_evolution_table,
    compute_longitudinal_timeseries,
    compute_strategy_shifts,
    compute_style_evolution,
    get_hall_of_fame_tactics,
)
from chess_coach.analytics.metrics import (
    compute_opening_eco_stats,
    compute_overview_kpis,
    compute_time_and_tilt_analytics,
)
from chess_coach.analytics.opening_mistakes import find_recurring_opening_mistakes
from chess_coach.clients.chesscom_client import ChessComClient
from chess_coach.engine.stockfish_analyzer import analyze_games_batch
from chess_coach.env_check import run_environment_checks
from chess_coach.logging_setup import configure_logging
from chess_coach.models import JobSnapshot, JobStatus
from chess_coach.services.job_manager import JobManager
from chess_coach.storage.repository import Repository
from chess_coach.ui.tabs.tab1_profile import render_tab_profile
from chess_coach.ui.tabs.tab2_evolution import render_tab_evolution
from chess_coach.ui.tabs.tab3_strategy import render_tab_strategy
from chess_coach.ui.tabs.tab4_tactics import render_tab_tactics
from chess_coach.ui.tabs.tab5_openings import render_tab_openings
from chess_coach.ui.tabs.tab6_time_tilt import render_tab_time_tilt
from chess_coach.ui.tabs.tab7_coach import render_tab_coach
from chess_coach.ui.tabs.tab8_game_review import render_tab_game_review


@st.cache_resource
def get_job_manager() -> JobManager:
    """Return the shared thread-safe JobManager singleton."""
    configure_logging()
    return JobManager()


@st.cache_resource
def get_env_status() -> dict[str, str | int | bool]:
    """Run Stockfish UCI and disk-space checks once per server process."""
    return run_environment_checks(verify_uci=True)


def _get_session_id() -> str:
    sid = st.session_state.get("cc_session_id")
    if not sid:
        sid = uuid.uuid4().hex
        st.session_state["cc_session_id"] = sid
    return str(sid)


def _make_sync_runner(username: str):
    def _run(
        cancel_event: threading.Event,
        progress: Callable[[int, int, str, str], None],
    ) -> dict[str, int]:
        repo = Repository(config.get_db_path())
        with ChessComClient() as client:
            synced = client.sync_player_data(
                username,
                repo,
                cancel_event=cancel_event,
                progress_callback=lambda done, total, msg: progress(done, total, "Sync Chess.com", msg),
            )
        return {"games_synced": synced, "games_analyzed": 0}

    return _run


def _make_analyze_runner(username: str, time_classes: list[str] | None, limit: int | None):
    def _run(
        cancel_event: threading.Event,
        progress: Callable[[int, int, str, str], None],
    ) -> dict[str, int]:
        repo = Repository(config.get_db_path())
        pending = repo.get_unanalyzed_standard_games(
            username,
            time_classes=time_classes,
            limit=limit,
        )
        if not pending:
            progress(1, 1, "Analisi Stockfish", "Nessuna partita standard da analizzare.")
            return {"games_synced": 0, "games_analyzed": 0}
        analyzed = analyze_games_batch(
            pending,
            repo,
            cancel_event=cancel_event,
            progress_callback=lambda done, total, msg: progress(
                done, total, "Analisi Stockfish", msg
            ),
        )
        return {"games_synced": 0, "games_analyzed": analyzed}

    return _run


def _make_sync_and_analyze_runner(
    username: str,
    time_classes: list[str] | None,
    limit: int | None,
):
    def _run(
        cancel_event: threading.Event,
        progress: Callable[[int, int, str, str], None],
    ) -> dict[str, int]:
        repo = Repository(config.get_db_path())
        with ChessComClient() as client:
            synced = client.sync_player_data(
                username,
                repo,
                cancel_event=cancel_event,
                progress_callback=lambda done, total, msg: progress(done, total, "Sync Chess.com", msg),
            )
        pending = repo.get_unanalyzed_standard_games(
            username,
            time_classes=time_classes,
            limit=limit,
        )
        analyzed = 0
        if pending:
            analyzed = analyze_games_batch(
                pending,
                repo,
                cancel_event=cancel_event,
                progress_callback=lambda done, total, msg: progress(
                    done, total, "Analisi Stockfish", msg
                ),
            )
        return {"games_synced": synced, "games_analyzed": analyzed}

    return _run


def _render_job_banner(manager: JobManager, session_id: str) -> None:
    """Render live polling fragment only while a job is QUEUED/RUNNING."""
    active = manager.active_job_for(session_id)
    if active is not None:
        st.session_state["cc_active_job_id"] = active.job_id

        @st.fragment(run_every=config.POLL_INTERVAL_SECONDS)
        def _poll_active_job() -> None:
            job_id = st.session_state.get("cc_active_job_id")
            if not job_id:
                return
            try:
                snap: JobSnapshot = manager.snapshot(str(job_id))
            except KeyError:
                st.session_state.pop("cc_active_job_id", None)
                return

            if snap.status in (JobStatus.QUEUED, JobStatus.RUNNING):
                with st.container(border=True):
                    top_l, top_r = st.columns([4, 1])
                    with top_l:
                        st.markdown(f"**{snap.phase}** — `{snap.job_id}` (`{snap.status.value}`)")
                        st.progress(snap.progress_ratio)
                        st.caption(snap.message)
                    with top_r:
                        if st.button("Annulla job", key=f"cancel_{snap.job_id}", type="secondary"):
                            manager.cancel(snap.job_id)
                            st.rerun()
            else:
                st.session_state.pop("cc_active_job_id", None)
                st.rerun()

        _poll_active_job()
        return

    latest = manager.latest_job_for(session_id)
    if latest is None:
        return
    if latest.status == JobStatus.FINISHED:
        st.success(f"Ultimo job completato (`{latest.job_id}`): {latest.message}")
    elif latest.status == JobStatus.CANCELLED:
        st.warning(f"Ultimo job annullato (`{latest.job_id}`): {latest.message}")
    elif latest.status == JobStatus.ERROR:
        st.error(
            f"Errore nel job `{latest.job_id}` [{latest.error_code or 'ERR'}]: "
            f"{latest.error_user_message or latest.message}"
        )


def main() -> None:
    st.set_page_config(
        page_title="Chess.com Longitudinal Coach — giuseppedepascali",
        page_icon="♟️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    manager = get_job_manager()
    env_status = get_env_status()
    repo = Repository(config.get_db_path())
    session_id = _get_session_id()

    # Restore active job after page reload
    restored = manager.active_job_for(session_id)
    if restored is not None:
        st.session_state["cc_active_job_id"] = restored.job_id

    st.title("♟️ Chess.com Longitudinal Analytics & Coaching Suite")

    # --- Sidebar ---
    st.sidebar.header("Configurazione & Controlli")
    username = st.sidebar.text_input(
        "Username Chess.com:",
        value=config.DEFAULT_USERNAME,
        key="cc_username",
    ).strip().lower() or config.DEFAULT_USERNAME

    if env_status.get("stockfish_ok"):
        st.sidebar.success(f"Stockfish: {env_status.get('stockfish_name')}")
    else:
        st.sidebar.error(f"Stockfish non pronto: {env_status.get('stockfish_error')}")

    if env_status.get("disk_ok"):
        st.sidebar.caption(f"Spazio disco libero: {env_status.get('free_disk_mb')} MB")
    else:
        st.sidebar.error(str(env_status.get("disk_error")))

    st.sidebar.divider()
    st.sidebar.subheader("Filtri Globali")

    time_class_options = ["rapid", "blitz", "bullet", "daily"]
    selected_time_classes = st.sidebar.multiselect(
        "Cadenza:",
        options=time_class_options,
        default=["rapid"],
        key="filter_time_classes",
    )
    active_time_classes: list[str] | None = selected_time_classes if selected_time_classes else None

    use_date_filter = st.sidebar.checkbox("Filtra per periodo", value=False, key="filter_use_dates")
    start_ts: int | None = None
    end_ts: int | None = None
    if use_date_filter:
        d_col1, d_col2 = st.sidebar.columns(2)
        start_date = d_col1.date_input("Dal", value=date(2022, 1, 1), key="filter_start_date")
        end_date = d_col2.date_input("Al", value=date.today(), key="filter_end_date")
        start_ts = int(datetime.combine(start_date, dt_time.min, tzinfo=timezone.utc).timestamp())
        end_ts = int(datetime.combine(end_date, dt_time.max, tzinfo=timezone.utc).timestamp())

    color_choice = st.sidebar.selectbox(
        "Colore:",
        options=["Entrambi", "Bianco", "Nero"],
        index=0,
        key="filter_color",
    )
    player_color: str | None = (
        "white" if color_choice == "Bianco" else ("black" if color_choice == "Nero" else None)
    )

    rated_choice = st.sidebar.selectbox(
        "Tipo partita:",
        options=["Tutte", "Solo Rated", "Solo Unrated"],
        index=0,
        key="filter_rated",
    )
    rated_only: bool | None = (
        True if rated_choice == "Solo Rated" else (False if rated_choice == "Solo Unrated" else None)
    )

    elo_range = st.sidebar.slider(
        "Range Elo avversario:",
        min_value=0,
        max_value=3200,
        value=(0, 3200),
        step=50,
        key="filter_opp_elo",
    )
    min_opp_elo: int | None = elo_range[0] if elo_range[0] > 0 else None
    max_opp_elo: int | None = elo_range[1] if elo_range[1] < 3200 else None

    st.sidebar.divider()
    st.sidebar.subheader("Aggiornamento & Analisi")
    counts = repo.count_games_status(username, time_classes=active_time_classes)
    st.sidebar.caption(
        f"Partite in DB ({', '.join(active_time_classes or ['tutte'])}): "
        f"**{counts['total']}** (analizzate: **{counts['analyzed']}**, in coda: **{counts['pending']}**)"
    )

    max_batch_games = st.sidebar.number_input(
        "Limite partite per run analisi (0 = tutte):",
        min_value=0,
        max_value=5000,
        value=50,
        step=10,
        key="analyze_limit_input",
    )
    analyze_limit: int | None = int(max_batch_games) if max_batch_games > 0 else None
    is_busy = manager.active_job_for(session_id) is not None

    if st.sidebar.button("Sync Incrementale Chess.com", disabled=is_busy, use_container_width=True):
        jid = manager.submit(
            session_id=session_id,
            job_type="sync",
            username=username,
            runner=_make_sync_runner(username),
        )
        st.session_state["cc_active_job_id"] = jid
        st.rerun()

    if st.sidebar.button(
        "Analizza con Stockfish (Parallelo)",
        disabled=is_busy or not bool(env_status.get("stockfish_ok")),
        use_container_width=True,
    ):
        jid = manager.submit(
            session_id=session_id,
            job_type="analyze",
            username=username,
            runner=_make_analyze_runner(username, active_time_classes, analyze_limit),
        )
        st.session_state["cc_active_job_id"] = jid
        st.rerun()

    if st.sidebar.button(
        "Sync + Analisi Completa",
        disabled=is_busy or not bool(env_status.get("stockfish_ok")),
        type="primary",
        use_container_width=True,
    ):
        jid = manager.submit(
            session_id=session_id,
            job_type="sync_analyze",
            username=username,
            runner=_make_sync_and_analyze_runner(username, active_time_classes, analyze_limit),
        )
        st.session_state["cc_active_job_id"] = jid
        st.rerun()

    # Non-blocking live job monitor
    _render_job_banner(manager, session_id)

    # --- Query filtered dataset ---
    profile = repo.get_profile(username)
    stats = repo.get_stats(username)
    games = repo.query_games(
        username,
        time_classes=active_time_classes,
        start_ts=start_ts,
        end_ts=end_ts,
        player_color=player_color,
        rated_only=rated_only,
        min_opp_rating=min_opp_elo,
        max_opp_rating=max_opp_elo,
        rules="chess",
    )
    summaries = repo.get_summaries_for_filter(
        username,
        time_classes=active_time_classes,
        start_ts=start_ts,
        end_ts=end_ts,
        player_color=player_color,
        rated_only=rated_only,
        min_opp_rating=min_opp_elo,
        max_opp_rating=max_opp_elo,
        rules="chess",
    )
    player_moves = repo.get_player_moves_for_filter(
        username,
        time_classes=active_time_classes,
        start_ts=start_ts,
        end_ts=end_ts,
        player_color=player_color,
        rated_only=rated_only,
        min_opp_rating=min_opp_elo,
        max_opp_rating=max_opp_elo,
        rules="chess",
    )
    games_by_url = {g.game_url: g for g in games}

    overview_kpis = compute_overview_kpis(games, summaries)
    timeseries = compute_longitudinal_timeseries(games, summaries)
    error_evolution = compute_error_evolution_table(games, summaries)
    strategy_shifts = compute_strategy_shifts(games)
    style_evolution = compute_style_evolution(games, summaries)
    tactics = get_hall_of_fame_tactics(player_moves, games_by_url)
    eco_stats = compute_opening_eco_stats(games, summaries)
    recurring_mistakes = find_recurring_opening_mistakes(player_moves, games_by_url)
    tilt_analytics = compute_time_and_tilt_analytics(games, summaries, player_moves)
    recommendations = build_top5_recommendations(error_evolution, recurring_mistakes, tilt_analytics)
    puzzles = extract_personal_puzzles(player_moves, games_by_url, recurring_mistakes)

    tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs(
        [
            "1. Profilo & Panoramica",
            "2. Evoluzione & Errori Risolti",
            "3. Strategie & Stile",
            "4. Hall of Fame Tattiche",
            "5. Aperture & Errori Ricorrenti",
            "6. Tempo & Tilt",
            "7. Coach & Puzzle",
            "8. 🎬 Revisione Partita",
        ]
    )

    with tab1:
        render_tab_profile(profile, stats, overview_kpis, games)
    with tab2:
        render_tab_evolution(timeseries, error_evolution)
    with tab3:
        render_tab_strategy(strategy_shifts, style_evolution)
    with tab4:
        render_tab_tactics(tactics)
    with tab5:
        render_tab_openings(eco_stats, recurring_mistakes)
    with tab6:
        render_tab_time_tilt(tilt_analytics)
    with tab7:
        render_tab_coach(
            username=username,
            overview_kpis=overview_kpis,
            error_evolution=error_evolution,
            recurring_openings=recurring_mistakes,
            recommendations=recommendations,
            puzzles=puzzles,
        )
    with tab8:
        render_tab_game_review(repo, games)


if __name__ == "__main__":
    main()
