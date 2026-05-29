"""
Task queue system for Omega Browser Agent.

Provides an in-memory priority queue, Redis/RQ integration, Celery integration,
dead letter queue, retry with exponential backoff, and queue monitoring.
"""

import asyncio
import enum
import heapq
import logging
import time
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Priority enum
# ---------------------------------------------------------------------------

class Priority(enum.IntEnum):
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3
    BACKGROUND = 4


# ---------------------------------------------------------------------------
# Task payload
# ---------------------------------------------------------------------------

@dataclass(order=True)
class Task:
    """Comparable task wrapper used by the in-memory priority queue."""

    priority: int
    created_at: float = field(compare=False, default_factory=time.monotonic)
    task_id: str = field(compare=False, default_factory=lambda: uuid.uuid4().hex)
    func_name: str = field(compare=False, default="")
    args: tuple = field(compare=False, default_factory=tuple)
    kwargs: dict = field(compare=False, default_factory=dict)
    max_retries: int = field(compare=False, default=3)
    retry_count: int = field(compare=False, default=0)
    backoff_base: float = field(compare=False, default=2.0)
    scheduled_at: Optional[float] = field(compare=False, default=None)
    metadata: dict = field(compare=False, default_factory=dict)

    @property
    def is_ready(self) -> bool:
        if self.scheduled_at is None:
            return True
        return time.monotonic() >= self.scheduled_at


# ---------------------------------------------------------------------------
# Dead letter queue
# ---------------------------------------------------------------------------

class DeadLetterQueue:
    """Stores tasks that exhausted their retries."""

    def __init__(self, max_size: int = 10_000):
        self._queue: List[Dict[str, Any]] = []
        self._max_size = max_size

    def push(self, task: Task, error: str) -> None:
        if len(self._queue) >= self._max_size:
            self._queue.pop(0)  # drop oldest
        self._queue.append(
            {
                "task_id": task.task_id,
                "func_name": task.func_name,
                "args": task.args,
                "kwargs": task.kwargs,
                "retry_count": task.retry_count,
                "error": error,
                "failed_at": time.monotonic(),
            }
        )
        logger.warning("Task %s moved to DLQ after %d retries: %s", task.task_id, task.retry_count, error)

    @property
    def items(self) -> List[Dict[str, Any]]:
        return list(self._queue)

    def __len__(self) -> int:
        return len(self._queue)

    def clear(self) -> None:
        self._queue.clear()


# ---------------------------------------------------------------------------
# Queue stats / monitor
# ---------------------------------------------------------------------------

@dataclass
class QueueStats:
    enqueued: int = 0
    completed: int = 0
    failed: int = 0
    retried: int = 0
    dlq_count: int = 0
    current_depth: int = 0
    avg_latency_ms: float = 0.0
    _latencies: List[float] = field(default_factory=list)

    def record_latency(self, latency: float) -> None:
        self._latencies.append(latency)
        if len(self._latencies) > 1000:
            self._latencies = self._latencies[-500:]
        self.avg_latency_ms = sum(self._latencies) / len(self._latencies) * 1000

    def snapshot(self) -> Dict[str, Any]:
        return {
            "enqueued": self.enqueued,
            "completed": self.completed,
            "failed": self.failed,
            "retried": self.retried,
            "dlq_count": self.dlq_count,
            "current_depth": self.current_depth,
            "avg_latency_ms": round(self.avg_latency_ms, 2),
        }


# ---------------------------------------------------------------------------
# In-memory priority queue
# ---------------------------------------------------------------------------

