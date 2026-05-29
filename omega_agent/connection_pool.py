"""
Connection pooling for Omega Browser Agent.

Provides HTTP, database, and WebSocket connection pools with size management,
connection recycling, and health checks.
"""

import asyncio
import logging
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Generic, List, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Connection state
# ---------------------------------------------------------------------------

class ConnState(Enum):
    IDLE = "idle"
    ACTIVE = "active"
    CLOSED = "closed"
    UNHEALTHY = "unhealthy"


@dataclass
class PooledConnection(Generic[T]):
    """Wrapper around a raw connection with pool metadata."""

    conn_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    raw: Optional[T] = None
    state: ConnState = ConnState.IDLE
    created_at: float = field(default_factory=time.monotonic)
    last_used_at: float = field(default_factory=time.monotonic)
    use_count: int = 0
    metadata: dict = field(default_factory=dict)

    @property
    def age(self) -> float:
        return time.monotonic() - self.created_at

    @property
    def idle_time(self) -> float:
        return time.monotonic() - self.last_used_at

    def touch(self) -> None:
        self.state = ConnState.ACTIVE
        self.last_used_at = time.monotonic()
        self.use_count += 1

    def release(self) -> None:
        self.state = ConnState.IDLE
        self.last_used_at = time.monotonic()


# ---------------------------------------------------------------------------
# Base connection pool
# ---------------------------------------------------------------------------

class ConnectionPool(Generic[T]):
    """Generic async connection pool with recycling and health checks."""

    def __init__(
        self,
        creator: Callable[..., Any],
        destroyer: Optional[Callable[[Any], Any]] = None,
        health_checker: Optional[Callable[[Any], Any]] = None,
        min_size: int = 2,
        max_size: int = 10,
        max_idle: int = 5,
        max_lifetime: float = 3600.0,
        max_uses: Optional[int] = None,
        health_check_interval: float = 30.0,
        creator_kwargs: Optional[dict] = None,
    ):
        self._creator = creator
        self._destroyer = destroyer or self._default_destroyer
        self._health_checker = health_checker
        self._min_size = min_size
        self._max_size = max_size
        self._max_idle = max_idle
        self._max_lifetime = max_lifetime
        self._max_uses = max_uses
        self._health_interval = health_check_interval
        self._creator_kwargs = creator_kwargs or {}

        self._pool: Dict[str, PooledConnection] = {}
        self._idle: deque[str] = deque()
        self._lock = asyncio.Lock()
        self._available = asyncio.Event()
        self._running = False
        self._health_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None

        # Stats
        self._total_created = 0
        self._total_destroyed = 0
        self._total_acquired = 0
        self._total_released = 0
        self._total_errors = 0

    # -- lifecycle ----------------------------------------------------------

    async def start(self) -> None:
        self._running = True
        await self._ensure_min_size()
        self._health_task = asyncio.ensure_future(self._health_loop())
        self._cleanup_task = asyncio.ensure_future(self._cleanup_loop())
        logger.info("Connection pool started (min=%d, max=%d)", self._min_size, self._max_size)

    async def stop(self) -> None:
        self._running = False
        for task in (self._health_task, self._cleanup_task):
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        async with self._lock:
            for conn in list(self._pool.values()):
                await self._close_connection(conn)
            self._pool.clear()
            self._idle.clear()
        logger.info("Connection pool stopped")

    # -- acquire / release --------------------------------------------------

    async def acquire(self, timeout: Optional[float] = 30.0) -> PooledConnection:
        start = time.monotonic()
        deadline = start + timeout if timeout else None

        while True:
            async with self._lock:
                while self._idle:
                    cid = self._idle.popleft()
                    conn = self._pool.get(cid)
                    if conn and conn.state == ConnState.IDLE:
                        conn.touch()
                        self._total_acquired += 1
                        return conn

                if len(self._pool) < self._max_size:
                    conn = await self._create_connection()
                    conn.touch()
                    self._total_acquired += 1
                    return conn

            if deadline and time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for an available connection")
            self._available.clear()
            try:
                await asyncio.wait_for(self._available.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass

    async def release(self, conn: PooledConnection, healthy: bool = True) -> None:
        async with self._lock:
            if not healthy or self._is_expired(conn):
                await self._close_connection(conn)
                self._pool.pop(conn.conn_id, None)
                await self._ensure_min_size()
            else:
                conn.release()
                self._idle.append(conn.conn_id)
                self._total_released += 1
                self._available.set()
            self._trim_idle()

    @asynccontextmanager
    async def connection(self, timeout: Optional[float] = 30.0):
        conn = await self.acquire(timeout)
        try:
            yield conn
            await self.release(conn, healthy=True)
        except Exception:
            await self.release(conn, healthy=False)
            raise

    # -- internal -----------------------------------------------------------

    async def _create_connection(self) -> PooledConnection:
        try:
            if asyncio.iscoroutinefunction(self._creator):
                raw = await self._creator(**self._creator_kwargs)
            else:
                raw = self._creator(**self._creator_kwargs)
        except Exception as exc:
            self._total_errors += 1
            raise RuntimeError(f"Failed to create connection: {exc}") from exc
        conn = PooledConnection(raw=raw)
        self._pool[conn.conn_id] = conn
        self._total_created += 1
        logger.debug("Created connection %s", conn.conn_id)
        return conn

    async def _close_connection(self, conn: PooledConnection) -> None:
        try:
            if asyncio.iscoroutinefunction(self._destroyer):
                await self._destroyer(conn.raw)
            else:
                self._destroyer(conn.raw)
        except Exception as exc:
            logger.warning("Error closing connection %s: %s", conn.conn_id, exc)
        conn.state = ConnState.CLOSED
        self._total_destroyed += 1

    async def _ensure_min_size(self) -> None:
        async with self._lock:
            while len(self._pool) < self._min_size:
                conn = await self._create_connection()
                conn.release()
                self._idle.append(conn.conn_id)

    def _is_expired(self, conn: PooledConnection) -> bool:
        if conn.age > self._max_lifetime:
            return True
        if self._max_uses and conn.use_count >= self._max_uses:
            return True
        return False

    def _trim_idle(self) -> None:
        while len(self._idle) > self._max_idle:
            cid = self._idle.popleft()
            c = self._pool.pop(cid, None)
            if c:
                asyncio.ensure_future(self._close_connection(c))

    # -- health / cleanup ---------------------------------------------------

    async def _health_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self._health_interval)
            if self._health_checker is None:
                continue
            async with self._lock:
                for conn in list(self._pool.values()):
                    if conn.state == ConnState.ACTIVE:
                        continue
                    try:
                        if asyncio.iscoroutinefunction(self._health_checker):
                            ok = await self._health_checker(conn.raw)
                        else:
                            ok = self._health_checker(conn.raw)
                    except Exception:
                        ok = False
                    if not ok:
                        conn.state = ConnState.UNHEALTHY
                        if conn.conn_id in self._idle:
                            self._idle.remove(conn.conn_id)
                        self._pool.pop(conn.conn_id, None)
                        await self._close_connection(conn)
            await self._ensure_min_size()

    async def _cleanup_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self._health_interval / 2)
            async with self._lock:
                expired = [
                    cid for cid, c in self._pool.items()
                    if c.state == ConnState.IDLE and self._is_expired(c)
                ]
                for cid in expired:
                    c = self._pool.pop(cid, None)
                    if c:
                        if cid in self._idle:
                            self._idle.remove(cid)
                        await self._close_connection(c)
            await self._ensure_min_size()

    @staticmethod
    async def _default_destroyer(raw: Any) -> None:
        if raw and hasattr(raw, "close"):
            result = raw.close()
            if asyncio.iscoroutine(result):
                await result

    # -- stats --------------------------------------------------------------

    def stats(self) -> Dict[str, Any]:
        return {
            "pool_size": len(self._pool),
            "idle": len(self._idle),
            "active": sum(1 for c in self._pool.values() if c.state == ConnState.ACTIVE),
            "total_created": self._total_created,
            "total_destroyed": self._total_destroyed,
            "total_acquired": self._total_acquired,
            "total_released": self._total_released,
            "total_errors": self._total_errors,
            "max_size": self._max_size,
        }


