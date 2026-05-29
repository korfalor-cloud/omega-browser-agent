"""
Session pool for Omega Browser Agent.

Manages a pool of browser sessions with reuse, health checks, max limits,
cleanup, and round-robin distribution.
"""

import asyncio
import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

class SessionState(Enum):
    IDLE = "idle"
    ACTIVE = "active"
    UNHEALTHY = "unhealthy"
    CLOSED = "closed"


# ---------------------------------------------------------------------------
# Session wrapper
# ---------------------------------------------------------------------------

@dataclass
class BrowserSession:
    """Wrapper around a browser session / context."""

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    state: SessionState = SessionState.IDLE
    created_at: float = field(default_factory=time.monotonic)
    last_used_at: float = field(default_factory=time.monotonic)
    use_count: int = 0
    max_uses: Optional[int] = None  # None = unlimited
    max_lifetime: Optional[float] = None  # seconds; None = unlimited
    context: Any = None  # the underlying playwright/selenium context
    metadata: dict = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def age(self) -> float:
        return time.monotonic() - self.created_at

    @property
    def idle_time(self) -> float:
        return time.monotonic() - self.last_used_at

    def is_expired(self) -> bool:
        if self.max_lifetime is not None and self.age > self.max_lifetime:
            return True
        if self.max_uses is not None and self.use_count >= self.max_uses:
            return True
        return False

    def mark_active(self) -> None:
        self.state = SessionState.ACTIVE
        self.last_used_at = time.monotonic()
        self.use_count += 1

    def mark_idle(self) -> None:
        self.state = SessionState.IDLE
        self.last_used_at = time.monotonic()

    def mark_unhealthy(self) -> None:
        self.state = SessionState.UNHEALTHY


# ---------------------------------------------------------------------------
# Session factory protocol
# ---------------------------------------------------------------------------

class SessionFactory:
    """Callable that creates and destroys browser sessions.

    Override create_session / destroy_session to integrate with
    Playwright, Selenium, Puppeteer, etc.
    """

    async def create_session(self) -> BrowserSession:
        """Create a new browser session. Override in subclass."""
        raise NotImplementedError

    async def destroy_session(self, session: BrowserSession) -> None:
        """Tear down a browser session. Override in subclass."""
        if session.context and hasattr(session.context, "close"):
            try:
                await session.context.close()
            except Exception as exc:
                logger.warning("Error closing session %s: %s", session.session_id, exc)
        session.state = SessionState.CLOSED

    async def health_check(self, session: BrowserSession) -> bool:
        """Return True if the session is still usable. Override for real checks."""
        if session.is_expired():
            return False
        try:
            if session.context and hasattr(session.context, "pages"):
                pages = session.context.pages
                if pages:
                    await pages[0].evaluate("() => true")
                return True
        except Exception:
            return False
        return True


class DefaultSessionFactory(SessionFactory):
    """Minimal factory that creates BrowserSession objects without real browsers."""

    async def create_session(self) -> BrowserSession:
        session = BrowserSession()
        logger.debug("Created default session %s", session.session_id)
        return session

    async def health_check(self, session: BrowserSession) -> bool:
        return not session.is_expired()


# ---------------------------------------------------------------------------
# Session pool
# ---------------------------------------------------------------------------

