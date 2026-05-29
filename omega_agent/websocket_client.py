"""
WebSocket Client - Async WebSocket client with auto-reconnect, message queuing,
connection pooling, heartbeat, and event callbacks.
"""

import asyncio
import json
import logging
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

WSHandler = Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]


class WSState(Enum):
    """Connection state enumeration."""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    CLOSING = "closing"
    CLOSED = "closed"


class MessageType(Enum):
    """Message type enumeration."""
    TEXT = "text"
    BINARY = "binary"
    JSON = "json"
    PING = "ping"
    PONG = "pong"


@dataclass
class WSMessage:
    """Represents a WebSocket message."""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    msg_type: MessageType = MessageType.TEXT
    data: Union[str, bytes, Dict[str, Any]] = ""
    timestamp: float = field(default_factory=time.time)
    priority: int = 0  # higher = sent sooner
    retry_count: int = 0
    max_retries: int = 3


@dataclass
class WSConfig:
    """WebSocket client configuration."""
    url: str = "ws://localhost:8765"
    headers: Dict[str, str] = field(default_factory=dict)
    ping_interval: float = 20.0
    ping_timeout: float = 10.0
    reconnect: bool = True
    reconnect_interval: float = 2.0
    reconnect_max_interval: float = 60.0
    reconnect_backoff: float = 1.5
    max_reconnect_attempts: int = 50
    max_queue_size: int = 10000
    max_message_size: int = 16 * 1024 * 1024  # 16 MB
    ssl: bool = False
    subprotocols: List[str] = field(default_factory=list)
    auth_token: Optional[str] = None


@dataclass
class ConnectionStats:
    """Tracks connection statistics."""
    connected_at: Optional[float] = None
    disconnected_at: Optional[float] = None
    reconnect_count: int = 0
    messages_sent: int = 0
    messages_received: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    last_ping_latency: float = 0.0
    errors: int = 0


# ---------------------------------------------------------------------------
# Message Queue
# ---------------------------------------------------------------------------

class MessageQueue:
    """Priority-based async message queue with size limits."""

    def __init__(self, max_size: int = 10000):
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue(maxsize=max_size)
        self._pending: Dict[str, WSMessage] = {}
        self._dead_letter: deque = deque(maxlen=1000)

    async def put(self, message: WSMessage) -> bool:
        """Enqueue a message. Returns False if queue is full."""
        if self._queue.full():
            logger.warning("Message queue full, dropping oldest low-priority message")
            return False
        # Higher priority (larger number) = dequeued first. Negate for min-heap.
        await self._queue.put((-message.priority, message.timestamp, message))
        self._pending[message.id] = message
        return True

    async def get(self) -> WSMessage:
        """Dequeue the highest-priority message."""
        _, _, message = await self._queue.get()
        self._pending.pop(message.id, None)
        return message

    def mark_delivered(self, message_id: str) -> None:
        self._pending.pop(message_id, None)

    def mark_failed(self, message: WSMessage) -> None:
        message.retry_count += 1
        if message.retry_count >= message.max_retries:
            self._pending.pop(message.id, None)
            self._dead_letter.append(message)
            logger.warning("Message %s moved to dead-letter queue after %d retries", message.id, message.retry_count)

    async def requeue_pending(self) -> int:
        """Re-enqueue all pending messages (for reconnect recovery)."""
        count = 0
        pending = list(self._pending.values())
        self._pending.clear()
        for msg in pending:
            if not self._queue.full():
                await self._queue.put((-msg.priority, msg.timestamp, msg))
                self._pending[msg.id] = msg
                count += 1
        return count

    @property
    def size(self) -> int:
        return self._queue.qsize()

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def dead_letter_count(self) -> int:
        return len(self._dead_letter)


# ---------------------------------------------------------------------------
# Connection Pool
# ---------------------------------------------------------------------------

class WebSocketConnection:
    """Wraps a single WebSocket connection with metadata."""

    def __init__(self, conn_id: str, ws: Any, url: str):
        self.conn_id = conn_id
        self.ws = ws
        self.url = url
        self.state = WSState.CONNECTED
        self.stats = ConnectionStats(connected_at=time.time())
        self.tags: Set[str] = set()
        self.metadata: Dict[str, Any] = {}

    @property
    def is_alive(self) -> bool:
        return self.state == WSState.CONNECTED and self.ws is not None

    @property
    def uptime(self) -> float:
        if self.stats.connected_at is None:
            return 0.0
        return time.time() - self.stats.connected_at

    async def send(self, data: Union[str, bytes]) -> None:
        if not self.is_alive:
            raise ConnectionError(f"Connection {self.conn_id} is not alive")
        await self.ws.send(data)
        size = len(data) if isinstance(data, (str, bytes)) else len(str(data))
        self.stats.bytes_sent += size
        self.stats.messages_sent += 1

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.state = WSState.CLOSING
        try:
            await self.ws.close(code=code, reason=reason)
        except Exception:
            pass
        self.state = WSState.CLOSED
        self.stats.disconnected_at = time.time()