# ---------------------------------------------------------------------------
# HTTP connection pool
# ---------------------------------------------------------------------------

class HTTPConnectionPool:
    """Pool of aiohttp client sessions."""

    def __init__(
        self,
        base_url: str = "",
        min_size: int = 2,
        max_size: int = 10,
        max_lifetime: float = 1800.0,
        default_headers: Optional[Dict[str, str]] = None,
        connector_kwargs: Optional[dict] = None,
    ):
        self._base_url = base_url
        self._default_headers = default_headers or {}
        self._connector_kwargs = connector_kwargs or {}
        self._pool = ConnectionPool(
            creator=self._create_session,
            destroyer=self._destroy_session,
            health_checker=self._check_session,
            min_size=min_size,
            max_size=max_size,
            max_lifetime=max_lifetime,
        )

    async def _create_session(self, **kwargs):
        try:
            import aiohttp
            connector = aiohttp.TCPConnector(**self._connector_kwargs)
            session = aiohttp.ClientSession(
                base_url=self._base_url,
                headers=self._default_headers,
                connector=connector,
            )
            return session
        except ImportError:
            raise RuntimeError("aiohttp is required for HTTPConnectionPool")

    @staticmethod
    async def _destroy_session(raw):
        if raw and not raw.closed:
            await raw.close()

    @staticmethod
    async def _check_session(raw) -> bool:
        return raw is not None and not raw.closed

    async def start(self) -> None:
        await self._pool.start()

    async def stop(self) -> None:
        await self._pool.stop()

    @asynccontextmanager
    async def session(self, timeout: Optional[float] = 30.0):
        async with self._pool.connection(timeout) as conn:
            yield conn.raw

    def stats(self) -> Dict[str, Any]:
        return self._pool.stats()


# ---------------------------------------------------------------------------
# Database connection pool
# ---------------------------------------------------------------------------

