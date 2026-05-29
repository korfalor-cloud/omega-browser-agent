"""
Job Store - Pluggable backends for job persistence and history.

Provides SQLite, Redis, and MongoDB stores with a common interface,
job serialization, execution history tracking, and result storage.
"""

import asyncio
import json
import logging
import os
import pickle
import sqlite3
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import (
    Any, Callable, Coroutine, Dict, Generic, Iterator, List,
    Optional, Sequence, Set, Tuple, TypeVar, Union,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

T = TypeVar("T")


class StoreBackend(Enum):
    """Supported store backends."""
    SQLITE = "sqlite"
    REDIS = "redis"
    MONGODB = "mongodb"
    MEMORY = "memory"


class SerializationFormat(Enum):
    """Supported serialization formats."""
    JSON = "json"
    PICKLE = "pickle"
    MSGPACK = "msgpack"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class StoredJob:
    """Serialized representation of a job for storage."""
    job_id: str
    name: str
    func_ref: str
    trigger_type: str
    trigger_args: Dict[str, Any]
    kwargs: Dict[str, Any]
    state: str = "scheduled"
    max_instances: int = 1
    misfire_grace_time: Optional[int] = None
    coalesce: bool = True
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    next_run_time: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "name": self.name,
            "func_ref": self.func_ref,
            "trigger_type": self.trigger_type,
            "trigger_args": self.trigger_args,
            "kwargs": self.kwargs,
            "state": self.state,
            "max_instances": self.max_instances,
            "misfire_grace_time": self.misfire_grace_time,
            "coalesce": self.coalesce,
            "tags": self.tags,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "next_run_time": self.next_run_time,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StoredJob":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class JobExecutionRecord:
    """Record of a single job execution."""
    record_id: str
    job_id: str
    job_name: str
    success: bool
    started_at: float
    finished_at: float
    duration: float
    result: Any = None
    error: Optional[str] = None
    traceback: Optional[str] = None
    trigger: str = ""
    instance_id: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "job_id": self.job_id,
            "job_name": self.job_name,
            "success": self.success,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration": self.duration,
            "result": str(self.result) if self.result is not None else None,
            "error": self.error,
            "traceback": self.traceback,
            "trigger": self.trigger,
            "instance_id": self.instance_id,
            "metadata": self.metadata,
        }


@dataclass
class JobResultRecord:
    """Persistent storage of a job's return value."""
    job_id: str
    result: Any
    stored_at: float = field(default_factory=time.time)
    ttl: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------