class ConnectionPool:
    """Pool of WebSocket connections with lifecycle management."""

    def __init__(self, max_connections: int = 10):
        self._max = max_connections
        self._connections: Dict[str, WebSocketConnection] = {}
        self._lock = asyncio.Lock()

    async def add(self, conn: WebSocketConnection) -> None:
        async with self._lock:
            if len(self._connections) >= self._max:
                # Evict oldest idle connection
                oldest = min(self._connections.values(), key=lambda c: c.uptime)
                await self.remove(oldest.conn_id)
            self._connections[conn.conn_id] = conn
            logger.info("Connection %s added to pool (pool size: %d)", conn.conn_id, len(self._connections))

    async def remove(self, conn_id: str) -> None:
        async with self._lock:
            conn = self._connections.pop(conn_id, None)
            if conn and conn.is_alive:
                await conn.close()
                logger.info("Connection %s removed from pool", conn_id)

    def get(self, conn_id: str) -> Optional[WebSocketConnection]:
        return self._connections.get(conn_id)

    def get_all(self) -> List[WebSocketConnection]:
        return list(self._connections.values())

    def get_alive(self) -> List[WebSocketConnection]:
        return [c for c in self._connections.values() if c.is_alive]

    async def broadcast(self, data: Union[str, bytes]) -> int:
        """Send data to all alive connections. Returns count of successful sends."""
        sent = 0
        for conn in list(self._connections.values()):
            if conn.is_alive:
                try:
                    await conn.send(data)
                    sent += 1
                except Exception as exc:
                    logger.error("Broadcast to %s failed: %s", conn.conn_id, exc)
                    await self.remove(conn.conn_id)
        return sent

    async def close_all(self) -> None:
        async with self._lock:
            for conn in list(self._connections.values()):
                try:
                    await conn.close()
                except Exception:
                    pass
            self._connections.clear()

    @property
    def size(self) -> int:
        return len(self._connections)

    @property
    def alive_count(self) -> int:
        return sum(1 for c in self._connections.values() if c.is_alive)


# ---------------------------------------------------------------------------
# WebSocket Client
# ---------------------------------------------------------------------------