class DatabaseConnectionPool:
    """Async database connection pool using either asyncpg or aiosqlite."""

    def __init__(
        self,
        dsn: str,
        driver: str = "auto",  # "asyncpg" | "aiosqlite" | "auto"
        min_size: int = 2,
        max_size: int = 10,
        max_lifetime: float = 3600.0,
        creator_kwargs: Optional[dict] = None,
    ):
        self._dsn = dsn
        self._driver = driver
        self._pool = ConnectionPool(
            creator=self._create_conn,
            destroyer=self._destroy_conn,
            health_checker=self._check_conn,
            min_size=min_size,
            max_size=max_size,
            max_lifetime=max_lifetime,
            creator_kwargs=creator_kwargs or {},
        )

    def _detect_driver(self) -> str:
        if self._driver != "auto":
            return self._driver
        if self._dsn.startswith("sqlite"):
            return "aiosqlite"
        return "asyncpg"

    async def _create_conn(self, **kwargs):
        driver = self._detect_driver()
        if driver == "asyncpg":
            try:
                import asyncpg
                return await asyncpg.connect(self._dsn, **kwargs)
            except ImportError:
                raise RuntimeError("asyncpg is required for PostgreSQL connections")
        elif driver == "aiosqlite":
            try:
                import aiosqlite
                conn = await aiosqlite.connect(self._dsn, **kwargs)
                return conn
            except ImportError:
                raise RuntimeError("aiosqlite is required for SQLite connections")
        else:
            raise ValueError(f"Unsupported database driver: {driver}")

    @staticmethod
    async def _destroy_conn(raw) -> None:
        if raw and hasattr(raw, "close"):
            result = raw.close()
            if asyncio.iscoroutine(result):
                await result

    @staticmethod
    async def _check_conn(raw) -> bool:
        if raw is None:
            return False
        try:
            if hasattr(raw, "execute"):
                await raw.execute("SELECT 1")
            return True
        except Exception:
            return False

    async def start(self) -> None:
        await self._pool.start()

    async def stop(self) -> None:
        await self._pool.stop()

    @asynccontextmanager
    async def connection(self, timeout: Optional[float] = 30.0):
        async with self._pool.connection(timeout) as conn:
            yield conn

    async def execute(self, query: str, *args, timeout: Optional[float] = 30.0) -> Any:
        async with self.connection(timeout) as conn:
            if hasattr(conn, "execute"):
                result = await conn.execute(query, *args)
                return result
            raise RuntimeError("Connection does not support execute")

    async def fetch(self, query: str, *args, timeout: Optional[float] = 30.0) -> List[Any]:
        async with self.connection(timeout) as conn:
            if hasattr(conn, "fetch"):
                return await conn.fetch(query, *args)
            if hasattr(conn, "execute"):
                cursor = await conn.execute(query, *args)
                return await cursor.fetchall()
            raise RuntimeError("Connection does not support fetch")

    def stats(self) -> Dict[str, Any]:
        return self._pool.stats()


# ---------------------------------------------------------------------------
# WebSocket connection pool
# ---------------------------------------------------------------------------

class WebSocketConnectionPool:
    """Pool of persistent WebSocket connections with automatic reconnection."""

    def __init__(
        self,
        url: str,
        min_size: int = 1,
        max_size: int = 5,
        max_lifetime: float = 7200.0,
        health_check_interval: float = 15.0,
        extra_headers: Optional[Dict[str, str]] = None,
    ):
        self._url = url
        self._extra_headers = extra_headers
        self._pool = ConnectionPool(
            creator=self._create_ws,
            destroyer=self._destroy_ws,
            health_checker=self._check_ws,
            min_size=min_size,
            max_size=max_size,
            max_lifetime=max_lifetime,
            health_check_interval=health_check_interval,
        )

    async def _create_ws(self, **kwargs):
        try:
            import websockets
            ws = await websockets.connect(self._url, extra_headers=self._extra_headers, **kwargs)
            return ws
        except ImportError:
            raise RuntimeError("websockets is required for WebSocketConnectionPool")

    @staticmethod
    async def _destroy_ws(raw) -> None:
        if raw and hasattr(raw, "close"):
            try:
                await raw.close()
            except Exception:
                pass

    @staticmethod
    async def _check_ws(raw) -> bool:
        if raw is None:
            return False
        try:
            return raw.open
        except Exception:
            return False

    async def start(self) -> None:
        await self._pool.start()

    async def stop(self) -> None:
        await self._pool.stop()

    @asynccontextmanager
    async def connection(self, timeout: Optional[float] = 30.0):
        async with self._pool.connection(timeout) as ws:
            yield ws

    async def send(self, message: str, timeout: Optional[float] = 30.0) -> None:
        async with self.connection(timeout) as ws:
            await ws.send(message)

    async def recv(self, timeout: Optional[float] = 30.0) -> str:
        async with self.connection(timeout) as ws:
            return await ws.recv()

    async def send_recv(self, message: str, timeout: Optional[float] = 30.0) -> str:
        async with self.connection(timeout) as ws:
            await ws.send(message)
            return await ws.recv()

    def stats(self) -> Dict[str, Any]:
        return self._pool.stats()
