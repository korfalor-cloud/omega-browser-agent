"""
Advanced Scheduler - APScheduler integration with cron, interval, and one-time job scheduling.
Features: job persistence, monitoring, pause/resume/cancel, misfire handling,
coalescing, max instances control, and full lifecycle management.
"""

import asyncio
import functools
import json
import logging
import os
import signal
import sqlite3
import threading
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple, Union

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.jobstores.memory import MemoryJobStore
    from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    from apscheduler.triggers.date import DateTrigger
    from apscheduler.events import (
        EVENT_JOB_ADDED, EVENT_JOB_REMOVED, EVENT_JOB_MODIFIED,
        EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, EVENT_JOB_MISSED,
        EVENT_ALL, JobEvent, JobExecutionEvent,
    )
    HAS_APSCHEDULER = True
except ImportError:
    HAS_APSCHEDULER = False

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

JobFunc = Union[Callable[..., Any], Callable[..., Coroutine[Any, Any, Any]]]


class SchedulerState(Enum):
    """Lifecycle states of the scheduler."""
    CREATED = "created"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


class JobState(Enum):
    """Lifecycle states of individual jobs."""
    PENDING = "pending"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    MISFIRED = "misfired"
    CANCELLED = "cancelled"


class MisfirePolicy(Enum):
    """How to handle misfired jobs."""
    SKIP = "skip"
    RUN_ONCE = "run_once"
    RUN_ALL = "run_all"
    RESCHEDULE = "reschedule"


class CoalescePolicy(Enum):
    """How to coalesce missed runs."""
    NONE = "none"
    LATEST = "latest"
    EARLIEST = "earliest"
    ALL = "all"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class JobResult:
    """Result of a job execution."""
    job_id: str
    job_name: str
    success: bool
    started_at: float
    finished_at: float
    duration: float
    result: Any = None
    error: Optional[str] = None
    traceback: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_name": self.job_name,
            "success": self.success,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration": self.duration,
            "result": str(self.result) if self.result is not None else None,
            "error": self.error,
            "traceback": self.traceback,
            "metadata": self.metadata,
        }


@dataclass
class JobInfo:
    """Public information about a scheduled job."""
    job_id: str
    name: str
    func_name: str
    trigger: str
    trigger_args: Dict[str, Any]
    next_run_time: Optional[float]
    state: JobState
    max_instances: int
    misfire_grace_time: Optional[int]
    coalesce: bool
    created_at: float
    last_run_time: Optional[float] = None
    run_count: int = 0
    error_count: int = 0
    tags: Set[str] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "name": self.name,
            "func_name": self.func_name,
            "trigger": self.trigger,
            "trigger_args": self.trigger_args,
            "next_run_time": self.next_run_time,
            "state": self.state.value,
            "max_instances": self.max_instances,
            "misfire_grace_time": self.misfire_grace_time,
            "coalesce": self.coalesce,
            "created_at": self.created_at,
            "last_run_time": self.last_run_time,
            "run_count": self.run_count,
            "error_count": self.error_count,
            "tags": list(self.tags),
            "metadata": self.metadata,
        }


@dataclass
class SchedulerStats:
    """Aggregate statistics for the scheduler."""
    total_jobs: int = 0
    active_jobs: int = 0
    paused_jobs: int = 0
    total_executions: int = 0
    successful_executions: int = 0
    failed_executions: int = 0
    misfired_executions: int = 0
    avg_execution_time: float = 0.0
    uptime_seconds: float = 0.0
    state: str = "created"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_jobs": self.total_jobs,
            "active_jobs": self.active_jobs,
            "paused_jobs": self.paused_jobs,
            "total_executions": self.total_executions,
            "successful_executions": self.successful_executions,
            "failed_executions": self.failed_executions,
            "misfired_executions": self.misfired_executions,
            "avg_execution_time": self.avg_execution_time,
            "uptime_seconds": self.uptime_seconds,
            "state": self.state,
        }


# ---------------------------------------------------------------------------
# Job Monitor
# ---------------------------------------------------------------------------

