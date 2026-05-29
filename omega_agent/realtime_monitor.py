"""
Real-time Monitor - Live performance metrics, error tracking, browser state streaming,
action replay, and dashboard WebSocket feed.
"""

import asyncio
import json
import logging
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

MetricValue = float


class MetricType(Enum):
    """Types of tracked metrics."""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    RATE = "rate"


class Severity(Enum):
    """Error severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class MetricSample:
    """A single metric data point."""
    name: str
    value: MetricValue
    metric_type: MetricType
    timestamp: float = field(default_factory=time.time)
    labels: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "type": self.metric_type.value,
            "timestamp": self.timestamp,
            "labels": self.labels,
        }


@dataclass
class ErrorRecord:
    """A tracked error."""
    error_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    message: str = ""
    category: str = "general"
    severity: Severity = Severity.MEDIUM
    source: str = ""
    timestamp: float = field(default_factory=time.time)
    context: Dict[str, Any] = field(default_factory=dict)
    stacktrace: str = ""
    count: int = 1
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    resolved: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error_id": self.error_id,
            "message": self.message,
            "category": self.category,
            "severity": self.severity.value,
            "source": self.source,
            "timestamp": self.timestamp,
            "context": self.context,
            "stacktrace": self.stacktrace,
            "count": self.count,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "resolved": self.resolved,
        }


@dataclass
class BrowserState:
    """Snapshot of browser state."""
    url: str = ""
    title: str = ""
    page_loaded: bool = False
    tab_count: int = 0
    active_tab_index: int = 0
    viewport_width: int = 1920
    viewport_height: int = 1080
    cookies: int = 0
    local_storage_items: int = 0
    console_errors: int = 0
    network_requests_pending: int = 0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "page_loaded": self.page_loaded,
            "tab_count": self.tab_count,
            "active_tab_index": self.active_tab_index,
            "viewport": {"width": self.viewport_width, "height": self.viewport_height},
            "cookies": self.cookies,
            "local_storage_items": self.local_storage_items,
            "console_errors": self.console_errors,
            "network_requests_pending": self.network_requests_pending,
            "timestamp": self.timestamp,
        }


@dataclass
class ActionRecord:
    """A recorded browser action for replay."""
    action_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    action_type: str = ""
    parameters: Dict[str, Any] = field(default_factory=dict)
    result: Optional[Dict[str, Any]] = None
    success: bool = True
    duration_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)
    screenshot_before: Optional[str] = None  # base64
    screenshot_after: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_id": self.action_id,
            "action_type": self.action_type,
            "parameters": self.parameters,
            "result": self.result,
            "success": self.success,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp,
        }


@dataclass
class MonitorConfig:
    """Configuration for the real-time monitor."""
    metrics_retention: int = 10000
    error_retention: int = 5000
    action_history_size: int = 2000
    state_history_size: int = 500
    metrics_flush_interval: float = 5.0
    enable_action_replay: bool = True
    enable_screenshots: bool = False


# ---------------------------------------------------------------------------
# Metric Collector
# ---------------------------------------------------------------------------

class MetricCollector:
    """Collects, stores, and aggregates time-series metrics."""

    def __init__(self, retention: int = 10000):
        self._retention = retention
        self._metrics: Dict[str, deque] = defaultdict(lambda: deque(maxlen=retention))
        self._gauges: Dict[str, MetricValue] = {}
        self._counters: Dict[str, MetricValue] = defaultdict(float)
        self._rates: Dict[str, List[Tuple[float, float]]] = defaultdict(list)  # (timestamp, value) pairs

    def increment(self, name: str, value: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        """Increment a counter metric."""
        key = self._metric_key(name, labels)
        self._counters[key] += value
        sample = MetricSample(name=name, value=self._counters[key], metric_type=MetricType.COUNTER, labels=labels or {})
        self._metrics[key].append(sample)

    def gauge(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        """Set a gauge metric."""
        key = self._metric_key(name, labels)
        self._gauges[key] = value
        sample = MetricSample(name=name, value=value, metric_type=MetricType.GAUGE, labels=labels or {})
        self._metrics[key].append(sample)

    def histogram(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        """Record a histogram sample."""
        key = self._metric_key(name, labels)
        sample = MetricSample(name=name, value=value, metric_type=MetricType.HISTOGRAM, labels=labels or {})
        self._metrics[key].append(sample)

    def rate(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        """Record a rate sample (value per unit time)."""
        key = self._metric_key(name, labels)
        now = time.time()
        self._rates[key].append((now, value))
        # Trim old entries (> 60s)
        cutoff = now - 60
        self._rates[key] = [(t, v) for t, v in self._rates[key] if t >= cutoff]
        sample = MetricSample(name=name, value=value, metric_type=MetricType.RATE, labels=labels or {})
        self._metrics[key].append(sample)

    def get_latest(self, name: str, labels: Optional[Dict[str, str]] = None) -> Optional[MetricSample]:
        key = self._metric_key(name, labels)
        samples = self._metrics.get(key)
        if samples:
            return samples[-1]
        return None

    def get_series(self, name: str, labels: Optional[Dict[str, str]] = None, limit: int = 100) -> List[Dict[str, Any]]:
        key = self._metric_key(name, labels)
        samples = list(self._metrics.get(key, []))[-limit:]
        return [s.to_dict() for s in samples]

    def get_counter(self, name: str, labels: Optional[Dict[str, str]] = None) -> float:
        return self._counters.get(self._metric_key(name, labels), 0.0)

    def get_gauge(self, name: str, labels: Optional[Dict[str, str]] = None) -> Optional[float]:
        return self._gauges.get(self._metric_key(name, labels))

    def get_rate_per_second(self, name: str, labels: Optional[Dict[str, str]] = None) -> float:
        """Calculate events per second over the last 60 seconds."""
        key = self._metric_key(name, labels)
        entries = self._rates.get(key, [])
        if len(entries) < 2:
            return 0.0
        duration = entries[-1][0] - entries[0][0]
        if duration <= 0:
            return 0.0
        total = sum(v for _, v in entries)
        return total / duration

    def get_all_metrics(self) -> Dict[str, Any]:
        """Return a summary of all tracked metrics."""
        summary: Dict[str, Any] = {}
        for key, samples in self._metrics.items():
            if not samples:
                continue
            last = samples[-1]
            values = [s.value for s in samples]
            summary[key] = {
                "name": last.name,
                "type": last.metric_type.value,
                "labels": last.labels,
                "latest": last.value,
                "min": min(values),
                "max": max(values),
                "avg": sum(values) / len(values),
                "count": len(values),
            }
        return summary

    @staticmethod
    def _metric_key(name: str, labels: Optional[Dict[str, str]]) -> str:
        if not labels:
            return name
        label_str = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        return f"{name}{{{label_str}}}"


# ---------------------------------------------------------------------------
# Error Tracker
# ---------------------------------------------------------------------------

class ErrorTracker:
    """Tracks, aggregates, and reports errors."""

    def __init__(self, retention: int = 5000):
        self._retention = retention
        self._errors: deque = deque(maxlen=retention)
        self._active: Dict[str, ErrorRecord] = {}  # error_id -> record
        self._by_category: Dict[str, List[ErrorRecord]] = defaultdict(list)

    def record(
        self,
        message: str,
        category: str = "general",
        severity: Severity = Severity.MEDIUM,
        source: str = "",
        context: Optional[Dict[str, Any]] = None,
        stacktrace: str = "",
    ) -> ErrorRecord:
        """Record an error, deduplicating by message+category."""
        # Check for duplicate
        for rec in self._active.values():
            if rec.message == message and rec.category == category and not rec.resolved:
                rec.count += 1
                rec.last_seen = time.time()
                if context:
                    rec.context.update(context)
                return rec

        record = ErrorRecord(
            message=message,
            category=category,
            severity=severity,
            source=source,
            context=context or {},
            stacktrace=stacktrace,
        )
        self._errors.append(record)
        self._active[record.error_id] = record
        self._by_category[category].append(record)
        return record

    def resolve(self, error_id: str) -> bool:
        """Mark an error as resolved."""
        rec = self._active.get(error_id)
        if rec:
            rec.resolved = True
            return True
        return False

    def get_active(self, severity: Optional[Severity] = None) -> List[Dict[str, Any]]:
        """Get unresolved errors, optionally filtered by severity."""
        errors = [r for r in self._active.values() if not r.resolved]
        if severity:
            errors = [r for r in errors if r.severity == severity]
        return [r.to_dict() for r in sorted(errors, key=lambda r: r.timestamp, reverse=True)]

    def get_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in list(self._errors)[-limit:]]

    def get_by_category(self, category: str) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self._by_category.get(category, [])[-100:]]

    def get_summary(self) -> Dict[str, Any]:
        active = [r for r in self._active.values() if not r.resolved]
        by_severity = defaultdict(int)
        for r in active:
            by_severity[r.severity.value] += 1
        return {
            "total_recorded": len(self._errors),
            "active_count": len(active),
            "by_severity": dict(by_severity),
            "by_category": {cat: len(recs) for cat, recs in self._by_category.items()},
        }

    def clear(self) -> None:
        self._errors.clear()
        self._active.clear()
        self._by_category.clear()


# ---------------------------------------------------------------------------
# Action Recorder
# ---------------------------------------------------------------------------

class ActionRecorder:
    """Records browser actions for replay and analysis."""

    def __init__(self, max_history: int = 2000, enable_screenshots: bool = False):
        self._max_history = max_history
        self._enable_screenshots = enable_screenshots
        self._actions: deque = deque(maxlen=max_history)
        self._pending: Optional[ActionRecord] = None

    def start_action(self, action_type: str, parameters: Dict[str, Any]) -> ActionRecord:
        """Begin recording an action."""
        record = ActionRecord(action_type=action_type, parameters=parameters)
        self._pending = record
        return record

    def finish_action(self, record: ActionRecord, result: Optional[Dict[str, Any]] = None, success: bool = True, duration_ms: float = 0.0) -> None:
        """Finish recording an action."""
        record.result = result
        record.success = success
        record.duration_ms = duration_ms
        self._actions.append(record)
        self._pending = None

    def record_action(self, action_type: str, parameters: Dict[str, Any], result: Optional[Dict[str, Any]] = None, success: bool = True, duration_ms: float = 0.0) -> ActionRecord:
        """Record a complete action in one call."""
        record = ActionRecord(
            action_type=action_type,
            parameters=parameters,
            result=result,
            success=success,
            duration_ms=duration_ms,
        )
        self._actions.append(record)
        return record

    def get_history(self, limit: int = 100, action_type: Optional[str] = None) -> List[Dict[str, Any]]:
        actions = list(self._actions)
        if action_type:
            actions = [a for a in actions if a.action_type == action_type]
        return [a.to_dict() for a in actions[-limit:]]

    def get_last(self, n: int = 10) -> List[Dict[str, Any]]:
        return [a.to_dict() for a in list(self._actions)[-n:]]

    def get_replay_data(self, start_time: Optional[float] = None, end_time: Optional[float] = None) -> List[Dict[str, Any]]:
        """Get action data formatted for replay."""
        actions = list(self._actions)
        if start_time:
            actions = [a for a in actions if a.timestamp >= start_time]
        if end_time:
            actions = [a for a in actions if a.timestamp <= end_time]
        return [a.to_dict() for a in actions]

    def clear(self) -> None:
        self._actions.clear()


# ---------------------------------------------------------------------------
# Dashboard Feed
# ---------------------------------------------------------------------------

class DashboardFeed:
    """
    Aggregates monitor data and pushes it to connected WebSocket dashboard clients.
    Compatible with WebSocketServer or standalone use.
    """

    def __init__(self, push_interval: float = 1.0):
        self._push_interval = push_interval
        self._clients: Dict[str, Any] = {}  # client_id -> websocket
        self._subscribed_channels: Dict[str, Set[str]] = defaultdict(set)  # channel -> client_ids
        self._running = False
        self._task: Optional[asyncio.Task] = None

    def register_client(self, client_id: str, ws: Any, channels: Optional[List[str]] = None) -> None:
        """Register a dashboard client."""
        self._clients[client_id] = ws
        for ch in (channels or ["metrics", "errors", "state", "actions"]):
            self._subscribed_channels[ch].add(client_id)
        logger.info("Dashboard client %s registered", client_id)

    def unregister_client(self, client_id: str) -> None:
        self._clients.pop(client_id, None)
        for subs in self._subscribed_channels.values():
            subs.discard(client_id)
        logger.info("Dashboard client %s unregistered", client_id)

    async def push_to_clients(self, channel: str, data: Dict[str, Any]) -> int:
        """Push data to clients subscribed to a channel."""
        payload = json.dumps({"channel": channel, "data": data, "timestamp": time.time()})
        subscribers = self._subscribed_channels.get(channel, set())
        sent = 0
        for cid in list(subscribers):
            ws = self._clients.get(cid)
            if ws:
                try:
                    await ws.send(payload)
                    sent += 1
                except Exception:
                    self.unregister_client(cid)
        return sent

    async def start_auto_push(
        self,
        metrics_collector: MetricCollector,
        error_tracker: ErrorTracker,
        state_provider: Optional[Callable[[], BrowserState]] = None,
        action_recorder: Optional[ActionRecorder] = None,
    ) -> None:
        """Start periodic auto-push of all monitor data."""
        self._running = True

        async def _push_loop():
            while self._running:
                try:
                    # Push metrics
                    await self.push_to_clients("metrics", metrics_collector.get_all_metrics())

                    # Push errors
                    await self.push_to_clients("errors", error_tracker.get_summary())

                    # Push browser state
                    if state_provider:
                        state = state_provider()
                        if asyncio.iscoroutine(state):
                            state = await state
                        await self.push_to_clients("state", state.to_dict())

                    # Push recent actions
                    if action_recorder:
                        await self.push_to_clients("actions", {"recent": action_recorder.get_last(20)})

                except Exception as exc:
                    logger.error("Dashboard push error: %s", exc)

                await asyncio.sleep(self._push_interval)

        self._task = asyncio.create_task(_push_loop())

    def stop_auto_push(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            self._task = None


# ---------------------------------------------------------------------------
# Real-time Monitor
# ---------------------------------------------------------------------------

class RealtimeMonitor:
    """
    Central real-time monitoring system combining metrics, error tracking,
    browser state, action recording, and dashboard feed.
    """

    def __init__(self, config: Optional[MonitorConfig] = None):
        self.config = config or MonitorConfig()

        self.metrics = MetricCollector(retention=self.config.metrics_retention)
        self.errors = ErrorTracker(retention=self.config.error_retention)
        self.actions = ActionRecorder(
            max_history=self.config.action_history_size,
            enable_screenshots=self.config.enable_screenshots,
        )
        self.dashboard = DashboardFeed()

        self._state_history: deque = deque(maxlen=self.config.state_history_size)
        self._current_state: Optional[BrowserState] = None

    # ------------------------------------------------------------------
    # Browser state
    # ------------------------------------------------------------------

    def update_state(self, state: BrowserState) -> None:
        """Record a new browser state snapshot."""
        self._current_state = state
        self._state_history.append(state)

    def update_state_dict(self, **kwargs: Any) -> None:
        """Update current state from keyword arguments."""
        if self._current_state is None:
            self._current_state = BrowserState()
        for k, v in kwargs.items():
            if hasattr(self._current_state, k):
                setattr(self._current_state, k, v)
        self._current_state.timestamp = time.time()
        self._state_history.append(self._current_state)

    def get_current_state(self) -> Optional[Dict[str, Any]]:
        if self._current_state:
            return self._current_state.to_dict()
        return None

    def get_state_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        return [s.to_dict() for s in list(self._state_history)[-limit:]]

    # ------------------------------------------------------------------
    # Convenience metric shortcuts
    # ------------------------------------------------------------------

    def track_duration(self, name: str, duration_ms: float, labels: Optional[Dict[str, str]] = None) -> None:
        """Record a duration metric."""
        self.metrics.histogram(name, duration_ms, labels)

    def track_counter(self, name: str, value: float = 1.0, labels: Optional[Dict[str, str]] = None) -> None:
        self.metrics.increment(name, value, labels)

    def track_gauge(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        self.metrics.gauge(name, value, labels)

    def track_error(self, message: str, category: str = "general", severity: Severity = Severity.MEDIUM, **kwargs: Any) -> ErrorRecord:
        self.metrics.increment("errors_total", labels={"category": category, "severity": severity.value})
        return self.errors.record(message=message, category=category, severity=severity, **kwargs)

    # ------------------------------------------------------------------
    # Action recording helpers
    # ------------------------------------------------------------------

    def record_action(self, action_type: str, parameters: Dict[str, Any], **kwargs: Any) -> ActionRecord:
        return self.actions.record_action(action_type, parameters, **kwargs)

    def get_action_history(self, limit: int = 100, action_type: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.actions.get_history(limit=limit, action_type=action_type)

    def get_replay_data(self, start_time: Optional[float] = None, end_time: Optional[float] = None) -> List[Dict[str, Any]]:
        return self.actions.get_replay_data(start_time=start_time, end_time=end_time)

    # ------------------------------------------------------------------
    # Dashboard integration
    # ------------------------------------------------------------------

    async def start_dashboard(self, push_interval: float = 1.0) -> None:
        """Start the auto-push dashboard feed."""
        self.dashboard._push_interval = push_interval
        await self.dashboard.start_auto_push(
            metrics_collector=self.metrics,
            error_tracker=self.errors,
            state_provider=lambda: self._current_state,
            action_recorder=self.actions,
        )

    def stop_dashboard(self) -> None:
        self.dashboard.stop_auto_push()

    # ------------------------------------------------------------------
    # Snapshot / report
    # ------------------------------------------------------------------

    def get_full_report(self) -> Dict[str, Any]:
        """Generate a complete monitoring report."""
        return {
            "timestamp": time.time(),
            "metrics": self.metrics.get_all_metrics(),
            "errors": self.errors.get_summary(),
            "current_state": self.get_current_state(),
            "recent_actions": self.actions.get_last(20),
            "state_history_count": len(self._state_history),
        }

    def reset(self) -> None:
        """Reset all monitoring data."""
        self.metrics = MetricCollector(retention=self.config.metrics_retention)
        self.errors = ErrorTracker(retention=self.config.error_retention)
        self.actions = ActionRecorder(
            max_history=self.config.action_history_size,
            enable_screenshots=self.config.enable_screenshots,
        )
        self._state_history.clear()
        self._current_state = None
