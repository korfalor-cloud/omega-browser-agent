"""
Event System - Event-driven architecture with emitter pattern, async handlers,
event filtering, wildcard subscriptions, event replay, and persistence.
"""

import asyncio
import json
import logging
import os
import re
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional, Pattern, Set, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

EventHandler = Callable[["Event"], Coroutine[Any, Any, None]]
SyncEventHandler = Callable[["Event"], None]
AnyHandler = Union[EventHandler, SyncEventHandler]


class EventPriority(Enum):
    """Handler execution priority."""
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3
    BACKGROUND = 4


@dataclass
class Event:
    """Represents a system event."""
    name: str
    data: Dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    source: str = ""
    tags: Set[str] = field(default_factory=set)
    propagation_stopped: bool = False

    def stop_propagation(self) -> None:
        """Prevent subsequent handlers from being called."""
        self.propagation_stopped = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "name": self.name,
            "data": self.data,
            "timestamp": self.timestamp,
            "source": self.source,
            "tags": sorted(self.tags),
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Event":
        return cls(
            name=d["name"],
            data=d.get("data", {}),
            event_id=d.get("event_id", uuid.uuid4().hex[:12]),
            timestamp=d.get("timestamp", time.time()),
            source=d.get("source", ""),
            tags=set(d.get("tags", [])),
        )


@dataclass
class Subscription:
    """Represents a handler subscription."""
    subscription_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    pattern: str = ""  # exact name or glob pattern (e.g. "browser.*", "*.error")
    handler: AnyHandler = None
    priority: EventPriority = EventPriority.NORMAL
    once: bool = False  # auto-unsubscribe after first fire
    filter_fn: Optional[Callable[[Event], bool]] = None  # return True to allow event through
    _compiled_pattern: Optional[Pattern] = field(default=None, repr=False)

    def matches(self, event_name: str) -> bool:
        """Check if event name matches this subscription's pattern."""
        pat = self.pattern
        # Exact match
        if pat == event_name:
            return True
        # Wildcard: "browser.*" or "*"
        if "*" in pat or "?" in pat:
            regex = pat.replace(".", r"\.").replace("*", ".*").replace("?", ".")
            if self._compiled_pattern is None or self._compiled_pattern.pattern != regex:
                self._compiled_pattern = re.compile(f"^{regex}$")
            return self._compiled_pattern.match(event_name) is not None
        return False


@dataclass
class EventBusConfig:
    """Configuration for the event bus."""
    max_history: int = 10000
    persistence_path: Optional[str] = None  # if set, events are saved here
    persist_events: bool = False
    replay_on_start: bool = False
    max_handlers_per_event: int = 100
    handler_timeout: float = 30.0  # seconds
    enable_metrics: bool = True


@dataclass
class EventBusMetrics:
    """Metrics for the event bus."""
    events_emitted: int = 0
    handlers_called: int = 0
    handler_errors: int = 0
    subscriptions_active: int = 0
    avg_handler_time_ms: float = 0.0
    _handler_times: List[float] = field(default_factory=list, repr=False)

    def record_handler_time(self, elapsed_ms: float) -> None:
        self._handler_times.append(elapsed_ms)
        # Keep last 1000 for rolling average
        if len(self._handler_times) > 1000:
            self._handler_times = self._handler_times[-1000:]
        self.avg_handler_time_ms = sum(self._handler_times) / len(self._handler_times)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "events_emitted": self.events_emitted,
            "handlers_called": self.handlers_called,
            "handler_errors": self.handler_errors,
            "subscriptions_active": self.subscriptions_active,
            "avg_handler_time_ms": round(self.avg_handler_time_ms, 3),
        }


# ---------------------------------------------------------------------------
# Event Persistence
# ---------------------------------------------------------------------------

class EventPersistence:
    """Persist events to disk for replay and auditing."""

    def __init__(self, path: str, max_events: int = 10000):
        self._path = Path(path)
        self._path.mkdir(parents=True, exist_ok=True)
        self._file = self._path / "events.jsonl"
        self._max_events = max_events

    def save(self, event: Event) -> None:
        """Append an event to the persistence log."""
        try:
            with open(self._file, "a") as f:
                f.write(json.dumps(event.to_dict()) + "\n")
        except Exception as exc:
            logger.error("Failed to persist event %s: %s", event.event_id, exc)

    def load_all(self) -> List[Event]:
        """Load all persisted events."""
        events: List[Event] = []
        if not self._file.exists():
            return events
        try:
            with open(self._file, "r") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        events.append(Event.from_dict(json.loads(line)))
        except Exception as exc:
            logger.error("Failed to load persisted events: %s", exc)
        return events

    def load_since(self, since_timestamp: float) -> List[Event]:
        """Load events newer than the given timestamp."""
        return [e for e in self.load_all() if e.timestamp >= since_timestamp]

    def clear(self) -> None:
        """Remove the persistence file."""
        if self._file.exists():
            self._file.unlink()

    def trim(self) -> None:
        """Trim the log to max_events."""
        events = self.load_all()
        if len(events) > self._max_events:
            events = events[-self._max_events:]
            with open(self._file, "w") as f:
                for e in events:
                    f.write(json.dumps(e.to_dict()) + "\n")