class JobMonitor:
    """
    Tracks job execution history, results, and statistics.
    Thread-safe for concurrent access from scheduler event listeners.
    """

    def __init__(self, max_history: int = 10000, db_path: Optional[str] = None):
        self._max_history = max_history
        self._db_path = db_path
        self._lock = threading.Lock()
        self._history: List[JobResult] = []
        self._job_info: Dict[str, JobInfo] = {}
        self._stats = SchedulerStats()
        self._start_time: Optional[float] = None
        self._total_duration = 0.0
        self._listeners: Dict[str, List[Callable]] = defaultdict(list)
        self._init_db()

    # -- persistence -----------------------------------------------------------

    def _init_db(self) -> None:
        if not self._db_path:
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS job_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    job_name TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    started_at REAL NOT NULL,
                    finished_at REAL NOT NULL,
                    duration REAL NOT NULL,
                    result TEXT,
                    error TEXT,
                    traceback TEXT,
                    metadata TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS job_info (
                    job_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    func_name TEXT NOT NULL,
                    trigger TEXT NOT NULL,
                    trigger_args TEXT,
                    state TEXT NOT NULL,
                    max_instances INTEGER DEFAULT 1,
                    coalesce INTEGER DEFAULT 0,
                    created_at REAL NOT NULL,
                    last_run_time REAL,
                    run_count INTEGER DEFAULT 0,
                    error_count INTEGER DEFAULT 0,
                    tags TEXT,
                    metadata TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS scheduler_stats (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    total_executions INTEGER DEFAULT 0,
                    successful_executions INTEGER DEFAULT 0,
                    failed_executions INTEGER DEFAULT 0,
                    misfired_executions INTEGER DEFAULT 0,
                    total_duration REAL DEFAULT 0.0
                )
            """)
            # Bootstrap stats row if missing.
            conn.execute(
                "INSERT OR IGNORE INTO scheduler_stats (id) VALUES (1)"
            )
            conn.commit()
        finally:
            conn.close()

    def _persist_result(self, result: JobResult) -> None:
        if not self._db_path:
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """INSERT INTO job_results
                   (job_id, job_name, success, started_at, finished_at, duration,
                    result, error, traceback, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    result.job_id, result.job_name, int(result.success),
                    result.started_at, result.finished_at, result.duration,
                    str(result.result) if result.result is not None else None,
                    result.error, result.traceback,
                    json.dumps(result.metadata),
                ),
            )
            conn.execute(
                """UPDATE scheduler_stats SET
                   total_executions = total_executions + 1,
                   successful_executions = successful_executions + ?,
                   failed_executions = failed_executions + ?,
                   total_duration = total_duration + ?""",
                (
                    int(result.success), int(not result.success),
                    result.duration,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    # -- listeners -------------------------------------------------------------

    def on(self, event_name: str, callback: Callable) -> None:
        """Register a listener for monitor events (job_executed, job_failed, etc.)."""
        self._listeners[event_name].append(callback)

    def _emit(self, event_name: str, data: Any) -> None:
        for cb in self._listeners.get(event_name, []):
            try:
                cb(data)
            except Exception:
                logger.exception("Monitor listener error for %s", event_name)

    # -- recording -------------------------------------------------------------

    def record_job_added(self, job_info: JobInfo) -> None:
        with self._lock:
            self._job_info[job_info.job_id] = job_info
            self._stats.total_jobs = len(self._job_info)
            self._stats.active_jobs = sum(
                1 for j in self._job_info.values()
                if j.state in (JobState.SCHEDULED, JobState.RUNNING)
            )
            self._persist_job_info(job_info)
            self._emit("job_added", job_info)

    def record_job_executed(self, result: JobResult) -> None:
        with self._lock:
            self._history.append(result)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history:]
            self._stats.total_executions += 1
            self._total_duration += result.duration
            if result.success:
                self._stats.successful_executions += 1
            else:
                self._stats.failed_executions += 1
            if self._stats.total_executions:
                self._stats.avg_execution_time = (
                    self._total_duration / self._stats.total_executions
                )
            info = self._job_info.get(result.job_id)
            if info:
                info.last_run_time = result.finished_at
                info.run_count += 1
                if not result.success:
                    info.error_count += 1
            self._persist_result(result)
            event = "job_executed" if result.success else "job_failed"
            self._emit(event, result)

    def record_job_misfire(self, job_id: str) -> None:
        with self._lock:
            self._stats.misfired_executions += 1
            self._emit("job_misfired", job_id)

    def record_job_state(self, job_id: str, state: JobState) -> None:
        with self._lock:
            info = self._job_info.get(job_id)
            if info:
                info.state = state
            self._stats.paused_jobs = sum(
                1 for j in self._job_info.values()
                if j.state == JobState.PAUSED
            )
            self._stats.active_jobs = sum(
                1 for j in self._job_info.values()
                if j.state in (JobState.SCHEDULED, JobState.RUNNING)
            )

    def _persist_job_info(self, info: JobInfo) -> None:
        if not self._db_path:
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """INSERT OR REPLACE INTO job_info
                   (job_id, name, func_name, trigger, trigger_args, state,
                    max_instances, coalesce, created_at, last_run_time,
                    run_count, error_count, tags, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    info.job_id, info.name, info.func_name, info.trigger,
                    json.dumps(info.trigger_args), info.state.value,
                    info.max_instances, int(info.coalesce), info.created_at,
                    info.last_run_time, info.run_count, info.error_count,
                    json.dumps(list(info.tags)),
                    json.dumps(info.metadata),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    # -- queries ---------------------------------------------------------------

    def get_stats(self) -> SchedulerStats:
        with self._lock:
            if self._start_time:
                self._stats.uptime_seconds = time.time() - self._start_time
            return self._stats

    def get_job_info(self, job_id: str) -> Optional[JobInfo]:
        with self._lock:
            return self._job_info.get(job_id)

    def get_all_jobs(self) -> List[JobInfo]:
        with self._lock:
            return list(self._job_info.values())

    def get_history(
        self, job_id: Optional[str] = None, limit: int = 100
    ) -> List[JobResult]:
        with self._lock:
            results = self._history
            if job_id:
                results = [r for r in results if r.job_id == job_id]
            return results[-limit:]

    def start(self) -> None:
        with self._lock:
            self._start_time = time.time()


# ---------------------------------------------------------------------------
# Job Wrapper
# ---------------------------------------------------------------------------

def _wrap_job(
    func: JobFunc,
    job_id: str,
    monitor: JobMonitor,
    misfire_policy: MisfirePolicy,
    coalesce_policy: CoalescePolicy,
) -> Callable:
    """Wrap a job function with monitoring, error handling, and misfire logic."""

    @functools.wraps(func)
    async def _async_wrapper(*args: Any, **kwargs: Any) -> Any:
        started = time.time()
        result = None
        error = None
        tb = None
        try:
            result = func(*args, **kwargs)
            if asyncio.iscoroutine(result):
                result = await result
        except Exception as exc:
            error = str(exc)
            import traceback as tb_mod
            tb = tb_mod.format_exc()
            raise
        finally:
            finished = time.time()
            job_result = JobResult(
                job_id=job_id,
                job_name=func.__name__,
                success=error is None,
                started_at=started,
                finished_at=finished,
                duration=finished - started,
                result=result,
                error=error,
                traceback=tb,
            )
            monitor.record_job_executed(job_result)
        return result

    @functools.wraps(func)
    def _sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        started = time.time()
        result = None
        error = None
        tb = None
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            error = str(exc)
            import traceback as tb_mod
            tb = tb_mod.format_exc()
            raise
        finally:
            finished = time.time()
            job_result = JobResult(
                job_id=job_id,
                job_name=func.__name__,
                success=error is None,
                started_at=started,
                finished_at=finished,
                duration=finished - started,
                result=result,
                error=error,
                traceback=tb,
            )
            monitor.record_job_executed(job_result)
        return result

    if asyncio.iscoroutinefunction(func):
        return _async_wrapper
    return _sync_wrapper


# ---------------------------------------------------------------------------
# OmegaScheduler
# ---------------------------------------------------------------------------

class OmegaScheduler:
    """
    High-level scheduler built on APScheduler.

    Supports cron, interval, and one-time (date) triggers with full job
    lifecycle management, persistence, monitoring, and misfire handling.
    """

    def __init__(
        self,
        jobstore_url: Optional[str] = None,
        monitor_db_path: Optional[str] = None,
        timezone: str = "UTC",
        max_history: int = 10000,
        coalesce_by_default: bool = True,
        misfire_grace_time: Optional[int] = None,
        max_instances_default: int = 1,
        use_async: bool = True,
        daemon: bool = True,
    ):
        if not HAS_APSCHEDULER:
            raise ImportError(
                "APScheduler is required: pip install apscheduler"
            )

        self._use_async = use_async
        self._timezone = timezone
        self._coalesce_default = coalesce_by_default
        self._misfire_default = misfire_grace_time
        self._max_instances_default = max_instances_default
        self._daemon = daemon

        # Monitor
        self._monitor = JobMonitor(
            max_history=max_history, db_path=monitor_db_path
        )

        # Jobstores
        jobstores: Dict[str, Any] = {"default": MemoryJobStore()}
        if jobstore_url:
            jobstores["persistent"] = SQLAlchemyJobStore(url=jobstore_url)

        # Build scheduler
        if use_async:
            self._scheduler = AsyncIOScheduler(
                jobstores=jobstores,
                timezone=timezone,
            )
        else:
            self._scheduler = BackgroundScheduler(
                jobstores=jobstores,
                timezone=timezone,
                daemon=daemon,
            )

        self._state = SchedulerState.CREATED
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._job_tags: Dict[str, Set[str]] = {}
        self._wrapped_funcs: Dict[str, Callable] = {}
        self._lock = threading.Lock()

        # Wire up APScheduler event listeners
        self._scheduler.add_listener(self._on_job_executed, EVENT_JOB_EXECUTED)
        self._scheduler.add_listener(self._on_job_error, EVENT_JOB_ERROR)
        self._scheduler.add_listener(self._on_job_missed, EVENT_JOB_MISSED)

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        """Start the scheduler."""
        if self._state == SchedulerState.RUNNING:
            logger.warning("Scheduler is already running")
            return
        self._state = SchedulerState.STARTING
        self._monitor.start()
        self._scheduler.start()
        self._state = SchedulerState.RUNNING
        logger.info("OmegaScheduler started")

    def shutdown(self, wait: bool = True) -> None:
        """Shut down the scheduler gracefully."""
        if self._state in (SchedulerState.STOPPED, SchedulerState.STOPPING):
            return
        self._state = SchedulerState.STOPPING
        self._scheduler.shutdown(wait=wait)
        self._state = SchedulerState.STOPPED
        logger.info("OmegaScheduler stopped")

    def pause(self) -> None:
        """Pause the entire scheduler (no jobs will execute)."""
        if self._state != SchedulerState.RUNNING:
            raise RuntimeError("Scheduler is not running")
        self._scheduler.pause()
        self._state = SchedulerState.PAUSED
        logger.info("Scheduler paused")

    def resume(self) -> None:
        """Resume the scheduler after a pause."""
        if self._state != SchedulerState.PAUSED:
            raise RuntimeError("Scheduler is not paused")
        self._scheduler.resume()
        self._state = SchedulerState.RUNNING
        logger.info("Scheduler resumed")

    @property
    def state(self) -> SchedulerState:
        return self._state

    @property
    def monitor(self) -> JobMonitor:
        return self._monitor

    # -- APScheduler event handlers -------------------------------------------

    def _on_job_executed(self, event: "JobExecutionEvent") -> None:
        if event.exception:
            logger.error(
                "Job %s failed: %s", event.job_id, event.exception
            )
        else:
            logger.debug("Job %s executed successfully", event.job_id)

    def _on_job_error(self, event: "JobExecutionEvent") -> None:
        logger.error(
            "Job %s raised an exception: %s", event.job_id, event.exception
        )

    def _on_job_missed(self, event: "JobEvent") -> None:
        self._monitor.record_job_misfire(event.job_id)
        logger.warning("Job %s missed its scheduled run time", event.job_id)

    # -- job registration helpers ----------------------------------------------

    def _resolve_trigger(
        self,
        trigger_type: str,
        **kwargs: Any,
    ) -> Union[CronTrigger, IntervalTrigger, DateTrigger]:
        if trigger_type == "cron":
            return CronTrigger(timezone=self._timezone, **kwargs)
        elif trigger_type == "interval":
            return IntervalTrigger(**kwargs)
        elif trigger_type == "date":
            return DateTrigger(run_date=kwargs.get("run_date"))
        else:
            raise ValueError(f"Unknown trigger type: {trigger_type}")

    def _register_job(
        self,
        job_id: str,
        func: JobFunc,
        trigger_type: str,
        trigger_kwargs: Dict[str, Any],
        name: Optional[str],
        tags: Optional[Set[str]],
        max_instances: Optional[int],
        misfire_grace_time: Optional[int],
        coalesce: Optional[bool],
        replace_existing: bool,
        **job_kwargs: Any,
    ) -> str:
        actual_max = max_instances or self._max_instances_default
        actual_misfire = misfire_grace_time if misfire_grace_time is not None else self._misfire_default
        actual_coalesce = coalesce if coalesce is not None else self._coalesce_default

        wrapped = _wrap_job(
            func,
            job_id,
            self._monitor,
            MisfirePolicy.RUN_ONCE,
            CoalescePolicy.LATEST if actual_coalesce else CoalescePolicy.NONE,
        )
        self._wrapped_funcs[job_id] = wrapped

        trigger = self._resolve_trigger(trigger_type, **trigger_kwargs)

        self._scheduler.add_job(
            wrapped,
            trigger=trigger,
            id=job_id,
            name=name or func.__name__,
            max_instances=actual_max,
            misfire_grace_time=actual_misfire,
            coalesce=actual_coalesce,
            replace_existing=replace_existing,
            **job_kwargs,
        )

        job_info = JobInfo(
            job_id=job_id,
            name=name or func.__name__,
            func_name=func.__name__,
            trigger=trigger_type,
            trigger_args=trigger_kwargs,
            next_run_time=None,
            state=JobState.SCHEDULED,
            max_instances=actual_max,
            misfire_grace_time=actual_misfire,
            coalesce=actual_coalesce,
            created_at=time.time(),
            tags=tags or set(),
        )
        self._monitor.record_job_added(job_info)
        self._job_tags[job_id] = tags or set()

        with self._lock:
            self._jobs[job_id] = {
                "func": func,
                "trigger_type": trigger_type,
                "trigger_kwargs": trigger_kwargs,
                "name": name,
                "tags": tags,
            }

        logger.info("Registered job %s (%s trigger)", job_id, trigger_type)
        return job_id

    # -- cron scheduling -------------------------------------------------------

    def add_cron_job(
        self,
        func: JobFunc,
        job_id: Optional[str] = None,
        name: Optional[str] = None,
        year: Optional[Union[str, int]] = None,
        month: Optional[Union[str, int]] = None,
        day: Optional[Union[str, int]] = None,
        week: Optional[Union[str, int]] = None,
        day_of_week: Optional[Union[str, int]] = None,
        hour: Optional[Union[str, int]] = None,
        minute: Optional[Union[str, int]] = None,
        second: Optional[Union[str, int]] = None,
        tags: Optional[Set[str]] = None,
        max_instances: Optional[int] = None,
        misfire_grace_time: Optional[int] = None,
        coalesce: Optional[bool] = None,
        replace_existing: bool = False,
        **kwargs: Any,
    ) -> str:
        """
        Schedule a job with a cron trigger.

        Args:
            func: Callable to execute.
            job_id: Unique identifier (auto-generated if omitted).
            name: Human-readable name.
            year, month, day, week, day_of_week, hour, minute, second:
                Cron field expressions (strings or ints).
            tags: Set of tags for filtering.
            max_instances: Maximum concurrent instances.
            misfire_grace_time: Seconds after the scheduled time in which the
                job is still allowed to run.
            coalesce: Coalesce missed runs into a single execution.
            replace_existing: Replace an existing job with the same id.
        """
        jid = job_id or f"cron_{func.__name__}_{uuid.uuid4().hex[:8]}"
        cron_kwargs: Dict[str, Any] = {}
        for field_name, val in [
            ("year", year), ("month", month), ("day", day),
            ("week", week), ("day_of_week", day_of_week),
            ("hour", hour), ("minute", minute), ("second", second),
        ]:
            if val is not None:
                cron_kwargs[field_name] = val
        cron_kwargs.update(kwargs)

        return self._register_job(
            job_id=jid,
            func=func,
            trigger_type="cron",
            trigger_kwargs=cron_kwargs,
            name=name,
            tags=tags,
            max_instances=max_instances,
            misfire_grace_time=misfire_grace_time,
            coalesce=coalesce,
            replace_existing=replace_existing,
        )

    # -- interval scheduling ---------------------------------------------------

    def add_interval_job(
        self,
        func: JobFunc,
        job_id: Optional[str] = None,
        name: Optional[str] = None,
        weeks: int = 0,
        days: int = 0,
        hours: int = 0,
        minutes: int = 0,
        seconds: int = 0,
        start_date: Optional[Union[str, datetime]] = None,
        end_date: Optional[Union[str, datetime]] = None,
        tags: Optional[Set[str]] = None,
        max_instances: Optional[int] = None,
        misfire_grace_time: Optional[int] = None,
        coalesce: Optional[bool] = None,
        replace_existing: bool = False,
        jitter: Optional[int] = None,
    ) -> str:
        """
        Schedule a job with an interval trigger.

        Args:
            func: Callable to execute.
            weeks, days, hours, minutes, seconds: Interval components.
            start_date: When the interval scheduling starts.
            end_date: When the interval scheduling ends.
            jitter: Random seconds of jitter to add.
        """
        jid = job_id or f"interval_{func.__name__}_{uuid.uuid4().hex[:8]}"
        interval_kwargs: Dict[str, Any] = {
            "weeks": weeks, "days": days, "hours": hours,
            "minutes": minutes, "seconds": seconds,
        }
        if start_date:
            interval_kwargs["start_date"] = start_date
        if end_date:
            interval_kwargs["end_date"] = end_date
        if jitter is not None:
            interval_kwargs["jitter"] = jitter

        return self._register_job(
            job_id=jid,
            func=func,
            trigger_type="interval",
            trigger_kwargs=interval_kwargs,
            name=name,
            tags=tags,
            max_instances=max_instances,
            misfire_grace_time=misfire_grace_time,
            coalesce=coalesce,
            replace_existing=replace_existing,
        )

    # -- one-time scheduling ---------------------------------------------------

    def add_one_time_job(
        self,
        func: JobFunc,
        run_date: Union[str, datetime],
        job_id: Optional[str] = None,
        name: Optional[str] = None,
        tags: Optional[Set[str]] = None,
        misfire_grace_time: Optional[int] = None,
        replace_existing: bool = False,
        **kwargs: Any,
    ) -> str:
        """
        Schedule a job to run once at a specific time.

        Args:
            func: Callable to execute.
            run_date: When to run (datetime or ISO string).
        """
        jid = job_id or f"once_{func.__name__}_{uuid.uuid4().hex[:8]}"
        return self._register_job(
            job_id=jid,
            func=func,
            trigger_type="date",
            trigger_kwargs={"run_date": run_date, **kwargs},
            name=name,
            tags=tags,
            max_instances=1,
            misfire_grace_time=misfire_grace_time,
            coalesce=False,
            replace_existing=replace_existing,
        )

    # -- job lifecycle management ----------------------------------------------

    def pause_job(self, job_id: str) -> bool:
        """Pause a specific job."""
        try:
            self._scheduler.pause_job(job_id)
            self._monitor.record_job_state(job_id, JobState.PAUSED)
            logger.info("Paused job %s", job_id)
            return True
        except Exception as exc:
            logger.error("Failed to pause job %s: %s", job_id, exc)
            return False

    def resume_job(self, job_id: str) -> bool:
        """Resume a paused job."""
        try:
            self._scheduler.resume_job(job_id)
            self._monitor.record_job_state(job_id, JobState.SCHEDULED)
            logger.info("Resumed job %s", job_id)
            return True
        except Exception as exc:
            logger.error("Failed to resume job %s: %s", job_id, exc)
            return False

    def cancel_job(self, job_id: str) -> bool:
        """Remove/cancel a job permanently."""
        try:
            self._scheduler.remove_job(job_id)
            self._monitor.record_job_state(job_id, JobState.CANCELLED)
            self._wrapped_funcs.pop(job_id, None)
            with self._lock:
                self._jobs.pop(job_id, None)
                self._job_tags.pop(job_id, None)
            logger.info("Cancelled job %s", job_id)
            return True
        except Exception as exc:
            logger.error("Failed to cancel job %s: %s", job_id, exc)
            return False

    def modify_job(self, job_id: str, **kwargs: Any) -> bool:
        """Modify a job's runtime parameters (e.g., max_instances, next_run_time)."""
        try:
            self._scheduler.modify_job(job_id, **kwargs)
            logger.info("Modified job %s: %s", job_id, kwargs)
            return True
        except Exception as exc:
            logger.error("Failed to modify job %s: %s", job_id, exc)
            return False

    def reschedule_job(
        self,
        job_id: str,
        trigger_type: str = "cron",
        **trigger_kwargs: Any,
    ) -> bool:
        """Change the trigger for an existing job."""
        try:
            trigger = self._resolve_trigger(trigger_type, **trigger_kwargs)
            self._scheduler.reschedule_job(job_id, trigger=trigger)
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["trigger_type"] = trigger_type
                    self._jobs[job_id]["trigger_kwargs"] = trigger_kwargs
            logger.info("Rescheduled job %s with %s trigger", job_id, trigger_type)
            return True
        except Exception as exc:
            logger.error("Failed to reschedule job %s: %s", job_id, exc)
            return False

    def run_job_now(self, job_id: str) -> bool:
        """Trigger immediate execution of a job."""
        try:
            self._scheduler.modify_job(job_id, next_run_time=datetime.now())
            logger.info("Triggered immediate run for job %s", job_id)
            return True
        except Exception as exc:
            logger.error("Failed to run job %s now: %s", job_id, exc)
            return False

    # -- querying --------------------------------------------------------------

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get details of a scheduled job."""
        ap_job = self._scheduler.get_job(job_id)
        if not ap_job:
            return None
        info = self._monitor.get_job_info(job_id)
        data = {
            "job_id": ap_job.id,
            "name": ap_job.name,
            "next_run_time": (
                ap_job.next_run_time.timestamp()
                if ap_job.next_run_time else None
            ),
            "trigger": str(ap_job.trigger),
        }
        if info:
            data.update(info.to_dict())
        return data

    def get_jobs(self, tag: Optional[str] = None) -> List[Dict[str, Any]]:
        """List all scheduled jobs, optionally filtered by tag."""
        jobs = []
        for ap_job in self._scheduler.get_jobs():
            if tag and tag not in self._job_tags.get(ap_job.id, set()):
                continue
            jobs.append(self.get_job(ap_job.id))
        return jobs

    def get_stats(self) -> SchedulerStats:
        """Get aggregate scheduler statistics."""
        stats = self._monitor.get_stats()
        stats.state = self._state.value
        stats.total_jobs = len(self._scheduler.get_jobs())
        return stats

    def get_history(
        self, job_id: Optional[str] = None, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get job execution history."""
        return [
            r.to_dict()
            for r in self._monitor.get_history(job_id=job_id, limit=limit)
        ]

    # -- decorator convenience -------------------------------------------------

    def cron(
        self,
        job_id: Optional[str] = None,
        name: Optional[str] = None,
        tags: Optional[Set[str]] = None,
        max_instances: Optional[int] = None,
        misfire_grace_time: Optional[int] = None,
        coalesce: Optional[bool] = None,
        **cron_kwargs: Any,
    ) -> Callable:
        """
        Decorator to register a function as a cron job.

        Usage::

            @scheduler.cron(hour="*/2", minute="30", tags={"monitoring"})
            async def periodic_check():
                ...
        """
        def decorator(func: JobFunc) -> JobFunc:
            self.add_cron_job(
                func,
                job_id=job_id,
                name=name,
                tags=tags,
                max_instances=max_instances,
                misfire_grace_time=misfire_grace_time,
                coalesce=coalesce,
                **cron_kwargs,
            )
            return func
        return decorator

    def interval(
        self,
        job_id: Optional[str] = None,
        name: Optional[str] = None,
        tags: Optional[Set[str]] = None,
        max_instances: Optional[int] = None,
        misfire_grace_time: Optional[int] = None,
        coalesce: Optional[bool] = None,
        jitter: Optional[int] = None,
        **interval_kwargs: Any,
    ) -> Callable:
        """
        Decorator to register a function as an interval job.

        Usage::

            @scheduler.interval(minutes=5, jitter=30)
            async def heartbeat():
                ...
        """
        def decorator(func: JobFunc) -> JobFunc:
            self.add_interval_job(
                func,
                job_id=job_id,
                name=name,
                tags=tags,
                max_instances=max_instances,
                misfire_grace_time=misfire_grace_time,
                coalesce=coalesce,
                jitter=jitter,
                **interval_kwargs,
            )
            return func
        return decorator

    def once(
        self,
        run_date: Union[str, datetime],
        job_id: Optional[str] = None,
        name: Optional[str] = None,
        tags: Optional[Set[str]] = None,
        misfire_grace_time: Optional[int] = None,
    ) -> Callable:
        """
        Decorator to register a function as a one-time job.

        Usage::

            @scheduler.once(run_date="2026-06-01T00:00:00")
            async def midnight_task():
                ...
        """
        def decorator(func: JobFunc) -> JobFunc:
            self.add_one_time_job(
                func,
                run_date=run_date,
                job_id=job_id,
                name=name,
                tags=tags,
                misfire_grace_time=misfire_grace_time,
            )
            return func
        return decorator

    # -- bulk operations -------------------------------------------------------

    def pause_by_tag(self, tag: str) -> int:
        """Pause all jobs that have the given tag. Returns count paused."""
        count = 0
        for jid, tags in self._job_tags.items():
            if tag in tags:
                if self.pause_job(jid):
                    count += 1
        return count

    def resume_by_tag(self, tag: str) -> int:
        """Resume all paused jobs that have the given tag."""
        count = 0
        for jid, tags in self._job_tags.items():
            if tag in tags:
                if self.resume_job(jid):
                    count += 1
        return count

    def cancel_by_tag(self, tag: str) -> int:
        """Cancel all jobs that have the given tag."""
        count = 0
        to_cancel = [
            jid for jid, tags in self._job_tags.items() if tag in tags
        ]
        for jid in to_cancel:
            if self.cancel_job(jid):
                count += 1
        return count

    def remove_all_jobs(self) -> None:
        """Remove every scheduled job."""
        self._scheduler.remove_all_jobs()
        with self._lock:
            self._jobs.clear()
            self._job_tags.clear()
            self._wrapped_funcs.clear()
        logger.info("All jobs removed")

    # -- context manager -------------------------------------------------------

    def __enter__(self) -> "OmegaScheduler":
        self.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.shutdown()

    async def __aenter__(self) -> "OmegaScheduler":
        self.start()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.shutdown()


# ---------------------------------------------------------------------------
# Convenience factory
# ---------------------------------------------------------------------------

def create_scheduler(
    jobstore_url: Optional[str] = None,
    monitor_db_path: Optional[str] = None,
    timezone: str = "UTC",
    use_async: bool = True,
    **kwargs: Any,
) -> OmegaScheduler:
    """
    Factory function that creates and returns an OmegaScheduler instance.

    Args:
        jobstore_url: SQLAlchemy connection URL for persistent job storage.
        monitor_db_path: Path to SQLite database for job monitoring/history.
        timezone: IANA timezone string.
        use_async: Use AsyncIOScheduler (True) or BackgroundScheduler (False).
    """
    return OmegaScheduler(
        jobstore_url=jobstore_url,
        monitor_db_path=monitor_db_path,
        timezone=timezone,
        use_async=use_async,
        **kwargs,
    )