class WebSocketClient:
    """
    Async WebSocket client with auto-reconnect, message queuing,
    heartbeat, event callbacks, and connection pooling.
    """

    def __init__(self, config: Optional[WSConfig] = None):
        self.config = config or WSConfig()
        self.state = WSState.DISCONNECTED
        self.stats = ConnectionStats()

        self._queue = MessageQueue(max_size=self.config.max_queue_size)
        self._pool = ConnectionPool()

        # Event callbacks: event_name -> list of handlers
        self._handlers: Dict[str, List[WSHandler]] = defaultdict(list)

        # Background tasks
        self._tasks: List[asyncio.Task] = []
        self._ws: Any = None  # active websocket reference
        self._conn_id: str = uuid.uuid4().hex[:8]
        self._reconnect_attempts: int = 0
        self._close_event = asyncio.Event()

    # ------------------------------------------------------------------
    # Event registration
    # ------------------------------------------------------------------

    def on(self, event: str, handler: WSHandler) -> None:
        """Register an event handler. Special events: 'open', 'close', 'message', 'error', 'reconnecting'."""
        self._handlers[event].append(handler)
        logger.debug("Registered handler for event '%s'", event)

    def off(self, event: str, handler: Optional[WSHandler] = None) -> None:
        """Remove handler(s) for an event."""
        if handler is None:
            self._handlers.pop(event, None)
        elif event in self._handlers:
            self._handlers[event] = [h for h in self._handlers[event] if h is not handler]

    async def _emit(self, event: str, data: Dict[str, Any]) -> None:
        """Emit an event to all registered handlers."""
        for handler in self._handlers.get(event, []):
            try:
                await handler(data)
            except Exception as exc:
                logger.error("Handler for '%s' failed: %s", event, exc)
        # Also emit to wildcard handlers
        for handler in self._handlers.get("*", []):
            try:
                await handler({"event": event, **data})
            except Exception as exc:
                logger.error("Wildcard handler failed: %s", exc)

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """Establish WebSocket connection and start background tasks."""
        try:
            import websockets
        except ImportError:
            raise ImportError("Install 'websockets' package: pip install websockets")

        self.state = WSState.CONNECTING
        self._close_event.clear()
        logger.info("Connecting to %s ...", self.config.url)

        try:
            extra_headers = dict(self.config.headers)
            if self.config.auth_token:
                extra_headers["Authorization"] = f"Bearer {self.config.auth_token}"

            self._ws = await websockets.connect(
                self.config.url,
                additional_headers=extra_headers if extra_headers else None,
                ping_interval=self.config.ping_interval,
                ping_timeout=self.config.ping_timeout,
                max_size=self.config.max_message_size,
                subprotocols=self.config.subprotocols or None,
                ssl=self.config.ssl,
            )
            self.state = WSState.CONNECTED
            self.stats.connected_at = time.time()
            self._reconnect_attempts = 0

            conn = WebSocketConnection(self._conn_id, self._ws, self.config.url)
            await self._pool.add(conn)

            await self._emit("open", {"conn_id": self._conn_id, "url": self.config.url})
            logger.info("Connected to %s (conn_id=%s)", self.config.url, self._conn_id)

            # Start background tasks
            self._tasks = [
                asyncio.create_task(self._receive_loop(), name="ws-recv"),
                asyncio.create_task(self._send_loop(), name="ws-send"),
                asyncio.create_task(self._heartbeat_loop(), name="ws-heartbeat"),
            ]

        except Exception as exc:
            self.state = WSState.DISCONNECTED
            self.stats.errors += 1
            await self._emit("error", {"error": str(exc), "phase": "connect"})
            logger.error("Connection failed: %s", exc)
            if self.config.reconnect:
                asyncio.create_task(self._schedule_reconnect())

    async def close(self, code: int = 1000, reason: str = "client closing") -> None:
        """Gracefully close the connection."""
        self.state = WSState.CLOSING
        self._close_event.set()

        for task in self._tasks:
            task.cancel()
        self._tasks.clear()

        if self._ws:
            try:
                await self._ws.close(code=code, reason=reason)
            except Exception:
                pass

        await self._pool.close_all()
        self.state = WSState.CLOSED
        await self._emit("close", {"code": code, "reason": reason})
        logger.info("Connection closed (code=%d, reason=%s)", code, reason)

    # ------------------------------------------------------------------
    # Reconnect logic
    # ------------------------------------------------------------------

    async def _schedule_reconnect(self) -> None:
        if not self.config.reconnect:
            return
        if self._reconnect_attempts >= self.config.max_reconnect_attempts:
            logger.error("Max reconnect attempts (%d) reached", self.config.max_reconnect_attempts)
            await self._emit("error", {"error": "max_reconnect_attempts_reached"})
            return

        self.state = WSState.RECONNECTING
        self._reconnect_attempts += 1
        delay = min(
            self.config.reconnect_interval * (self.config.reconnect_backoff ** (self._reconnect_attempts - 1)),
            self.config.reconnect_max_interval,
        )
        logger.info("Reconnecting in %.1fs (attempt %d/%d)", delay, self._reconnect_attempts, self.config.max_reconnect_attempts)
        await self._emit("reconnecting", {"attempt": self._reconnect_attempts, "delay": delay})
        self.stats.reconnect_count += 1

        await asyncio.sleep(delay)
        await self.connect()

        # Requeue pending messages after successful reconnect
        if self.state == WSState.CONNECTED:
            requeued = await self._queue.requeue_pending()
            if requeued:
                logger.info("Requeued %d pending messages after reconnect", requeued)

    # ------------------------------------------------------------------
    # Receive loop
    # ------------------------------------------------------------------

    async def _receive_loop(self) -> None:
        try:
            async for raw in self._ws:
                if self._close_event.is_set():
                    break
                self.stats.messages_received += 1
                size = len(raw) if isinstance(raw, (str, bytes)) else len(str(raw))
                self.stats.bytes_received += size

                conn = self._pool.get(self._conn_id)
                if conn:
                    conn.stats.messages_received += 1
                    conn.stats.bytes_received += size

                # Parse message
                msg_data: Any = raw
                msg_type = MessageType.TEXT
                if isinstance(raw, bytes):
                    msg_type = MessageType.BINARY
                else:
                    try:
                        msg_data = json.loads(raw)
                        msg_type = MessageType.JSON
                    except (json.JSONDecodeError, TypeError):
                        pass

                await self._emit("message", {
                    "data": msg_data,
                    "type": msg_type,
                    "raw": raw,
                    "conn_id": self._conn_id,
                })

        except Exception as exc:
            if not self._close_event.is_set():
                self.stats.errors += 1
                logger.error("Receive loop error: %s", exc)
                await self._emit("error", {"error": str(exc), "phase": "receive"})
                if self.config.reconnect:
                    await self._schedule_reconnect()

    # ------------------------------------------------------------------
    # Send loop
    # ------------------------------------------------------------------

    async def _send_loop(self) -> None:
        try:
            while not self._close_event.is_set():
                message = await self._queue.get()
                if self.state != WSState.CONNECTED or self._ws is None:
                    await self._queue.put(message)
                    await asyncio.sleep(0.1)
                    continue

                try:
                    payload: Union[str, bytes]
                    if message.msg_type == MessageType.BINARY and isinstance(message.data, bytes):
                        payload = message.data
                    elif message.msg_type == MessageType.JSON and isinstance(message.data, dict):
                        payload = json.dumps(message.data)
                    else:
                        payload = str(message.data)

                    await self._ws.send(payload)
                    self._queue.mark_delivered(message.id)
                    self.stats.messages_sent += 1
                    self.stats.bytes_sent += len(payload)

                except Exception as exc:
                    logger.error("Send failed for message %s: %s", message.id, exc)
                    self._queue.mark_failed(message)
                    self.stats.errors += 1
                    if self.config.reconnect and not self._close_event.is_set():
                        await self._schedule_reconnect()

        except asyncio.CancelledError:
            pass

    # ------------------------------------------------------------------
    # Heartbeat
    # ------------------------------------------------------------------

    async def _heartbeat_loop(self) -> None:
        try:
            while not self._close_event.is_set():
                await asyncio.sleep(self.config.ping_interval)
                if self.state != WSState.CONNECTED:
                    continue
                try:
                    start = time.time()
                    pong = await self._ws.ping()
                    await asyncio.wait_for(pong, timeout=self.config.ping_timeout)
                    latency = time.time() - start
                    self.stats.last_ping_latency = latency
                    conn = self._pool.get(self._conn_id)
                    if conn:
                        conn.stats.last_ping_latency = latency
                except Exception as exc:
                    logger.warning("Heartbeat failed: %s", exc)
                    if self.config.reconnect:
                        await self._schedule_reconnect()
        except asyncio.CancelledError:
            pass

    # ------------------------------------------------------------------
    # Public send API
    # ------------------------------------------------------------------

    async def send(self, data: Union[str, bytes, Dict[str, Any]], priority: int = 0, msg_type: Optional[MessageType] = None) -> str:
        """Enqueue a message for sending. Returns message ID."""
        if msg_type is None:
            if isinstance(data, bytes):
                msg_type = MessageType.BINARY
            elif isinstance(data, dict):
                msg_type = MessageType.JSON
            else:
                msg_type = MessageType.TEXT

        message = WSMessage(msg_type=msg_type, data=data, priority=priority)
        await self._queue.put(message)
        return message.id

    async def send_json(self, obj: Dict[str, Any], priority: int = 0) -> str:
        """Convenience: enqueue a JSON message."""
        return await self.send(obj, priority=priority, msg_type=MessageType.JSON)

    async def send_binary(self, data: bytes, priority: int = 0) -> str:
        """Convenience: enqueue a binary message."""
        return await self.send(data, priority=priority, msg_type=MessageType.BINARY)

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def get_stats(self) -> Dict[str, Any]:
        return {
            "state": self.state.value,
            "conn_id": self._conn_id,
            "reconnect_attempts": self._reconnect_attempts,
            "queue_size": self._queue.size,
            "pending_messages": self._queue.pending_count,
            "dead_letter_count": self._queue.dead_letter_count,
            "pool_size": self._pool.size,
            "messages_sent": self.stats.messages_sent,
            "messages_received": self.stats.messages_received,
            "bytes_sent": self.stats.bytes_sent,
            "bytes_received": self.stats.bytes_received,
            "last_ping_latency_ms": round(self.stats.last_ping_latency * 1000, 2),
            "errors": self.stats.errors,
        }
