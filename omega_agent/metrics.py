"""
Omega Browser Agent - Metrics Collection

Counters, gauges, histograms with Prometheus-compatible export,
in-memory storage, and periodic export support.
"""

import logging
import math
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Metric types
# ---------------------------------------------------------------------------


class Counter:
    """Monotonically increasing counter (e.g. requests, errors)."""

    def __init__(self, name: str, description: str = "", labels: Optional[List[str]] = None):
        self.name = name
        self.description = description
        self.labels = labels or []
        self._values: Dict[str, float] = defaultdict(float)
        self._lock = threading.Lock()

    def inc(self, value: float = 1.0, **label_values: str) -> None:
        if value < 0:
            raise ValueError("Counter can only be incremented by non-negative values")
        key = self._make_key(label_values)
        with self._lock:
            self._values[key] += value

    def get(self, **label_values: str) -> float:
        key = self._make_key(label_values)
        with self._lock:
            return self._values.get(key, 0.0)

    def items(self) -> List[Tuple[Dict[str, str], float]]:
        with self._lock:
            return [(self._parse_key(k), v) for k, v in self._values.items()]

    def reset(self) -> None:
        with self._lock:
            self._values.clear()

    def _make_key(self, label_values: Dict[str, str]) -> str:
        if not self.labels:
            return ""
        return "|".join(f"{k}={label_values.get(k, '')}" for k in self.labels)

    def _parse_key(self, key: str) -> Dict[str, str]:
        if not key:
            return {}
        return dict(part.split("=", 1) for part in key.split("|"))


class Gauge:
    """Gauge that can go up and down (e.g. active connections, queue size)."""

    def __init__(self, name: str, description: str = "", labels: Optional[List[str]] = None):
        self.name = name
        self.description = description
        self.labels = labels or []
        self._values: Dict[str, float] = defaultdict(float)
        self._lock = threading.Lock()

    def set(self, value: float, **label_values: str) -> None:
        key = self._make_key(label_values)
        with self._lock:
            self._values[key] = value

    def inc(self, value: float = 1.0, **label_values: str) -> None:
        key = self._make_key(label_values)
        with self._lock:
            self._values[key] += value

    def dec(self, value: float = 1.0, **label_values: str) -> None:
        self.inc(-value, **label_values)

    def get(self, **label_values: str) -> float:
        key = self._make_key(label_values)
        with self._lock:
            return self._values.get(key, 0.0)

    def items(self) -> List[Tuple[Dict[str, str], float]]:
        with self._lock:
            return [(self._parse_key(k), v) for k, v in self._values.items()]

    def reset(self) -> None:
        with self._lock:
            self._values.clear()

    def _make_key(self, label_values: Dict[str, str]) -> str:
        if not self.labels:
            return ""
        return "|".join(f"{k}={label_values.get(k, '')}" for k in self.labels)

    def _parse_key(self, key: str) -> Dict[str, str]:
        if not key:
            return {}
        return dict(part.split("=", 1) for part in key.split("|"))


class Histogram:
    """Histogram for distributions (e.g. request latency, response sizes)."""

    DEFAULT_BUCKETS = (
        0.005, 0.01, 0.025, 0.05, 0.075,
        0.1, 0.25, 0.5, 0.75,
        1.0, 2.5, 5.0, 7.5,
        10.0, 25.0, 50.0, 75.0,
        100.0, 250.0, 500.0, 750.0,
        1000.0, float("inf"),
    )

    def __init__(
        self,
        name: str,
        description: str = "",
        labels: Optional[List[str]] = None,
        buckets: Optional[Tuple[float, ...]] = None,
    ):
        self.name = name
        self.description = description
        self.labels = labels or []
        self.buckets = buckets or self.DEFAULT_BUCKETS
        self._lock = threading.Lock()
        # Per-label-key data: (bucket_counts, sum, count)
        self._data: Dict[str, Tuple[List[float], float, int]] = {}

    def observe(self, value: float, **label_values: str) -> None:
        key = self._make_key(label_values)
        with self._lock:
            if key not in self._data:
                self._data[key] = ([0.0] * len(self.buckets), 0.0, 0)
            buckets, total, count = self._data[key]
            for i, boundary in enumerate(self.buckets):
                if value <= boundary:
                    buckets[i] += 1
            self._data[key] = (buckets, total + value, count + 1)

    def get(self, **label_values: str) -> Dict[str, Any]:
        key = self._make_key(label_values)
        with self._lock:
            if key not in self._data:
                return {"buckets": {}, "sum": 0.0, "count": 0, "avg": 0.0}
            buckets, total, count = self._data[key]
            bucket_dict = {
                str(b): int(buckets[i]) for i, b in enumerate(self.buckets)
            }
            return {
                "buckets": bucket_dict,
                "sum": total,
                "count": count,
                "avg": total / count if count else 0.0,
            }

    def items(self) -> List[Tuple[Dict[str, str], Dict[str, Any]]]:
        with self._lock:
            result = []
            for key, (buckets, total, count) in self._data.items():
                bucket_dict = {
                    str(b): int(buckets[i]) for i, b in enumerate(self.buckets)
                }
                result.append(
                    (
                        self._parse_key(key),
                        {
                            "buckets": bucket_dict,
                            "sum": total,
                            "count": count,
                            "avg": total / count if count else 0.0,
                        },
                    )
                )
            return result

    def reset(self) -> None:
        with self._lock:
            self._data.clear()

    def _make_key(self, label_values: Dict[str, str]) -> str:
        if not self.labels:
            return ""
        return "|".join(f"{k}={label_values.get(k, '')}" for k in self.labels)

    def _parse_key(self, key: str) -> Dict[str, str]:
        if not key:
            return {}
        return dict(part.split("=", 1) for part in key.split("|"))