class InMemoryTaskQueue:
    """Async in-memory priority queue with retry and DLQ."""

    def __init__(
        self,
        max_size: int = 100_000,
        max_concurrency: int = 10,
        dlq: Optional[DeadLetterQueue] = None,
    ):
        self._heap: List[Task] = []
        self._max_size = max_size
        self._max_concurrency = max_concurrency
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._dlq = dlq or DeadLetterQueue()
        self._registry: Dict[str, Callable] = {}
        self._stats = QueueStats()
        self._running = False
        self._worker_task: Optional[asyncio.Task] = None
        self._pending: Set[str] = set()
        self._lock = asyncio.Lock()

    # -- registration -------------------------------------------------------

    def register(self, name: str, func: Callable) -> None:
        """Register a callable (sync or async) by name."""
        self._registry[name] = func

    def register_many(self, mapping: Dict[str, Callable]) -> None:
        self._registry.update(mapping)

    # -- enqueue / schedule -------------------------------------------------

    async def enqueue(
        self,
        func_name: str,
        *args,
        priority: Priority = Priority.NORMAL,
        max_retries: int = 3,
        delay: Optional[float] = None,
        metadata: Optional[dict] = None,
        **kwargs,
    ) -> str:
        """Enqueue a task. Returns the task_id."""
        if func_name not in self._registry:
            raise ValueError(f"Function '{func_name}' is not registered")
        if len(self._heap) >= self._max_size:
            raise RuntimeError("Queue is full")

        scheduled_at = time.monotonic() + delay if delay else None
        task = Task(
            priority=priority.value,
            func_name=func_name,
            args=args,
            kwargs=kwargs,
            max_retries=max_retries,
            scheduled_at=scheduled_at,
            metadata=metadata or {},
        )
        async with self._lock:
            heapq.heappush(self._heap, task)
        self._stats.enqueued += 1
        self._stats.current_depth = len(self._heap)
        logger.debug("Enqueued task %s (func=%s, pri=%s)", task.task_id, func_name, priority.name)
        return task.task_id

    async def enqueue_many(self, tasks_data: List[Dict[str, Any]]) -> List[str]:
        ids = []
        for td in tasks_data:
            tid = await self.enqueue(**td)
            ids.append(tid)
        return ids

    # -- dequeue & execute --------------------------------------------------

    async def _dequeue_ready(self) -> Optional[Task]:
        async with self._lock:
            if not self._heap:
                return None
            # Peek at the highest-priority task
            task = self._heap[0]
            if not task.is_ready:
                return None
            heapq.heappop(self._heap)
            self._stats.current_depth = len(self._heap)
            return task

    async def _execute_task(self, task: Task) -> None:
        func = self._registry[task.func_name]
        start = time.monotonic()
        try:
            async with self._semaphore:
                self._pending.add(task.task_id)
                if asyncio.iscoroutinefunction(func):
                    result = await func(*task.args, **task.kwargs)
                else:
                    result = func(*task.args, **task.kwargs)
            latency = time.monotonic() - start
            self._stats.completed += 1
            self._stats.record_latency(latency)
            logger.debug("Task %s completed in %.3fs", task.task_id, latency)
        except Exception as exc:
            logger.error("Task %s failed: %s", task.task_id, exc)
            await self._handle_failure(task, exc)
        finally:
            self._pending.discard(task.task_id)

    async def _handle_failure(self, task: Task, error: Exception) -> None:
        if task.retry_count < task.max_retries:
            task.retry_count += 1
            backoff = task.backoff_base ** task.retry_count
            task.scheduled_at = time.monotonic() + backoff
            task.priority = min(task.priority + 1, Priority.BACKGROUND.value)
            async with self._lock:
                heapq.heappush(self._heap, task)
            self._stats.retried += 1
            logger.info(
                "Retrying task %s (attempt %d/%d) in %.1fs",
                task.task_id, task.retry_count, task.max_retries, backoff,
            )
        else:
            self._dlq.push(task, error=str(error))
            self._stats.failed += 1
            self._stats.dlq_count = len(self._dlq)

    # -- worker loop --------------------------------------------------------

    async def _worker_loop(self, poll_interval: float = 0.05) -> None:
        while self._running:
            task = await self._dequeue_ready()
            if task is None:
                await asyncio.sleep(poll_interval)
                continue
            asyncio.create_task(self._execute_task(task))

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._worker_task = asyncio.ensure_future(self._worker_loop())
        logger.info("Task queue worker started (concurrency=%d)", self._max_concurrency)

    async def stop(self, drain: bool = True, timeout: float = 30.0) -> None:
        self._running = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        if drain:
            deadline = time.monotonic() + timeout
            while self._pending and time.monotonic() < deadline:
                await asyncio.sleep(0.1)
        logger.info("Task queue worker stopped")

    # -- stats / introspection ----------------------------------------------

    @property
    def stats(self) -> Dict[str, Any]:
        return self._stats.snapshot()

    @property
    def dlq(self) -> DeadLetterQueue:
        return self._dlq

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def depth(self) -> int:
        return len(self._heap)


# ---------------------------------------------------------------------------
# Redis / RQ integration
# ---------------------------------------------------------------------------

