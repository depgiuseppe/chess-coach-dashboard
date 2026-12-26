"""Thread-safe background job orchestration with Queue events and cooperative cancellation.

Strict architectural rule: NEVER import streamlit or touch st.session_state here.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from chess_coach.errors import AppError, JobCancelledError
from chess_coach.models import JobEvent, JobSnapshot, JobStatus

logger = logging.getLogger("chess_coach.services.job_manager")

JobRunner = Callable[
    [threading.Event, Callable[[int, int, str, str], None]],
    dict[str, int],
]


@dataclass
class _JobState:
    job_id: str
    session_id: str
    job_type: str
    username: str
    runner: JobRunner
    status: JobStatus = JobStatus.QUEUED
    phase: str = "In coda"
    completed_items: int = 0
    total_items: int = 1
    message: str = "In attesa di esecuzione..."
    started_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    games_synced: int = 0
    games_analyzed: int = 0
    error_code: str | None = None
    error_user_message: str | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    recent_logs: deque[str] = field(default_factory=lambda: deque(maxlen=25))

    def to_snapshot(self) -> JobSnapshot:
        ratio = 0.0
        if self.status == JobStatus.FINISHED:
            ratio = 1.0
        elif self.total_items > 0:
            ratio = max(0.0, min(1.0, self.completed_items / self.total_items))
        return JobSnapshot(
            job_id=self.job_id,
            session_id=self.session_id,
            job_type=self.job_type,
            username=self.username,
            status=self.status,
            phase=self.phase,
            completed_items=self.completed_items,
            total_items=self.total_items,
            progress_ratio=ratio,
            message=self.message,
            started_at=self.started_at,
            updated_at=self.updated_at,
            finished_at=self.finished_at,
            games_synced=self.games_synced,
            games_analyzed=self.games_analyzed,
            error_code=self.error_code,
            error_user_message=self.error_user_message,
            recent_logs=tuple(self.recent_logs),
        )


class JobManager:
    """Manages queued and running background sync/analysis jobs cleanly across UI reloads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, _JobState] = {}
        self._pending_queue: deque[str] = deque()
        self._events: queue.Queue[JobEvent] = queue.Queue()
        self._worker_running = False
        self._worker_thread: threading.Thread | None = None

    def _emit(self, state: _JobState) -> None:
        self._events.put(
            JobEvent(
                job_id=state.job_id,
                session_id=state.session_id,
                status=state.status,
                phase=state.phase,
                completed_items=state.completed_items,
                total_items=state.total_items,
                message=state.message,
                timestamp=state.updated_at,
                error_code=state.error_code,
                error_message=state.error_user_message,
            )
        )

    def drain_events(self) -> list[JobEvent]:
        """Drain currently queued immutable JobEvent objects."""
        drained: list[JobEvent] = []
        while True:
            try:
                drained.append(self._events.get_nowait())
            except queue.Empty:
                break
        return drained

    def submit(
        self,
        *,
        session_id: str,
        job_type: str,
        username: str,
        runner: JobRunner,
    ) -> str:
        """Enqueue a background job and start the dispatcher thread if idle."""
        job_id = f"{job_type}-{uuid.uuid4().hex[:8]}"
        now = time.time()
        state = _JobState(
            job_id=job_id,
            session_id=session_id,
            job_type=job_type,
            username=username,
            runner=runner,
            started_at=now,
            updated_at=now,
        )
        state.recent_logs.append(f"[{job_type}] Job accodato per {username}.")

        with self._lock:
            self._jobs[job_id] = state
            self._pending_queue.append(job_id)
            self._emit(state)
            if not self._worker_running:
                self._worker_running = True
                self._worker_thread = threading.Thread(
                    target=self._dispatch_loop,
                    name="chess-coach-job-dispatcher",
                    daemon=True,
                )
                self._worker_thread.start()

        return job_id

    def _dispatch_loop(self) -> None:
        while True:
            with self._lock:
                state: _JobState | None = None
                while self._pending_queue:
                    next_id = self._pending_queue.popleft()
                    candidate = self._jobs.get(next_id)
                    if candidate is not None and candidate.status == JobStatus.QUEUED:
                        state = candidate
                        break
                if state is None:
                    self._worker_running = False
                    return

                state.status = JobStatus.RUNNING
                state.phase = "Avvio"
                state.message = "Job in esecuzione..."
                state.updated_at = time.time()
                state.recent_logs.append("Esecuzione avviata.")
                self._emit(state)

            def _progress(done: int, total: int, phase: str, msg: str) -> None:
                with self._lock:
                    if state.status != JobStatus.RUNNING:
                        return
                    state.completed_items = max(0, int(done))
                    state.total_items = max(1, int(total))
                    state.phase = phase
                    state.message = msg
                    state.updated_at = time.time()
                    if msg:
                        state.recent_logs.append(msg)
                    self._emit(state)

            try:
                metrics = state.runner(state.cancel_event, _progress) or {}
                with self._lock:
                    now = time.time()
                    state.games_synced = int(metrics.get("games_synced", 0) or 0)
                    state.games_analyzed = int(metrics.get("games_analyzed", 0) or 0)
                    if state.cancel_event.is_set():
                        state.status = JobStatus.CANCELLED
                        state.phase = "Annullato"
                        state.message = "Operazione annullata dall'utente."
                    else:
                        state.status = JobStatus.FINISHED
                        state.phase = "Completato"
                        state.completed_items = state.total_items
                        state.message = (
                            f"Completato (sync +{state.games_synced}, analizzate {state.games_analyzed})."
                        )
                    state.updated_at = now
                    state.finished_at = now
                    state.recent_logs.append(state.message)
                    self._emit(state)
            except JobCancelledError as exc:
                with self._lock:
                    now = time.time()
                    state.status = JobStatus.CANCELLED
                    state.phase = "Annullato"
                    state.message = exc.user_message
                    state.updated_at = now
                    state.finished_at = now
                    state.recent_logs.append(exc.user_message)
                    self._emit(state)
            except AppError as exc:
                logger.warning("Job %s fallito (%s): %s", state.job_id, exc.code, exc.user_message)
                with self._lock:
                    now = time.time()
                    state.status = JobStatus.ERROR
                    state.phase = "Errore"
                    state.error_code = exc.code
                    state.error_user_message = exc.user_message
                    state.message = exc.user_message
                    state.updated_at = now
                    state.finished_at = now
                    state.recent_logs.append(f"ERRORE [{exc.code}]: {exc.user_message}")
                    self._emit(state)
            except Exception as exc:
                logger.exception("Errore inatteso nel job %s", state.job_id)
                with self._lock:
                    now = time.time()
                    state.status = JobStatus.ERROR
                    state.phase = "Errore"
                    state.error_code = "UNEXPECTED_ERROR"
                    state.error_user_message = f"Errore imprevisto: {exc}"
                    state.message = state.error_user_message
                    state.updated_at = now
                    state.finished_at = now
                    state.recent_logs.append(state.error_user_message)
                    self._emit(state)

    def cancel(self, job_id: str) -> JobSnapshot:
        """Remove a QUEUED job immediately or cooperatively cancel a RUNNING job."""
        with self._lock:
            state = self._jobs.get(job_id)
            if state is None:
                raise KeyError(f"Job non trovato: {job_id}")

            now = time.time()
            if state.status == JobStatus.QUEUED:
                try:
                    self._pending_queue.remove(job_id)
                except ValueError:
                    pass
                state.cancel_event.set()
                state.status = JobStatus.CANCELLED
                state.phase = "Annullato"
                state.message = "Job rimosso dalla coda prima dell'avvio."
                state.updated_at = now
                state.finished_at = now
                state.recent_logs.append(state.message)
                self._emit(state)
            elif state.status == JobStatus.RUNNING:
                state.cancel_event.set()
                state.phase = "Annullamento..."
                state.message = "Segnale di arresto inviato ai worker Stockfish..."
                state.updated_at = now
                state.recent_logs.append(state.message)
                self._emit(state)

            return state.to_snapshot()

    def snapshot(self, job_id: str) -> JobSnapshot:
        with self._lock:
            state = self._jobs.get(job_id)
            if state is None:
                raise KeyError(f"Job non trovato: {job_id}")
            return state.to_snapshot()

    def active_job_for(self, session_id: str) -> JobSnapshot | None:
        """Return the latest QUEUED/RUNNING job for session_id, if any."""
        with self._lock:
            candidates = [
                st
                for st in self._jobs.values()
                if st.session_id == session_id
                and st.status in (JobStatus.QUEUED, JobStatus.RUNNING)
            ]
            if not candidates:
                return None
            latest = max(candidates, key=lambda st: st.updated_at)
            return latest.to_snapshot()

    def latest_job_for(self, session_id: str) -> JobSnapshot | None:
        """Return the most recent job (active or terminal) for session_id."""
        with self._lock:
            candidates = [st for st in self._jobs.values() if st.session_id == session_id]
            if not candidates:
                return None
            latest = max(candidates, key=lambda st: st.updated_at)
            return latest.to_snapshot()

    def list_jobs(self, session_id: str | None = None) -> list[JobSnapshot]:
        with self._lock:
            states = [
                st
                for st in self._jobs.values()
                if session_id is None or st.session_id == session_id
            ]
            states.sort(key=lambda st: st.started_at, reverse=True)
            return [st.to_snapshot() for st in states]