# ---------------------------------------------------------------------------
# Metrics registry
# ---------------------------------------------------------------------------


class MetricsRegistry:
    """Central registry for all metrics.

    Provides creation helpers, snapshot, Prometheus export, and periodic
    background export.
    """

    def __init__(self, prefix: str = "omega"):
        self.prefix = prefix
        self._metrics: Dict[str, Union[Counter, Gauge, Histogram]] = {}
        self._lock = threading.Lock()
        self._export_timer: Optional[threading.Timer] = None
        self._export_callbacks: List[Callable[[Dict[str, Any]], None]] = []

    # ---- Creation helpers ----

    def counter(self, name: str, description: str = "", labels: Optional[List[str]] = None) -> Counter:
        full_name = f"{self.prefix}_{name}"
        with self._lock:
            if full_name not in self._metrics:
                self._metrics[full_name] = Counter(full_name, description, labels)
            metric = self._metrics[full_name]
        if not isinstance(metric, Counter):
            raise TypeError(f"Metric '{full_name}' already exists as {type(metric).__name__}")
        return metric

    def gauge(self, name: str, description: str = "", labels: Optional[List[str]] = None) -> Gauge:
        full_name = f"{self.prefix}_{name}"
        with self._lock:
            if full_name not in self._metrics:
                self._metrics[full_name] = Gauge(full_name, description, labels)
            metric = self._metrics[full_name]
        if not isinstance(metric, Gauge):
            raise TypeError(f"Metric '{full_name}' already exists as {type(metric).__name__}")
        return metric

    def histogram(
        self,
        name: str,
        description: str = "",
        labels: Optional[List[str]] = None,
        buckets: Optional[Tuple[float, ...]] = None,
    ) -> Histogram:
        full_name = f"{self.prefix}_{name}"
        with self._lock:
            if full_name not in self._metrics:
                self._metrics[full_name] = Histogram(full_name, description, labels, buckets)
            metric = self._metrics[full_name]
        if not isinstance(metric, Histogram):
            raise TypeError(f"Metric '{full_name}' already exists as {type(metric).__name__}")
        return metric

    # ---- Snapshot ----

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of all metrics."""
        with self._lock:
            data: Dict[str, Any] = {"timestamp": datetime.now(timezone.utc).isoformat(), "metrics": {}}
            for name, metric in self._metrics.items():
                if isinstance(metric, Counter):
                    data["metrics"][name] = {
                        "type": "counter",
                        "description": metric.description,
                        "values": [
                            {"labels": labels, "value": val}
                            for labels, val in metric.items()
                        ],
                    }
                elif isinstance(metric, Gauge):
                    data["metrics"][name] = {
                        "type": "gauge",
                        "description": metric.description,
                        "values": [
                            {"labels": labels, "value": val}
                            for labels, val in metric.items()
                        ],
                    }
                elif isinstance(metric, Histogram):
                    data["metrics"][name] = {
                        "type": "histogram",
                        "description": metric.description,
                        "values": [
                            {"labels": labels, **info}
                            for labels, info in metric.items()
                        ],
                    }
            return data

    # ---- Prometheus export ----

    def to_prometheus(self) -> str:
        """Export all metrics in Prometheus text exposition format."""
        lines: List[str] = []
        with self._lock:
            for name, metric in self._metrics.items():
                lines.append(f"# HELP {name} {metric.description}")
                if isinstance(metric, Counter):
                    lines.append(f"# TYPE {name} counter")
                    for labels, val in metric.items():
                        label_str = self._format_labels(labels)
                        lines.append(f"{name}{label_str} {val}")
                elif isinstance(metric, Gauge):
                    lines.append(f"# TYPE {name} gauge")
                    for labels, val in metric.items():
                        label_str = self._format_labels(labels)
                        lines.append(f"{name}{label_str} {val}")
                elif isinstance(metric, Histogram):
                    lines.append(f"# TYPE {name} histogram")
                    for labels, info in metric.items():
                        label_str = self._format_labels(labels)
                        for bucket, count in info["buckets"].items():
                            bl = self._format_labels({**labels, "le": bucket})
                            lines.append(f"{name}_bucket{bl} {int(count)}")
                        lines.append(f"{name}_sum{label_str} {info['sum']}")
                        lines.append(f"{name}_count{label_str} {info['count']}")
                lines.append("")
        return "\n".join(lines)

    def save_prometheus(self, path: Union[str, Path]) -> None:
        """Write Prometheus text file."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.to_prometheus(), encoding="utf-8")
        logger.debug("Prometheus metrics saved to %s", p)

    # ---- Periodic export ----

    def register_export_callback(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        """Register a function that receives a snapshot dict on each export tick."""
        self._export_callbacks.append(callback)

    def start_periodic_export(self, interval: float = 60.0) -> None:
        """Start a background thread that calls export callbacks every *interval* seconds."""
        self.stop_periodic_export()

        def _tick():
            try:
                snap = self.snapshot()
                for cb in self._export_callbacks:
                    try:
                        cb(snap)
                    except Exception:
                        logger.exception("Metrics export callback failed")
            finally:
                self._export_timer = threading.Timer(interval, _tick)
                self._export_timer.daemon = True
                self._export_timer.start()

        self._export_timer = threading.Timer(interval, _tick)
        self._export_timer.daemon = True
        self._export_timer.start()
        logger.info("Periodic metrics export started (interval=%.1fs)", interval)

    def stop_periodic_export(self) -> None:
        if self._export_timer is not None:
            self._export_timer.cancel()
            self._export_timer = None

    # ---- Reset ----

    def reset_all(self) -> None:
        with self._lock:
            for metric in self._metrics.values():
                metric.reset()

    # ---- Helpers ----

    @staticmethod
    def _format_labels(labels: Dict[str, str]) -> str:
        if not labels:
            return ""
        parts = [f'{k}="{v}"' for k, v in sorted(labels.items())]
        return "{" + ",".join(parts) + "}"

    def __repr__(self) -> str:
        return f"<MetricsRegistry prefix={self.prefix!r} metrics={len(self._metrics)}>"


# ---------------------------------------------------------------------------
# Built-in Omega metrics
# ---------------------------------------------------------------------------

# Module-level default registry
_default_registry: Optional[MetricsRegistry] = None


def get_registry(prefix: str = "omega") -> MetricsRegistry:
    """Return (and lazily create) the module-level default registry."""
    global _default_registry
    if _default_registry is None or _default_registry.prefix != prefix:
        _default_registry = MetricsRegistry(prefix=prefix)
    return _default_registry


def setup_omega_metrics(registry: Optional[MetricsRegistry] = None) -> MetricsRegistry:
    """Create and return a registry pre-loaded with the standard Omega agent metrics."""
    reg = registry or get_registry()

    # Request / navigation
    reg.counter("requests_total", "Total HTTP requests", ["method", "status_code", "domain"])
    reg.counter("navigation_total", "Total page navigations", ["status"])
    reg.counter("actions_total", "Total browser actions performed", ["action_type", "result"])
    reg.gauge("active_pages", "Number of currently active pages")
    reg.gauge("active_sessions", "Number of active browser sessions")

    # Latency
    reg.histogram("request_duration_seconds", "HTTP request latency", ["method", "domain"])
    reg.histogram("navigation_duration_seconds", "Page navigation latency")
    reg.histogram("action_duration_seconds", "Browser action latency", ["action_type"])

    # Errors
    reg.counter("errors_total", "Total errors", ["error_type", "component"])
    reg.counter("retries_total", "Total retry attempts", ["operation"])

    # CAPTCHA
    reg.counter("captcha_attempts_total", "CAPTCHA solve attempts", ["type", "result"])
    reg.histogram("captcha_solve_duration_seconds", "CAPTCHA solve time", ["type"])

    # AI
    reg.counter("ai_requests_total", "AI API requests", ["provider", "model", "status"])
    reg.histogram("ai_request_duration_seconds", "AI API latency", ["provider", "model"])
    reg.counter("ai_tokens_used_total", "AI tokens consumed", ["provider", "model", "direction"])

    # Resources
    reg.gauge("memory_usage_bytes", "Process memory usage")
    reg.gauge("cpu_usage_percent", "Process CPU usage")
    reg.counter("downloads_total", "Total file downloads", ["status"])
    reg.gauge("download_bytes_total", "Total bytes downloaded")

    return reg


# ---------------------------------------------------------------------------
# Timing context manager
# ---------------------------------------------------------------------------


class TimerContext:
    """Context manager that observes a duration into a Histogram on exit."""

    def __init__(self, histogram: Histogram, **label_values: str):
        self.histogram = histogram
        self.label_values = label_values
        self._start: Optional[float] = None

    def __enter__(self) -> "TimerContext":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *exc_info: Any) -> None:
        if self._start is not None:
            duration = time.perf_counter() - self._start
            self.histogram.observe(duration, **self.label_values)