class SessionPool:
    """Async pool of browser sessions with round-robin distribution."""

    def __init__(
        self,
        factory: Optional[SessionFactory] = None,
        min_size: int = 2,
        max_size: int = 10,
        max_idle: int = 5,
        health_check_interval: float = 30.0,
        session_max_lifetime: Optional[float] = 3600.0,
        session_max_uses: Optional[int] = None,
        warm_up: bool = True,
    ):
        self._factory = factory or DefaultSessionFactory()
        self._min_size = min_size
        self._max_size = max_size
        self._max_idle = max_idle
        self._health_interval = health_check_interval
        self._session_max_lifetime = session_max_lifetime
        self._session_max_uses = session_max_uses

        self._pool: Dict[str, BrowserSession] = {}
        self._idle_queue: deque[str] = deque()  # round-robin queue of idle session IDs
        self._lock = asyncio.Lock()
        self._available_event = asyncio.Event()
        self._health_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False

        # Stats
        self._total_acquired = 0
        self._total_released = 0
        self._total_created = 0
        self._total_destroyed = 0
        self._total_wait_ms = 0.0

        self._warm_up = warm_up

    # -- lifecycle ----------------------------------------------------------

    async def start(self) -> None:
        """Initialize the pool, optionally pre-warming to min_size."""
        self._running = True
        if self._warm_up:
            await self._ensure_min_size()
        self._health_task = asyncio.ensure_future(self._health_loop())
        self._cleanup_task = asyncio.ensure_future(self._cleanup_loop())
        logger.info(
            "Session pool started (min=%d, max=%d)",
            self._min_size, self._max_size,
        )

    async def stop(self, close_all: bool = True) -> None:
        self._running = False
        for task in (self._health_task, self._cleanup_task):
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        if close_all:
            async with self._lock:
                for session in list(self._pool.values()):
                    await self._destroy_session(session)
                self._pool.clear()
                self._idle_queue.clear()
        logger.info("Session pool stopped")

    # -- acquire / release --------------------------------------------------

    async def acquire(self, timeout: Optional[float] = 30.0) -> BrowserSession:
        """Acquire an idle session, waiting up to *timeout* seconds."""
        start = time.monotonic()
        deadline = start + timeout if timeout else None

        while True:
            async with self._lock:
                # Try to grab from the idle queue (round-robin)
                while self._idle_queue:
                    sid = self._idle_queue.popleft()
                    session = self._pool.get(sid)
                    if session and session.state == SessionState.IDLE:
                        session.mark_active()
                        self._total_acquired += 1
                        return session

                # If pool is below max, create a new session
                if len(self._pool) < self._max_size:
                    session = await self._create_session()
                    session.mark_active()
                    self._total_acquired += 1
                    return session

            # Pool is full and no idle sessions -- wait
            if deadline and time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for an available session")
            self._available_event.clear()
            try:
                await asyncio.wait_for(self._available_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass

    async def release(self, session: BrowserSession, healthy: bool = True) -> None:
        """Return a session to the pool or destroy it if unhealthy/expired."""
        async with self._lock:
            if not healthy or session.is_expired():
                await self._destroy_session(session)
                self._pool.pop(session.session_id, None)
                await self._ensure_min_size()
            else:
                session.mark_idle()
                self._idle_queue.append(session.session_id)
                self._total_released += 1
                self._available_event.set()
            # If idle sessions exceed max_idle, trim extras
            while len(self._idle_queue) > self._max_idle:
                sid = self._idle_queue.popleft()
                s = self._pool.pop(sid, None)
                if s:
                    await self._destroy_session(s)

    async def _create_session(self) -> BrowserSession:
        session = await self._factory.create_session()
        session.max_lifetime = self._session_max_lifetime
        session.max_uses = self._session_max_uses
        self._pool[session.session_id] = session
        self._total_created += 1
        logger.debug("Created session %s (pool size=%d)", session.session_id, len(self._pool))
        return session

    async def _destroy_session(self, session: BrowserSession) -> None:
        await self._factory.destroy_session(session)
        self._total_destroyed += 1
        logger.debug("Destroyed session %s", session.session_id)

    async def _ensure_min_size(self) -> None:
        async with self._lock:
            while len(self._pool) < self._min_size:
                session = await self._create_session()
                session.mark_idle()
                self._idle_queue.append(session.session_id)

    # -- health / cleanup ---------------------------------------------------

    async def _health_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self._health_interval)
            await self._run_health_checks()

    async def _run_health_checks(self) -> None:
        async with self._lock:
            sessions = list(self._pool.values())
        for session in sessions:
            if session.state == SessionState.ACTIVE:
                continue
            try:
                healthy = await self._factory.health_check(session)
            except Exception:
                healthy = False
            if not healthy:
                async with self._lock:
                    session.mark_unhealthy()
                    if session.session_id in self._idle_queue:
                        self._idle_queue.remove(session.session_id)
                    self._pool.pop(session.session_id, None)
                    await self._destroy_session(session)
        await self._ensure_min_size()

    async def _cleanup_loop(self) -> None:
        """Periodically remove expired idle sessions."""
        while self._running:
            await asyncio.sleep(self._health_interval / 2)
            async with self._lock:
                expired_ids = [
                    sid for sid, s in self._pool.items()
                    if s.state == SessionState.IDLE and s.is_expired()
                ]
                for sid in expired_ids:
                    s = self._pool.pop(sid, None)
                    if s:
                        if sid in self._idle_queue:
                            self._idle_queue.remove(sid)
                        await self._destroy_session(s)
            await self._ensure_min_size()

    # -- context manager ----------------------------------------------------

    class _SessionHandle:
        """Async context manager for acquiring and releasing a session."""

        def __init__(self, pool: "SessionPool", timeout: Optional[float]):
            self._pool = pool
            self._timeout = timeout
            self.session: Optional[BrowserSession] = None

        async def __aenter__(self) -> BrowserSession:
            self.session = await self._pool.acquire(self._timeout)
            return self.session

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            if self.session:
                await self._pool.release(self.session, healthy=exc_type is None)
            return False

    def session(self, timeout: Optional[float] = 30.0) -> _SessionHandle:
        return self._SessionHandle(self, timeout)

    # -- stats --------------------------------------------------------------

    @property
    def size(self) -> int:
        return len(self._pool)

    @property
    def idle_count(self) -> int:
        return len(self._idle_queue)

    @property
    def active_count(self) -> int:
        return sum(1 for s in self._pool.values() if s.state == SessionState.ACTIVE)

    def stats(self) -> Dict[str, Any]:
        return {
            "pool_size": self.size,
            "idle": self.idle_count,
            "active": self.active_count,
            "total_acquired": self._total_acquired,
            "total_released": self._total_released,
            "total_created": self._total_created,
            "total_destroyed": self._total_destroyed,
            "max_size": self._max_size,
        }

    def list_sessions(self) -> List[Dict[str, Any]]:
        return [
            {
                "session_id": s.session_id,
                "state": s.state.value,
                "use_count": s.use_count,
                "age": round(s.age, 1),
                "idle_time": round(s.idle_time, 1),
            }
            for s in self._pool.values()
        ]