class JobSerializer:
    """Handles serialization/deserialization of job data."""

    def __init__(self, fmt: SerializationFormat = SerializationFormat.JSON):
        self._fmt = fmt

    def serialize(self, data: Any) -> bytes:
        if self._fmt == SerializationFormat.JSON:
            return json.dumps(data, default=str).encode("utf-8")
        elif self._fmt == SerializationFormat.PICKLE:
            return pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL)
        elif self._fmt == SerializationFormat.MSGPACK:
            try:
                import msgpack
                return msgpack.packb(data, default=str)
            except ImportError:
                logger.warning("msgpack not available, falling back to JSON")
                return json.dumps(data, default=str).encode("utf-8")
        raise ValueError(f"Unsupported format: {self._fmt}")

    def deserialize(self, raw: bytes) -> Any:
        if self._fmt == SerializationFormat.JSON:
            return json.loads(raw.decode("utf-8"))
        elif self._fmt == SerializationFormat.PICKLE:
            return pickle.loads(raw)
        elif self._fmt == SerializationFormat.MSGPACK:
            try:
                import msgpack
                return msgpack.unpackb(raw, raw=False)
            except ImportError:
                return json.loads(raw.decode("utf-8"))
        raise ValueError(f"Unsupported format: {self._fmt}")

    @staticmethod
    def func_to_ref(func: Callable) -> str:
        """Convert a function to a dotted reference string."""
        module = func.__module__
        qualname = func.__qualname__
        return f"{module}.{qualname}"

    @staticmethod
    def ref_to_func(ref: str) -> Callable:
        """Resolve a dotted reference string back to a function."""
        parts = ref.rsplit(".", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid function reference: {ref}")
        module_path, func_name = parts
        import importlib
        module = importlib.import_module(module_path)
        return getattr(module, func_name)


# ---------------------------------------------------------------------------
# Abstract Base Store
# ---------------------------------------------------------------------------

class BaseJobStore(ABC):
    """
    Abstract base class for all job stores.

    Every concrete backend must implement these methods to be plugged into
    the OmegaScheduler.
    """

    def __init__(self, serializer: Optional[JobSerializer] = None):
        self._serializer = serializer or JobSerializer()

    # -- job CRUD --------------------------------------------------------------

    @abstractmethod
    def add_job(self, job: StoredJob) -> None:
        """Persist a new job definition."""

    @abstractmethod
    def update_job(self, job: StoredJob) -> None:
        """Update an existing job definition."""

    @abstractmethod
    def get_job(self, job_id: str) -> Optional[StoredJob]:
        """Retrieve a job by its id."""

    @abstractmethod
    def list_jobs(
        self,
        state: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> List[StoredJob]:
        """List all stored jobs with optional filters."""

    @abstractmethod
    def remove_job(self, job_id: str) -> bool:
        """Delete a job definition. Returns True if found and removed."""

    def count_jobs(self, state: Optional[str] = None) -> int:
        """Count stored jobs, optionally filtered by state."""
        return len(self.list_jobs(state=state))

    # -- execution history -----------------------------------------------------

    @abstractmethod
    def add_execution(self, record: JobExecutionRecord) -> None:
        """Store an execution record."""

    @abstractmethod
    def get_executions(
        self,
        job_id: Optional[str] = None,
        limit: int = 100,
        success_only: Optional[bool] = None,
    ) -> List[JobExecutionRecord]:
        """Retrieve execution records with optional filters."""

    @abstractmethod
    def purge_executions(self, before: float) -> int:
        """Delete execution records older than the given timestamp. Returns count."""

    # -- result storage --------------------------------------------------------

    @abstractmethod
    def store_result(self, record: JobResultRecord) -> None:
        """Store a job result."""

    @abstractmethod
    def get_result(self, job_id: str) -> Optional[JobResultRecord]:
        """Retrieve the latest result for a job."""

    @abstractmethod
    def remove_result(self, job_id: str) -> bool:
        """Remove the stored result for a job."""

    # -- lifecycle hooks -------------------------------------------------------

    def start(self) -> None:
        """Called when the store is connected to a scheduler."""

    def stop(self) -> None:
        """Called when the scheduler shuts down."""

    def cleanup(self) -> None:
        """Remove expired data (TTL-based results, old executions, etc.)."""


# ---------------------------------------------------------------------------
# Memory Store (no persistence)
# ---------------------------------------------------------------------------

class MemoryJobStore(BaseJobStore):
    """In-memory job store. Data is lost when the process exits."""

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self._jobs: Dict[str, StoredJob] = {}
        self._executions: List[JobExecutionRecord] = []
        self._results: Dict[str, JobResultRecord] = {}
        self._lock = threading.Lock()

    def add_job(self, job: StoredJob) -> None:
        with self._lock:
            self._jobs[job.job_id] = job

    def update_job(self, job: StoredJob) -> None:
        with self._lock:
            self._jobs[job.job_id] = job

    def get_job(self, job_id: str) -> Optional[StoredJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(
        self,
        state: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> List[StoredJob]:
        with self._lock:
            jobs = list(self._jobs.values())
        if state:
            jobs = [j for j in jobs if j.state == state]
        if tag:
            jobs = [j for j in jobs if tag in j.tags]
        return jobs

    def remove_job(self, job_id: str) -> bool:
        with self._lock:
            return self._jobs.pop(job_id, None) is not None

    def add_execution(self, record: JobExecutionRecord) -> None:
        with self._lock:
            self._executions.append(record)

    def get_executions(
        self,
        job_id: Optional[str] = None,
        limit: int = 100,
        success_only: Optional[bool] = None,
    ) -> List[JobExecutionRecord]:
        with self._lock:
            records = list(self._executions)
        if job_id:
            records = [r for r in records if r.job_id == job_id]
        if success_only is not None:
            records = [r for r in records if r.success == success_only]
        return records[-limit:]

    def purge_executions(self, before: float) -> int:
        with self._lock:
            before_count = len(self._executions)
            self._executions = [
                r for r in self._executions if r.finished_at >= before
            ]
            return before_count - len(self._executions)

    def store_result(self, record: JobResultRecord) -> None:
        with self._lock:
            self._results[record.job_id] = record

    def get_result(self, job_id: str) -> Optional[JobResultRecord]:
        with self._lock:
            record = self._results.get(job_id)
            if record and record.ttl and time.time() > record.stored_at + record.ttl:
                del self._results[job_id]
                return None
            return record

    def remove_result(self, job_id: str) -> bool:
        with self._lock:
            return self._results.pop(job_id, None) is not None

    def cleanup(self) -> None:
        now = time.time()
        with self._lock:
            expired = [
                jid for jid, r in self._results.items()
                if r.ttl and now > r.stored_at + r.ttl
            ]
            for jid in expired:
                del self._results[jid]


# ---------------------------------------------------------------------------
# SQLite Store
# ---------------------------------------------------------------------------

class SQLiteJobStore(BaseJobStore):
    """
    SQLite-backed job store with full persistence.

    All job definitions, execution history, and results are stored in a
    single SQLite database file. Thread-safe with serialized writes.
    """

    def __init__(
        self,
        db_path: str = "omega_jobs.db",
        serializer: Optional[JobSerializer] = None,
        **kwargs: Any,
    ):
        super().__init__(serializer=serializer, **kwargs)
        self._db_path = db_path
        self._local = threading.local()
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self._db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return conn

    def _init_db(self) -> None:
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                func_ref TEXT NOT NULL,
                trigger_type TEXT NOT NULL,
                trigger_args TEXT NOT NULL DEFAULT '{}',
                kwargs TEXT NOT NULL DEFAULT '{}',
                state TEXT NOT NULL DEFAULT 'scheduled',
                max_instances INTEGER NOT NULL DEFAULT 1,
                misfire_grace_time INTEGER,
                coalesce INTEGER NOT NULL DEFAULT 1,
                tags TEXT NOT NULL DEFAULT '[]',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                next_run_time REAL
            );

            CREATE TABLE IF NOT EXISTS executions (
                record_id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                job_name TEXT NOT NULL,
                success INTEGER NOT NULL,
                started_at REAL NOT NULL,
                finished_at REAL NOT NULL,
                duration REAL NOT NULL,
                result TEXT,
                error TEXT,
                traceback TEXT,
                trigger TEXT DEFAULT '',
                instance_id TEXT DEFAULT '',
                metadata TEXT DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS results (
                job_id TEXT PRIMARY KEY,
                result BLOB,
                stored_at REAL NOT NULL,
                ttl REAL,
                metadata TEXT DEFAULT '{}'
            );

            CREATE INDEX IF NOT EXISTS idx_executions_job_id
                ON executions(job_id);
            CREATE INDEX IF NOT EXISTS idx_executions_finished_at
                ON executions(finished_at);
            CREATE INDEX IF NOT EXISTS idx_jobs_state
                ON jobs(state);
            CREATE INDEX IF NOT EXISTS idx_jobs_next_run
                ON jobs(next_run_time);
        """)
        conn.commit()

    # -- job CRUD --------------------------------------------------------------

    def add_job(self, job: StoredJob) -> None:
        conn = self._get_conn()
        conn.execute(
            """INSERT INTO jobs
               (job_id, name, func_ref, trigger_type, trigger_args, kwargs,
                state, max_instances, misfire_grace_time, coalesce, tags,
                metadata, created_at, updated_at, next_run_time)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job.job_id, job.name, job.func_ref,
                job.trigger_type, json.dumps(job.trigger_args),
                json.dumps(job.kwargs), job.state, job.max_instances,
                job.misfire_grace_time, int(job.coalesce),
                json.dumps(job.tags), json.dumps(job.metadata),
                job.created_at, job.updated_at, job.next_run_time,
            ),
        )
        conn.commit()

    def update_job(self, job: StoredJob) -> None:
        conn = self._get_conn()
        conn.execute(
            """UPDATE jobs SET
               name=?, func_ref=?, trigger_type=?, trigger_args=?,
               kwargs=?, state=?, max_instances=?, misfire_grace_time=?,
               coalesce=?, tags=?, metadata=?, updated_at=?, next_run_time=?
               WHERE job_id=?""",
            (
                job.name, job.func_ref, job.trigger_type,
                json.dumps(job.trigger_args), json.dumps(job.kwargs),
                job.state, job.max_instances, job.misfire_grace_time,
                int(job.coalesce), json.dumps(job.tags),
                json.dumps(job.metadata), time.time(),
                job.next_run_time, job.job_id,
            ),
        )
        conn.commit()

    def get_job(self, job_id: str) -> Optional[StoredJob]:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM jobs WHERE job_id=?", (job_id,)
        ).fetchone()
        if not row:
            return None
        return self._row_to_job(row)

    def list_jobs(
        self,
        state: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> List[StoredJob]:
        conn = self._get_conn()
        query = "SELECT * FROM jobs WHERE 1=1"
        params: List[Any] = []
        if state:
            query += " AND state=?"
            params.append(state)
        rows = conn.execute(query, params).fetchall()
        jobs = [self._row_to_job(r) for r in rows]
        if tag:
            jobs = [j for j in jobs if tag in j.tags]
        return jobs

    def remove_job(self, job_id: str) -> bool:
        conn = self._get_conn()
        cursor = conn.execute("DELETE FROM jobs WHERE job_id=?", (job_id,))
        conn.commit()
        return cursor.rowcount > 0

    def _row_to_job(self, row: sqlite3.Row) -> StoredJob:
        return StoredJob(
            job_id=row["job_id"],
            name=row["name"],
            func_ref=row["func_ref"],
            trigger_type=row["trigger_type"],
            trigger_args=json.loads(row["trigger_args"]),
            kwargs=json.loads(row["kwargs"]),
            state=row["state"],
            max_instances=row["max_instances"],
            misfire_grace_time=row["misfire_grace_time"],
            coalesce=bool(row["coalesce"]),
            tags=json.loads(row["tags"]),
            metadata=json.loads(row["metadata"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            next_run_time=row["next_run_time"],
        )

    # -- execution history -----------------------------------------------------

    def add_execution(self, record: JobExecutionRecord) -> None:
        conn = self._get_conn()
        conn.execute(
            """INSERT INTO executions
               (record_id, job_id, job_name, success, started_at,
                finished_at, duration, result, error, traceback,
                trigger, instance_id, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                record.record_id, record.job_id, record.job_name,
                int(record.success), record.started_at, record.finished_at,
                record.duration,
                json.dumps(record.result, default=str) if record.result is not None else None,
                record.error, record.traceback,
                record.trigger, record.instance_id,
                json.dumps(record.metadata),
            ),
        )
        conn.commit()

    def get_executions(
        self,
        job_id: Optional[str] = None,
        limit: int = 100,
        success_only: Optional[bool] = None,
    ) -> List[JobExecutionRecord]:
        conn = self._get_conn()
        query = "SELECT * FROM executions"
        params: List[Any] = []
        wheres: List[str] = []
        if job_id:
            wheres.append("job_id=?")
            params.append(job_id)
        if success_only is not None:
            wheres.append("success=?")
            params.append(int(success_only))
        if wheres:
            query += " WHERE " + " AND ".join(wheres)
        query += " ORDER BY finished_at DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        return [self._row_to_execution(r) for r in reversed(rows)]

    def purge_executions(self, before: float) -> int:
        conn = self._get_conn()
        cursor = conn.execute(
            "DELETE FROM executions WHERE finished_at < ?", (before,)
        )
        conn.commit()
        return cursor.rowcount

    def _row_to_execution(self, row: sqlite3.Row) -> JobExecutionRecord:
        result = None
        if row["result"] is not None:
            try:
                result = json.loads(row["result"])
            except (json.JSONDecodeError, TypeError):
                result = row["result"]
        return JobExecutionRecord(
            record_id=row["record_id"],
            job_id=row["job_id"],
            job_name=row["job_name"],
            success=bool(row["success"]),
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            duration=row["duration"],
            result=result,
            error=row["error"],
            traceback=row["traceback"],
            trigger=row["trigger"],
            instance_id=row["instance_id"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    # -- result storage --------------------------------------------------------

    def store_result(self, record: JobResultRecord) -> None:
        conn = self._get_conn()
        raw = self._serializer.serialize(record.result)
        conn.execute(
            """INSERT OR REPLACE INTO results
               (job_id, result, stored_at, ttl, metadata)
               VALUES (?, ?, ?, ?, ?)""",
            (
                record.job_id, raw, record.stored_at,
                record.ttl, json.dumps(record.metadata),
            ),
        )
        conn.commit()

    def get_result(self, job_id: str) -> Optional[JobResultRecord]:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM results WHERE job_id=?", (job_id,)
        ).fetchone()
        if not row:
            return None
        ttl = row["ttl"]
        if ttl and time.time() > row["stored_at"] + ttl:
            conn.execute("DELETE FROM results WHERE job_id=?", (job_id,))
            conn.commit()
            return None
        result = self._serializer.deserialize(row["result"])
        return JobResultRecord(
            job_id=job_id,
            result=result,
            stored_at=row["stored_at"],
            ttl=ttl,
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    def remove_result(self, job_id: str) -> bool:
        conn = self._get_conn()
        cursor = conn.execute("DELETE FROM results WHERE job_id=?", (job_id,))
        conn.commit()
        return cursor.rowcount > 0

    # -- lifecycle -------------------------------------------------------------

    def cleanup(self) -> None:
        """Remove expired results."""
        now = time.time()
        conn = self._get_conn()
        conn.execute(
            "DELETE FROM results WHERE ttl IS NOT NULL AND stored_at + ttl < ?",
            (now,),
        )
        conn.commit()

    def stop(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn:
            conn.close()
            self._local.conn = None


# ---------------------------------------------------------------------------
# Redis Store
# ---------------------------------------------------------------------------

class RedisJobStore(BaseJobStore):
    """
    Redis-backed job store for high-throughput environments.

    Requires the ``redis`` Python package. Uses hash maps for job definitions,
    sorted sets for execution history (scored by timestamp), and simple
    key-value for results with optional TTL.

    Key scheme::

        omega:jobs              -> Hash {job_id: serialized_job}
        omega:executions        -> Sorted Set {record_id: timestamp}
        omega:exec:{record_id}  -> String (serialized execution record)
        omega:result:{job_id}   -> String (serialized result, with EX/TTL)
        omega:jobs:by_state:{s} -> Set {job_id, ...}
        omega:jobs:by_tag:{t}   -> Set {job_id, ...}
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        prefix: str = "omega",
        serializer: Optional[JobSerializer] = None,
        **kwargs: Any,
    ):
        super().__init__(serializer=serializer, **kwargs)
        self._prefix = prefix
        self._redis_url = redis_url
        self._redis = None

    def _get_redis(self):  # type: ignore[no-untyped-def]
        if self._redis is None:
            try:
                import redis
                self._redis = redis.Redis.from_url(
                    self._redis_url, decode_responses=False
                )
            except ImportError:
                raise ImportError(
                    "redis package is required: pip install redis"
                )
        return self._redis

    def _key(self, *parts: str) -> str:
        return ":".join([self._prefix] + list(parts))

    # -- job CRUD --------------------------------------------------------------

    def add_job(self, job: StoredJob) -> None:
        r = self._get_redis()
        pipe = r.pipeline()
        data = self._serializer.serialize(job.to_dict())
        pipe.hset(self._key("jobs"), job.job_id, data)
        pipe.sadd(self._key("jobs", "by_state", job.state), job.job_id)
        for tag in job.tags:
            pipe.sadd(self._key("jobs", "by_tag", tag), job.job_id)
        pipe.execute()

    def update_job(self, job: StoredJob) -> None:
        old = self.get_job(job.job_id)
        r = self._get_redis()
        pipe = r.pipeline()
        data = self._serializer.serialize(job.to_dict())
        pipe.hset(self._key("jobs"), job.job_id, data)
        if old:
            pipe.srem(self._key("jobs", "by_state", old.state), job.job_id)
            for tag in old.tags:
                pipe.srem(self._key("jobs", "by_tag", tag), job.job_id)
        pipe.sadd(self._key("jobs", "by_state", job.state), job.job_id)
        for tag in job.tags:
            pipe.sadd(self._key("jobs", "by_tag", tag), job.job_id)
        pipe.execute()

    def get_job(self, job_id: str) -> Optional[StoredJob]:
        r = self._get_redis()
        raw = r.hget(self._key("jobs"), job_id)
        if not raw:
            return None
        return StoredJob.from_dict(self._serializer.deserialize(raw))

    def list_jobs(
        self,
        state: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> List[StoredJob]:
        r = self._get_redis()
        if state:
            job_ids = r.smembers(self._key("jobs", "by_state", state))
            job_ids = [jid.decode() if isinstance(jid, bytes) else jid for jid in job_ids]
        elif tag:
            job_ids = r.smembers(self._key("jobs", "by_tag", tag))
            job_ids = [jid.decode() if isinstance(jid, bytes) else jid for jid in job_ids]
        else:
            all_data = r.hgetall(self._key("jobs"))
            return [
                StoredJob.from_dict(self._serializer.deserialize(v))
                for v in all_data.values()
            ]
        jobs = []
        for jid in job_ids:
            job = self.get_job(jid)
            if job:
                if not tag or tag in job.tags:
                    jobs.append(job)
        return jobs

    def remove_job(self, job_id: str) -> bool:
        old = self.get_job(job_id)
        if not old:
            return False
        r = self._get_redis()
        pipe = r.pipeline()
        pipe.hdel(self._key("jobs"), job_id)
        pipe.srem(self._key("jobs", "by_state", old.state), job_id)
        for tag in old.tags:
            pipe.srem(self._key("jobs", "by_tag", tag), job_id)
        pipe.execute()
        return True

    # -- execution history -----------------------------------------------------

    def add_execution(self, record: JobExecutionRecord) -> None:
        r = self._get_redis()
        data = self._serializer.serialize(record.to_dict())
        pipe = r.pipeline()
        pipe.set(self._key("exec", record.record_id), data)
        pipe.zadd(
            self._key("executions"),
            {record.record_id.encode(): record.finished_at},
        )
        pipe.execute()

    def get_executions(
        self,
        job_id: Optional[str] = None,
        limit: int = 100,
        success_only: Optional[bool] = None,
    ) -> List[JobExecutionRecord]:
        r = self._get_redis()
        record_ids = r.zrevrange(self._key("executions"), 0, limit - 1)
        records = []
        for rid in record_ids:
            rid_str = rid.decode() if isinstance(rid, bytes) else rid
            raw = r.get(self._key("exec", rid_str))
            if not raw:
                continue
            data = self._serializer.deserialize(raw)
            rec = JobExecutionRecord(**{
                k: v for k, v in data.items()
                if k in JobExecutionRecord.__dataclass_fields__
            })
            if job_id and rec.job_id != job_id:
                continue
            if success_only is not None and rec.success != success_only:
                continue
            records.append(rec)
        return records[:limit]

    def purge_executions(self, before: float) -> int:
        r = self._get_redis()
        to_remove = r.zrangebyscore(self._key("executions"), "-inf", before)
        if not to_remove:
            return 0
        pipe = r.pipeline()
        for rid in to_remove:
            rid_str = rid.decode() if isinstance(rid, bytes) else rid
            pipe.delete(self._key("exec", rid_str))
        pipe.zremrangebyscore(self._key("executions"), "-inf", before)
        pipe.execute()
        return len(to_remove)

    # -- result storage --------------------------------------------------------

    def store_result(self, record: JobResultRecord) -> None:
        r = self._get_redis()
        data = self._serializer.serialize(
            {"result": record.result, "metadata": record.metadata,
             "stored_at": record.stored_at}
        )
        key = self._key("result", record.job_id)
        if record.ttl:
            r.set(key, data, ex=int(record.ttl))
        else:
            r.set(key, data)

    def get_result(self, job_id: str) -> Optional[JobResultRecord]:
        r = self._get_redis()
        raw = r.get(self._key("result", job_id))
        if not raw:
            return None
        data = self._serializer.deserialize(raw)
        return JobResultRecord(
            job_id=job_id,
            result=data.get("result"),
            stored_at=data.get("stored_at", time.time()),
            metadata=data.get("metadata", {}),
        )

    def remove_result(self, job_id: str) -> bool:
        r = self._get_redis()
        return bool(r.delete(self._key("result", job_id)))

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        self._get_redis()
        logger.info("Redis job store connected to %s", self._redis_url)

    def stop(self) -> None:
        if self._redis:
            self._redis.close()
            self._redis = None


# ---------------------------------------------------------------------------
# MongoDB Store
# ---------------------------------------------------------------------------

class MongoDBJobStore(BaseJobStore):
    """
    MongoDB-backed job store for document-oriented persistence.

    Requires ``pymongo``. Uses three collections:
      - ``jobs``: job definitions
      - ``executions``: execution history
      - ``results``: stored results
    """

    def __init__(
        self,
        mongo_uri: str = "mongodb://localhost:27017",
        database: str = "omega_scheduler",
        serializer: Optional[JobSerializer] = None,
        **kwargs: Any,
    ):
        super().__init__(serializer=serializer, **kwargs)
        self._mongo_uri = mongo_uri
        self._database = database
        self._client = None
        self._db = None

    def _get_db(self):  # type: ignore[no-untyped-def]
        if self._db is None:
            try:
                from pymongo import MongoClient
            except ImportError:
                raise ImportError(
                    "pymongo is required: pip install pymongo"
                )
            self._client = MongoClient(self._mongo_uri)
            self._db = self._client[self._database]
        return self._db

    @property
    def _jobs_col(self):  # type: ignore[no-untyped-def]
        return self._get_db()["jobs"]

    @property
    def _exec_col(self):  # type: ignore[no-untyped-def]
        return self._get_db()["executions"]

    @property
    def _results_col(self):  # type: ignore[no-untyped-def]
        return self._get_db()["results"]

    # -- job CRUD --------------------------------------------------------------

    def add_job(self, job: StoredJob) -> None:
        self._jobs_col.insert_one(job.to_dict())

    def update_job(self, job: StoredJob) -> None:
        doc = job.to_dict()
        doc["updated_at"] = time.time()
        self._jobs_col.replace_one({"job_id": job.job_id}, doc, upsert=True)

    def get_job(self, job_id: str) -> Optional[StoredJob]:
        doc = self._jobs_col.find_one({"job_id": job_id})
        if not doc:
            return None
        doc.pop("_id", None)
        return StoredJob.from_dict(doc)

    def list_jobs(
        self,
        state: Optional[str] = None,
        tag: Optional[str] = None,
    ) -> List[StoredJob]:
        query: Dict[str, Any] = {}
        if state:
            query["state"] = state
        if tag:
            query["tags"] = tag
        docs = self._jobs_col.find(query)
        jobs = []
        for doc in docs:
            doc.pop("_id", None)
            jobs.append(StoredJob.from_dict(doc))
        return jobs

    def remove_job(self, job_id: str) -> bool:
        result = self._jobs_col.delete_one({"job_id": job_id})
        return result.deleted_count > 0

    def count_jobs(self, state: Optional[str] = None) -> int:
        query: Dict[str, Any] = {}
        if state:
            query["state"] = state
        return self._jobs_col.count_documents(query)

    # -- execution history -----------------------------------------------------

    def add_execution(self, record: JobExecutionRecord) -> None:
        doc = record.to_dict()
        doc["_id"] = record.record_id
        self._exec_col.insert_one(doc)
        self._exec_col.create_index("finished_at")
        self._exec_col.create_index("job_id")

    def get_executions(
        self,
        job_id: Optional[str] = None,
        limit: int = 100,
        success_only: Optional[bool] = None,
    ) -> List[JobExecutionRecord]:
        query: Dict[str, Any] = {}
        if job_id:
            query["job_id"] = job_id
        if success_only is not None:
            query["success"] = success_only
        docs = self._exec_col.find(query).sort("finished_at", -1).limit(limit)
        records = []
        for doc in docs:
            doc.pop("_id", None)
            records.append(JobExecutionRecord(**{
                k: v for k, v in doc.items()
                if k in JobExecutionRecord.__dataclass_fields__
            }))
        return list(reversed(records))

    def purge_executions(self, before: float) -> int:
        result = self._exec_col.delete_many({"finished_at": {"$lt": before}})
        return result.deleted_count

    # -- result storage --------------------------------------------------------

    def store_result(self, record: JobResultRecord) -> None:
        doc = {
            "job_id": record.job_id,
            "result": self._serializer.serialize(record.result).decode("latin-1"),
            "stored_at": record.stored_at,
            "ttl": record.ttl,
            "metadata": record.metadata,
        }
        self._results_col.replace_one({"job_id": record.job_id}, doc, upsert=True)

    def get_result(self, job_id: str) -> Optional[JobResultRecord]:
        doc = self._results_col.find_one({"job_id": job_id})
        if not doc:
            return None
        ttl = doc.get("ttl")
        if ttl and time.time() > doc["stored_at"] + ttl:
            self._results_col.delete_one({"job_id": job_id})
            return None
        result = self._serializer.deserialize(doc["result"].encode("latin-1"))
        return JobResultRecord(
            job_id=job_id,
            result=result,
            stored_at=doc["stored_at"],
            ttl=ttl,
            metadata=doc.get("metadata", {}),
        )

    def remove_result(self, job_id: str) -> bool:
        result = self._results_col.delete_one({"job_id": job_id})
        return result.deleted_count > 0

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        db = self._get_db()
        logger.info(
            "MongoDB job store connected: %s/%s", self._mongo_uri, self._database
        )

    def stop(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
            self._db = None

    def cleanup(self) -> None:
        now = time.time()
        self._results_col.delete_many({
            "ttl": {"$ne": None},
            "$expr": {"$lt": [{"$add": ["$stored_at", "$ttl"]}, now]},
        })


# ---------------------------------------------------------------------------
# Composite Store (multi-backend)
# ---------------------------------------------------------------------------

class CompositeJobStore(BaseJobStore):
    """
    Routes operations across multiple backends based on an explicit mapping
    or a simple round-robin strategy.  Useful for tiered storage (hot data in
    Redis, cold data in SQLite/MongoDB).
    """

    def __init__(
        self,
        primary: BaseJobStore,
        secondary: Optional[BaseJobStore] = None,
        mirror_writes: bool = False,
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self._primary = primary
        self._secondary = secondary
        self._mirror = mirror_writes

    def _maybe_mirror(self, method: str, *args: Any, **kwargs: Any) -> None:
        if self._mirror and self._secondary:
            try:
                getattr(self._secondary, method)(*args, **kwargs)
            except Exception:
                logger.warning("Secondary store mirror write failed for %s", method)

    def add_job(self, job: StoredJob) -> None:
        self._primary.add_job(job)
        self._maybe_mirror("add_job", job)

    def update_job(self, job: StoredJob) -> None:
        self._primary.update_job(job)
        self._maybe_mirror("update_job", job)

    def get_job(self, job_id: str) -> Optional[StoredJob]:
        result = self._primary.get_job(job_id)
        if result is None and self._secondary:
            result = self._secondary.get_job(job_id)
        return result

    def list_jobs(self, state: Optional[str] = None, tag: Optional[str] = None) -> List[StoredJob]:
        return self._primary.list_jobs(state=state, tag=tag)

    def remove_job(self, job_id: str) -> bool:
        removed = self._primary.remove_job(job_id)
        if self._secondary:
            self._secondary.remove_job(job_id)
        return removed

    def add_execution(self, record: JobExecutionRecord) -> None:
        self._primary.add_execution(record)
        self._maybe_mirror("add_execution", record)

    def get_executions(
        self, job_id: Optional[str] = None, limit: int = 100,
        success_only: Optional[bool] = None,
    ) -> List[JobExecutionRecord]:
        return self._primary.get_executions(job_id=job_id, limit=limit, success_only=success_only)

    def purge_executions(self, before: float) -> int:
        count = self._primary.purge_executions(before)
        if self._secondary:
            self._secondary.purge_executions(before)
        return count

    def store_result(self, record: JobResultRecord) -> None:
        self._primary.store_result(record)
        self._maybe_mirror("store_result", record)

    def get_result(self, job_id: str) -> Optional[JobResultRecord]:
        result = self._primary.get_result(job_id)
        if result is None and self._secondary:
            result = self._secondary.get_result(job_id)
        return result

    def remove_result(self, job_id: str) -> bool:
        removed = self._primary.remove_result(job_id)
        if self._secondary:
            self._secondary.remove_result(job_id)
        return removed

    def start(self) -> None:
        self._primary.start()
        if self._secondary:
            self._secondary.start()

    def stop(self) -> None:
        self._primary.stop()
        if self._secondary:
            self._secondary.stop()

    def cleanup(self) -> None:
        self._primary.cleanup()
        if self._secondary:
            self._secondary.cleanup()


# ---------------------------------------------------------------------------
# Job History Tracker (standalone)
# ---------------------------------------------------------------------------

class JobHistoryTracker:
    """
    Standalone tracker for job execution history with statistics,
    alerting, and retention policies.
    """

    def __init__(
        self,
        store: BaseJobStore,
        retention_days: int = 30,
        alert_on_failure: bool = True,
        failure_threshold: int = 3,
    ):
        self._store = store
        self._retention_days = retention_days
        self._alert_on_failure = alert_on_failure
        self._failure_threshold = failure_threshold
        self._consecutive_failures: Dict[str, int] = defaultdict(int)
        self._alert_callbacks: List[Callable] = []

    def on_alert(self, callback: Callable) -> None:
        """Register a callback for failure alerts."""
        self._alert_callbacks.append(callback)

    def record_execution(self, record: JobExecutionRecord) -> None:
        """Store an execution record and check for alert conditions."""
        self._store.add_execution(record)
        if record.success:
            self._consecutive_failures[record.job_id] = 0
        else:
            self._consecutive_failures[record.job_id] += 1
            if (
                self._alert_on_failure
                and self._consecutive_failures[record.job_id] >= self._failure_threshold
            ):
                self._fire_alert(record)

    def _fire_alert(self, record: JobExecutionRecord) -> None:
        alert_data = {
            "job_id": record.job_id,
            "job_name": record.job_name,
            "consecutive_failures": self._consecutive_failures[record.job_id],
            "last_error": record.error,
            "timestamp": record.finished_at,
        }
        for cb in self._alert_callbacks:
            try:
                cb(alert_data)
            except Exception:
                logger.exception("Alert callback failed")

    def get_job_stats(self, job_id: str) -> Dict[str, Any]:
        """Get statistics for a specific job."""
        executions = self._store.get_executions(job_id=job_id, limit=1000)
        if not executions:
            return {"job_id": job_id, "total_runs": 0}
        successes = [e for e in executions if e.success]
        failures = [e for e in executions if not e.success]
        durations = [e.duration for e in executions]
        return {
            "job_id": job_id,
            "total_runs": len(executions),
            "successes": len(successes),
            "failures": len(failures),
            "success_rate": len(successes) / len(executions) if executions else 0,
            "avg_duration": sum(durations) / len(durations) if durations else 0,
            "min_duration": min(durations) if durations else 0,
            "max_duration": max(durations) if durations else 0,
            "last_success": successes[-1].finished_at if successes else None,
            "last_failure": failures[-1].finished_at if failures else None,
            "consecutive_failures": self._consecutive_failures[job_id],
        }

    def get_global_stats(self) -> Dict[str, Any]:
        """Get aggregated statistics across all jobs."""
        all_executions = self._store.get_executions(limit=10000)
        if not all_executions:
            return {"total_runs": 0}
        successes = [e for e in all_executions if e.success]
        failures = [e for e in all_executions if not e.success]
        durations = [e.duration for e in all_executions]
        unique_jobs = set(e.job_id for e in all_executions)
        return {
            "total_runs": len(all_executions),
            "unique_jobs": len(unique_jobs),
            "successes": len(successes),
            "failures": len(failures),
            "success_rate": len(successes) / len(all_executions),
            "avg_duration": sum(durations) / len(durations),
            "total_duration": sum(durations),
            "failing_jobs": [
                jid for jid, count in self._consecutive_failures.items()
                if count >= self._failure_threshold
            ],
        }

    def cleanup(self) -> None:
        """Purge executions older than the retention period."""
        cutoff = time.time() - (self._retention_days * 86400)
        purged = self._store.purge_executions(before=cutoff)
        if purged:
            logger.info("Purged %d old execution records", purged)
        self._store.cleanup()


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_job_store(
    backend: Union[str, StoreBackend] = "memory",
    **kwargs: Any,
) -> BaseJobStore:
    """
    Factory function to create a job store.

    Args:
        backend: "memory", "sqlite", "redis", or "mongodb".
        **kwargs: Backend-specific arguments.
    """
    if isinstance(backend, str):
        backend = StoreBackend(backend)

    if backend == StoreBackend.MEMORY:
        return MemoryJobStore(**kwargs)
    elif backend == StoreBackend.SQLITE:
        return SQLiteJobStore(**kwargs)
    elif backend == StoreBackend.REDIS:
        return RedisJobStore(**kwargs)
    elif backend == StoreBackend.MONGODB:
        return MongoDBJobStore(**kwargs)
    else:
        raise ValueError(f"Unsupported backend: {backend}")