# ---------------------------------------------------------------------------
# Event Bus
# ---------------------------------------------------------------------------

class EventBus:
    """
    Central event bus with pub/sub, wildcard subscriptions, filtering,
    replay, and optional persistence.
    """

    def __init__(self, config: Optional[EventBusConfig] = None):
        self.config = config or EventBusConfig()
        self._subscriptions: Dict[str, Subscription] = {}
        self._history: deque = deque(maxlen=self.config.max_history)
        self._metrics = EventBusMetrics()
        self._lock = asyncio.Lock()

        # Persistence
        self._persistence: Optional[EventPersistence] = None
        if self.config.persist_events and self.config.persistence_path:
            self._persistence = EventPersistence(self.config.persistence_path)
            if self.config.replay_on_start:
                asyncio.get_event_loop().create_task(self._replay_persisted())

    # ------------------------------------------------------------------
    # Subscription
    # ------------------------------------------------------------------

    async def on(
        self,
        pattern: str,
        handler: AnyHandler,
        priority: EventPriority = EventPriority.NORMAL,
        once: bool = False,
        filter_fn: Optional[Callable[[Event], bool]] = None,
    ) -> str:
        """
        Subscribe to events matching a pattern.

        Patterns support wildcards: "browser.*", "*.error", "*".
        Returns subscription ID.
        """
        sub = Subscription(
            pattern=pattern,
            handler=handler,
            priority=priority,
            once=once,
            filter_fn=filter_fn,
        )
        async with self._lock:
            self._subscriptions[sub.subscription_id] = sub
            self._metrics.subscriptions_active = len(self._subscriptions)
        logger.debug("Subscription %s registered for pattern '%s'", sub.subscription_id, pattern)
        return sub.subscription_id

    async def once(self, pattern: str, handler: AnyHandler, priority: EventPriority = EventPriority.NORMAL) -> str:
        """Subscribe to a single occurrence of a matching event."""
        return await self.on(pattern, handler, priority=priority, once=True)

    async def off(self, subscription_id: str) -> bool:
        """Unsubscribe by subscription ID."""
        async with self._lock:
            removed = self._subscriptions.pop(subscription_id, None)
            if removed:
                self._metrics.subscriptions_active = len(self._subscriptions)
                logger.debug("Subscription %s removed", subscription_id)
                return True
            return False

    async def off_pattern(self, pattern: str) -> int:
        """Remove all subscriptions matching a pattern. Returns count removed."""
        async with self._lock:
            to_remove = [sid for sid, sub in self._subscriptions.items() if sub.pattern == pattern]
            for sid in to_remove:
                del self._subscriptions[sid]
            self._metrics.subscriptions_active = len(self._subscriptions)
            return len(to_remove)

    async def off_all(self) -> None:
        """Remove all subscriptions."""
        async with self._lock:
            self._subscriptions.clear()
            self._metrics.subscriptions_active = 0

    def list_subscriptions(self) -> List[Dict[str, Any]]:
        return [
            {
                "subscription_id": sub.subscription_id,
                "pattern": sub.pattern,
                "priority": sub.priority.name,
                "once": sub.once,
                "has_filter": sub.filter_fn is not None,
            }
            for sub in self._subscriptions.values()
        ]

    # ------------------------------------------------------------------
    # Emitting
    # ------------------------------------------------------------------

    async def emit(self, event_name: str, data: Optional[Dict[str, Any]] = None, source: str = "", tags: Optional[Set[str]] = None) -> Event:
        """Emit an event and invoke all matching handlers."""
        event = Event(name=event_name, data=data or {}, source=source, tags=tags or set())
        return await self._dispatch(event)

    async def emit_event(self, event: Event) -> Event:
        """Emit a pre-built Event object."""
        return await self._dispatch(event)

    async def _dispatch(self, event: Event) -> Event:
        """Internal dispatch logic."""
        self._metrics.events_emitted += 1
        self._history.append(event)

        # Persist if configured
        if self._persistence:
            self._persistence.save(event)

        # Collect matching subscriptions sorted by priority
        matching: List[Subscription] = []
        async with self._lock:
            for sub in self._subscriptions.values():
                if sub.matches(event.name):
                    # Apply filter
                    if sub.filter_fn is not None:
                        try:
                            if not sub.filter_fn(event):
                                continue
                        except Exception:
                            continue
                    matching.append(sub)

        matching.sort(key=lambda s: s.priority.value)

        # Track 'once' subscriptions to remove
        once_ids: List[str] = []

        for sub in matching:
            if event.propagation_stopped:
                break

            try:
                start = time.time()
                result = sub.handler(event)
                # Await if coroutine
                if asyncio.iscoroutine(result):
                    await asyncio.wait_for(result, timeout=self.config.handler_timeout)
                elapsed_ms = (time.time() - start) * 1000

                self._metrics.handlers_called += 1
                self._metrics.record_handler_time(elapsed_ms)

            except asyncio.TimeoutError:
                self._metrics.handler_errors += 1
                logger.error("Handler %s timed out for event '%s'", sub.subscription_id, event.name)
            except Exception as exc:
                self._metrics.handler_errors += 1
                logger.error("Handler %s error for event '%s': %s", sub.subscription_id, event.name, exc)

            if sub.once:
                once_ids.append(sub.subscription_id)

        # Remove once-fired subscriptions
        for sid in once_ids:
            await self.off(sid)

        return event

    # ------------------------------------------------------------------
    # Replay
    # ------------------------------------------------------------------

    async def replay(self, events: Optional[List[Event]] = None, since: Optional[float] = None, speed: float = 1.0) -> int:
        """
        Replay events through the bus.

        - If *events* is provided, replay those.
        - If *since* is provided, replay history from that timestamp.
        - *speed* controls replay speed (1.0 = real-time, 2.0 = double speed).
        Returns count of events replayed.
        """
        if events is None:
            if since is not None:
                events = [e for e in self._history if e.timestamp >= since]
            else:
                events = list(self._history)

        count = 0
        prev_ts: Optional[float] = None
        for event in events:
            if prev_ts is not None and speed > 0:
                delay = (event.timestamp - prev_ts) / speed
                if delay > 0:
                    await asyncio.sleep(delay)
            prev_ts = event.timestamp
            # Re-dispatch but do not re-persist
            old_persist = self._persistence
            self._persistence = None
            try:
                await self._dispatch(event)
            finally:
                self._persistence = old_persist
            count += 1

        return count

    async def replay_persisted(self, since: Optional[float] = None, speed: float = 1.0) -> int:
        """Replay events from persistence storage."""
        if not self._persistence:
            logger.warning("Persistence not configured, cannot replay")
            return 0
        events = self._persistence.load_since(since) if since else self._persistence.load_all()
        return await self.replay(events=events, speed=speed)

    async def _replay_persisted(self) -> None:
        """Auto-replay persisted events on startup."""
        count = await self.replay_persisted()
        if count:
            logger.info("Replayed %d persisted events", count)

    # ------------------------------------------------------------------
    # History and metrics
    # ------------------------------------------------------------------

    def get_history(self, event_name: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent event history, optionally filtered by name."""
        events = list(self._history)
        if event_name:
            events = [e for e in events if e.name == event_name]
        return [e.to_dict() for e in events[-limit:]]

    def get_metrics(self) -> Dict[str, Any]:
        return self._metrics.to_dict()

    def clear_history(self) -> None:
        self._history.clear()


# ---------------------------------------------------------------------------
# Convenience: global default bus
# ---------------------------------------------------------------------------

_default_bus: Optional[EventBus] = None


def get_event_bus(config: Optional[EventBusConfig] = None) -> EventBus:
    """Get or create the global EventBus singleton."""
    global _default_bus
    if _default_bus is None:
        _default_bus = EventBus(config)
    return _default_bus


# ---------------------------------------------------------------------------
# Decorator helper
# ---------------------------------------------------------------------------

def event_handler(bus: EventBus, pattern: str, priority: EventPriority = EventPriority.NORMAL):
    """
    Decorator to register a function as an event handler::

        @event_handler(bus, "browser.navigate")
        async def on_navigate(event: Event):
            print(event.data["url"])
    """
    def decorator(func: AnyHandler):
        bus._subscriptions[uuid.uuid4().hex[:8]] = Subscription(
            pattern=pattern,
            handler=func,
            priority=priority,
        )
        return func
    return decorator