class RedisTaskQueue:
    """Redis-backed task queue using LIST + sorted-set for priorities."""

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/1",
        queue_name: str = "omega:tasks",
        default_ttl: int = 3600,
    ):
        self._redis_url = redis_url
        self._queue_name = queue_name
        self._default_ttl = default_ttl
        self._redis = None
        self._registry: Dict[str, Callable] = {}

    async def _ensure_client(self):
        if self._redis is None:
            try:
                import redis.asyncio as aioredis
                self._redis = aioredis.from_url(self._redis_url, decode_responses=True)
            except ImportError:
                logger.warning("redis package not installed; RedisTaskQueue disabled")
                raise

    def register(self, name: str, func: Callable) -> None:
        self._registry[name] = func

    async def enqueue(
        self,
        func_name: str,
        *args,
        priority: int = Priority.NORMAL.value,
        **kwargs,
    ) -> str:
        import json

        await self._ensure_client()
        task_id = uuid.uuid4().hex
        payload = json.dumps(
            {"task_id": task_id, "func_name": func_name, "args": args, "kwargs": kwargs, "priority": priority},
            default=str,
        )
        # Use a sorted set scored by priority then time
        score = priority * 1e15 + time.time()
        await self._redis.zadd(f"{self._queue_name}:pending", {payload: score})
        await self._redis.hset(f"{self._queue_name}:meta", task_id, payload)
        return task_id

    async def dequeue(self, timeout: float = 5.0) -> Optional[Dict[str, Any]]:
        import json

        await self._ensure_client()
        # BZPOPMIN blocks until a task is available
        result = await self._redis.bzpopmin(f"{self._queue_name}:pending", timeout=timeout)
        if result is None:
            return None
        _, payload, _ = result
        data = json.loads(payload)
        await self._redis.hset(f"{self._queue_name}:processing", data["task_id"], payload)
        return data

    async def complete(self, task_id: str) -> None:
        await self._ensure_client()
        await self._redis.hdel(f"{self._queue_name}:processing", task_id)

    async def fail(self, task_id: str, error: str) -> None:
        await self._ensure_client()
        payload = await self._redis.hget(f"{self._queue_name}:processing", task_id)
        if payload:
            await self._redis.hset(f"{self._queue_name}:dlq", task_id, payload)
            await self._redis.hdel(f"{self._queue_name}:processing", task_id)

    async def stats(self) -> Dict[str, int]:
        await self._ensure_client()
        pipe = self._redis.pipeline()
        pipe.zcard(f"{self._queue_name}:pending")
        pipe.hlen(f"{self._queue_name}:processing")
        pipe.hlen(f"{self._queue_name}:dlq")
        pending, processing, dlq = await pipe.execute()
        return {"pending": pending, "processing": processing, "dlq": dlq}

    async def close(self) -> None:
        if self._redis:
            await self._redis.close()
            self._redis = None


# ---------------------------------------------------------------------------
# Celery integration helpers
# ---------------------------------------------------------------------------

class CeleryTaskBridge:
    """Thin wrapper to dispatch tasks to a Celery app.

    Requires a pre-configured Celery instance.
    """

    def __init__(self, celery_app=None, serializer: str = "json"):
        self._app = celery_app
        self._serializer = serializer
        if celery_app is None:
            self._try_autodiscover()

    def _try_autodiscover(self) -> None:
        try:
            from celery import Celery
            self._app = Celery("omega_tasks")
            self._app.config_from_object(
                {
                    "broker_url": "redis://localhost:6379/2",
                    "result_backend": "redis://localhost:6379/3",
                    "task_serializer": self._serializer,
                    "accept_content": [self._serializer],
                    "task_track_started": True,
                    "task_acks_late": True,
                    "worker_prefetch_multiplier": 1,
                }
            )
            logger.info("Celery bridge auto-configured with Redis broker")
        except ImportError:
            logger.warning("celery package not installed; CeleryTaskBridge disabled")

    @property
    def app(self):
        return self._app

    def task(self, *args, **kwargs):
        """Decorator: turns a function into a Celery task."""
        if self._app is None:
            raise RuntimeError("Celery app is not available")
        return self._app.task(*args, **kwargs)

    def send_task(self, task_name: str, args=None, kwargs=None, **options) -> Optional[str]:
        if self._app is None:
            logger.error("Celery app not available")
            return None
        result = self._app.send_task(task_name, args=args, kwargs=kwargs, **options)
        return result.id

    def apply_async(self, func, *args, **kwargs):
        if self._app is None:
            raise RuntimeError("Celery app is not available")
        return func.apply_async(*args, **kwargs)


# ---------------------------------------------------------------------------
# Queue monitor
# ---------------------------------------------------------------------------

class QueueMonitor:
    """Monitors one or more queue backends and exposes metrics."""

    def __init__(self, *queues):
        self._queues = list(queues)

    def add_queue(self, queue) -> None:
        self._queues.append(queue)

    async def snapshot(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for i, q in enumerate(self._queues):
            name = f"queue_{i}"
            if hasattr(q, "stats"):
                stats = q.stats
                if asyncio.iscoroutine(stats):
                    stats = await stats
                result[name] = stats
        return result

    async def healthcheck(self) -> Dict[str, str]:
        statuses: Dict[str, str] = {}
        for i, q in enumerate(self._queues):
            name = f"queue_{i}"
            try:
                if hasattr(q, "stats"):
                    stats = q.stats
                    if asyncio.iscoroutine(stats):
                        await stats
                    statuses[name] = "healthy"
                else:
                    statuses[name] = "unknown"
            except Exception as exc:
                statuses[name] = f"unhealthy: {exc}"
        return statuses


# ---------------------------------------------------------------------------
# Convenience factory
# ---------------------------------------------------------------------------

def create_memory_queue(
    max_concurrency: int = 10,
    max_size: int = 100_000,
) -> InMemoryTaskQueue:
    """Factory for an in-memory task queue with sensible defaults."""
    return InMemoryTaskQueue(max_size=max_size, max_concurrency=max_concurrency)
