"""
Omega Browser Agent - Performance Profiling

CPU, memory, I/O, and network profiling with call stack analysis,
bottleneck detection, and profile visualization.
"""

import cProfile
import io
import json
import logging
import os
import pstats
import sys
import threading
import time
import tracemalloc
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums and data classes
# ---------------------------------------------------------------------------


class ProfileType(Enum):
    CPU = "cpu"
    MEMORY = "memory"
    IO = "io"
    NETWORK = "network"
    FULL = "full"


class BottleneckSeverity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ProfileSnapshot:
    """A single profiling snapshot."""
    timestamp: datetime
    profile_type: ProfileType
    data: Dict[str, Any]
    duration: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Bottleneck:
    """Detected performance bottleneck."""
    name: str
    severity: BottleneckSeverity
    category: str
    description: str
    impact_ms: float
    suggestion: str
    location: str = ""
    occurrence_count: int = 1


@dataclass
class CallStackNode:
    """Node in a call stack tree."""
    function_name: str
    filename: str
    lineno: int
    total_time: float = 0.0
    self_time: float = 0.0
    call_count: int = 0
    children: Dict[str, "CallStackNode"] = field(default_factory=dict)


@dataclass
class IOOp:
    """Represents a captured I/O operation."""
    operation: str
    path: str
    size_bytes: int
    duration: float
    timestamp: datetime


@dataclass
class NetworkEvent:
    """Represents a captured network event."""
    event_type: str
    host: str
    path: str
    size_bytes: int
    duration: float
    status_code: int = 0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ProfileReport:
    """Aggregated profiling report."""
    start_time: datetime
    end_time: datetime
    profile_type: ProfileType
    summary: Dict[str, Any]
    bottlenecks: List[Bottleneck]
    call_stack: Optional[CallStackNode] = None
    snapshots: List[ProfileSnapshot] = field(default_factory=list)
    visualization: str = ""


# ---------------------------------------------------------------------------
# CPU Profiler
# ---------------------------------------------------------------------------


class CPUProfiler:
    """CPU profiling using cProfile."""

    def __init__(self):
        self._profiler: Optional[cProfile.Profile] = None
        self._snapshots: List[ProfileSnapshot] = []
        self._running = False
        self._start_time: Optional[datetime] = None
        self._lock = threading.Lock()

    def start(self) -> None:
        """Start CPU profiling."""
        with self._lock:
            if self._running:
                return
            self._profiler = cProfile.Profile()
            self._profiler.enable()
            self._running = True
            self._start_time = datetime.now(timezone.utc)
            logger.info("CPU profiling started")

    def stop(self) -> pstats.Stats:
        """Stop CPU profiling and return stats."""
        with self._lock:
            if not self._running or self._profiler is None:
                return None
            self._profiler.disable()
            self._running = False
            stream = io.StringIO()
            stats = pstats.Stats(self._profiler, stream=stream)
            stats.sort_stats("cumulative")
            logger.info("CPU profiling stopped")
            return stats

    def take_snapshot(self) -> ProfileSnapshot:
        """Take a CPU usage snapshot (process-level)."""
        import psutil
        process = psutil.Process(os.getpid())
        cpu_percent = process.cpu_percent(interval=0.1)
        cpu_times = process.cpu_times()
        snapshot = ProfileSnapshot(
            timestamp=datetime.now(timezone.utc),
            profile_type=ProfileType.CPU,
            data={
                "cpu_percent": cpu_percent,
                "user_time": cpu_times.user,
                "system_time": cpu_times.system,
                "num_threads": process.num_threads(),
            },
        )
        with self._lock:
            self._snapshots.append(snapshot)
        return snapshot

    def get_stats_summary(self, stats: pstats.Stats, top_n: int = 20) -> Dict[str, Any]:
        """Extract a structured summary from pstats.Stats."""
        if stats is None:
            return {}
        func_list = []
        for key, value in stats.stats.items():
            filename, lineno, func_name = key
            cc, nc, tt, ct, callers = value
            func_list.append({
                "function": func_name,
                "filename": filename,
                "lineno": lineno,
                "call_count": nc,
                "total_time": tt,
                "cumulative_time": ct,
                "self_time": tt,
            })
        func_list.sort(key=lambda x: x["cumulative_time"], reverse=True)
        return {
            "total_function_calls": stats.total_calls,
            "primitive_calls": stats.prim_calls,
            "total_time": stats.total_tt,
            "top_functions": func_list[:top_n],
        }

    def get_call_stack_tree(self, stats: pstats.Stats, max_depth: int = 10) -> Optional[CallStackNode]:
        """Build a call stack tree from profiling stats."""
        if stats is None:
            return None
        root = CallStackNode(
            function_name="root",
            filename="",
            lineno=0,
            total_time=stats.total_tt,
        )
        for key, value in stats.stats.items():
            filename, lineno, func_name = key
            cc, nc, tt, ct, callers = value
            node = CallStackNode(
                function_name=func_name,
                filename=filename,
                lineno=lineno,
                total_time=ct,
                self_time=tt,
                call_count=nc,
            )
            root.children[f"{filename}:{lineno}:{func_name}"] = node
        return root

    @property
    def snapshots(self) -> List[ProfileSnapshot]:
        return list(self._snapshots)


# ---------------------------------------------------------------------------
# Memory Profiler
# ---------------------------------------------------------------------------


class MemoryProfiler:
    """Memory profiling using tracemalloc and psutil."""

    def __init__(self, nframes: int = 10):
        self._nframes = nframes
        self._snapshots: List[ProfileSnapshot] = []
        self._tracemalloc_snapshots: List[tracemalloc.Snapshot] = []
        self._running = False
        self._lock = threading.Lock()

    def start(self) -> None:
        """Start memory tracing."""
        with self._lock:
            if self._running:
                return
            if not tracemalloc.is_tracing():
                tracemalloc.start(self._nframes)
            self._running = True
            logger.info("Memory profiling started")

    def stop(self) -> None:
        """Stop memory tracing."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            if tracemalloc.is_tracing():
                tracemalloc.stop()
            logger.info("Memory profiling stopped")

    def take_snapshot(self) -> ProfileSnapshot:
        """Take a memory snapshot."""
        import psutil
        process = psutil.Process(os.getpid())
        mem_info = process.memory_info()
        mem_full = process.memory_full_info()
        data: Dict[str, Any] = {
            "rss_bytes": mem_info.rss,
            "vms_bytes": mem_info.vms,
            "rss_mb": mem_info.rss / (1024 * 1024),
            "vms_mb": mem_info.vms / (1024 * 1024),
            "percent": process.memory_percent(),
        }
        if hasattr(mem_full, "uss"):
            data["uss_bytes"] = mem_full.uss
            data["uss_mb"] = mem_full.uss / (1024 * 1024)

        if tracemalloc.is_tracing():
            tm_snapshot = tracemalloc.take_snapshot()
            with self._lock:
                self._tracemalloc_snapshots.append(tm_snapshot)
            top_stats = tm_snapshot.statistics("lineno")
            data["tracemalloc_current_mb"] = tracemalloc.get_traced_memory()[0] / (1024 * 1024)
            data["tracemalloc_peak_mb"] = tracemalloc.get_traced_memory()[1] / (1024 * 1024)
            data["top_allocations"] = [
                {
                    "file": str(stat.traceback),
                    "size_mb": stat.size / (1024 * 1024),
                    "count": stat.count,
                }
                for stat in top_stats[:20]
            ]

        snapshot = ProfileSnapshot(
            timestamp=datetime.now(timezone.utc),
            profile_type=ProfileType.MEMORY,
            data=data,
        )
        with self._lock:
            self._snapshots.append(snapshot)
        return snapshot

    def get_diff(self, idx1: int = -2, idx2: int = -1) -> Optional[Dict[str, Any]]:
        """Compare two tracemalloc snapshots."""
        with self._lock:
            if len(self._tracemalloc_snapshots) < 2:
                return None
            snap1 = self._tracemalloc_snapshots[idx1]
            snap2 = self._tracemalloc_snapshots[idx2]
        diff = snap2.compare_to(snap1, "lineno")
        return {
            "top_changes": [
                {
                    "file": str(stat.traceback),
                    "size_diff_mb": stat.size_diff / (1024 * 1024),
                    "count_diff": stat.count_diff,
                }
                for stat in diff[:20]
            ]
        }

    @property
    def snapshots(self) -> List[ProfileSnapshot]:
        return list(self._snapshots)


# ---------------------------------------------------------------------------
# I/O Profiler
# ---------------------------------------------------------------------------


class IOProfiler:
    """File I/O profiling by intercepting built-in open."""

    def __init__(self):
        self._ops: List[IOOp] = []
        self._running = False
        self._lock = threading.Lock()
        self._original_open = None
        self._total_read_bytes = 0
        self._total_write_bytes = 0

    def start(self) -> None:
        """Start I/O profiling by monkey-patching built-in open."""
        with self._lock:
            if self._running:
                return
            self._original_open = builtins_open
            self._running = True
            logger.info("I/O profiling started")

    def stop(self) -> None:
        """Stop I/O profiling."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            logger.info("I/O profiling stopped")

    def record_op(self, operation: str, path: str, size_bytes: int, duration: float) -> None:
        """Record an I/O operation manually."""
        op = IOOp(
            operation=operation,
            path=path,
            size_bytes=size_bytes,
            duration=duration,
            timestamp=datetime.now(timezone.utc),
        )
        with self._lock:
            self._ops.append(op)
            if operation == "read":
                self._total_read_bytes += size_bytes
            elif operation == "write":
                self._total_write_bytes += size_bytes

    def get_summary(self) -> Dict[str, Any]:
        """Get I/O profiling summary."""
        with self._lock:
            ops = list(self._ops)
        if not ops:
            return {"total_ops": 0}
        by_operation: Dict[str, List[IOOp]] = defaultdict(list)
        for op in ops:
            by_operation[op.operation].append(op)
        summary: Dict[str, Any] = {
            "total_ops": len(ops),
            "total_read_bytes": self._total_read_bytes,
            "total_write_bytes": self._total_write_bytes,
            "total_read_mb": self._total_read_bytes / (1024 * 1024),
            "total_write_mb": self._total_write_bytes / (1024 * 1024),
            "by_operation": {},
        }
        for op_name, op_list in by_operation.items():
            durations = [o.duration for o in op_list]
            sizes = [o.size_bytes for o in op_list]
            summary["by_operation"][op_name] = {
                "count": len(op_list),
                "total_bytes": sum(sizes),
                "avg_duration_ms": (sum(durations) / len(durations)) * 1000 if durations else 0,
                "max_duration_ms": max(durations) * 1000 if durations else 0,
            }
        return summary

    @property
    def ops(self) -> List[IOOp]:
        with self._lock:
            return list(self._ops)


# built-in open reference for potential future patching
builtins_open = open


# ---------------------------------------------------------------------------
# Network Profiler
# ---------------------------------------------------------------------------


class NetworkProfiler:
    """Network profiling by tracking events."""

    def __init__(self):
        self._events: List[NetworkEvent] = []
        self._running = False
        self._lock = threading.Lock()
        self._total_bytes_sent = 0
        self._total_bytes_received = 0

    def start(self) -> None:
        """Start network profiling."""
        with self._lock:
            if self._running:
                return
            self._running = True
            logger.info("Network profiling started")

    def stop(self) -> None:
        """Stop network profiling."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            logger.info("Network profiling stopped")

    def record_event(self, event: NetworkEvent) -> None:
        """Record a network event."""
        with self._lock:
            if not self._running:
                return
            self._events.append(event)
            if event.event_type in ("send", "upload"):
                self._total_bytes_sent += event.size_bytes
            else:
                self._total_bytes_received += event.size_bytes

    def get_summary(self) -> Dict[str, Any]:
        """Get network profiling summary."""
        with self._lock:
            events = list(self._events)
        if not events:
            return {"total_events": 0}
        by_host: Dict[str, List[NetworkEvent]] = defaultdict(list)
        by_type: Dict[str, List[NetworkEvent]] = defaultdict(list)
        for ev in events:
            by_host[ev.host].append(ev)
            by_type[ev.event_type].append(ev)

        durations = [e.duration for e in events]
        return {
            "total_events": len(events),
            "total_bytes_sent": self._total_bytes_sent,
            "total_bytes_received": self._total_bytes_received,
            "total_sent_mb": self._total_bytes_sent / (1024 * 1024),
            "total_received_mb": self._total_bytes_received / (1024 * 1024),
            "avg_duration_ms": (sum(durations) / len(durations)) * 1000 if durations else 0,
            "max_duration_ms": max(durations) * 1000 if durations else 0,
            "by_host": {
                host: {
                    "count": len(evts),
                    "total_bytes": sum(e.size_bytes for e in evts),
                }
                for host, evts in by_host.items()
            },
            "by_type": {
                typ: {
                    "count": len(evts),
                    "total_bytes": sum(e.size_bytes for e in evts),
                }
                for typ, evts in by_type.items()
            },
        }

    @property
    def events(self) -> List[NetworkEvent]:
        with self._lock:
            return list(self._events)


# ---------------------------------------------------------------------------
# Bottleneck Detector
# ---------------------------------------------------------------------------


class BottleneckDetector:
    """Analyzes profiling data to find bottlenecks."""

    # Thresholds
    CPU_HIGH_PERCENT = 80.0
    CPU_CRITICAL_PERCENT = 95.0
    MEMORY_HIGH_MB = 512
    MEMORY_CRITICAL_MB = 1024
    IO_SLOW_OP_MS = 100.0
    IO_CRITICAL_OP_MS = 500.0
    NETWORK_SLOW_MS = 500.0
    NETWORK_CRITICAL_MS = 2000.0

    def detect_cpu(self, snapshots: List[ProfileSnapshot], stats_summary: Dict[str, Any]) -> List[Bottleneck]:
        """Detect CPU bottlenecks."""
        bottlenecks: List[Bottleneck] = []
        for snap in snapshots:
            pct = snap.data.get("cpu_percent", 0)
            if pct >= self.CPU_CRITICAL_PERCENT:
                bottlenecks.append(Bottleneck(
                    name="cpu_critical",
                    severity=BottleneckSeverity.CRITICAL,
                    category="cpu",
                    description=f"CPU usage at {pct:.1f}%",
                    impact_ms=0,
                    suggestion="Profile hot functions and optimize or parallelize critical paths.",
                ))
            elif pct >= self.CPU_HIGH_PERCENT:
                bottlenecks.append(Bottleneck(
                    name="cpu_high",
                    severity=BottleneckSeverity.HIGH,
                    category="cpu",
                    description=f"CPU usage at {pct:.1f}%",
                    impact_ms=0,
                    suggestion="Consider optimizing compute-intensive operations.",
                ))
        top_funcs = stats_summary.get("top_functions", [])
        for func in top_funcs[:5]:
            if func.get("cumulative_time", 0) > 1.0:
                bottlenecks.append(Bottleneck(
                    name=f"slow_function:{func['function']}",
                    severity=BottleneckSeverity.HIGH,
                    category="cpu",
                    description=f"Function '{func['function']}' took {func['cumulative_time']:.3f}s cumulative",
                    impact_ms=func["cumulative_time"] * 1000,
                    suggestion=f"Optimize '{func['function']}' in {func['filename']}:{func['lineno']}",
                    location=f"{func['filename']}:{func['lineno']}",
                ))
        return bottlenecks

    def detect_memory(self, snapshots: List[ProfileSnapshot], diff: Optional[Dict[str, Any]] = None) -> List[Bottleneck]:
        """Detect memory bottlenecks."""
        bottlenecks: List[Bottleneck] = []
        for snap in snapshots:
            rss_mb = snap.data.get("rss_mb", 0)
            if rss_mb >= self.MEMORY_CRITICAL_MB:
                bottlenecks.append(Bottleneck(
                    name="memory_critical",
                    severity=BottleneckSeverity.CRITICAL,
                    category="memory",
                    description=f"RSS memory at {rss_mb:.1f} MB",
                    impact_ms=0,
                    suggestion="Investigate memory leaks and reduce large data structures in memory.",
                ))
            elif rss_mb >= self.MEMORY_HIGH_MB:
                bottlenecks.append(Bottleneck(
                    name="memory_high",
                    severity=BottleneckSeverity.HIGH,
                    category="memory",
                    description=f"RSS memory at {rss_mb:.1f} MB",
                    impact_ms=0,
                    suggestion="Consider streaming data processing and releasing unused references.",
                ))
        if diff:
            for change in diff.get("top_changes", [])[:5]:
                if change.get("size_diff_mb", 0) > 10:
                    bottlenecks.append(Bottleneck(
                        name="memory_growth",
                        severity=BottleneckSeverity.HIGH,
                        category="memory",
                        description=f"Memory grew by {change['size_diff_mb']:.1f} MB at {change['file']}",
                        impact_ms=0,
                        suggestion="Investigate possible memory leak.",
                        location=change["file"],
                    ))
        return bottlenecks

    def detect_io(self, summary: Dict[str, Any]) -> List[Bottleneck]:
        """Detect I/O bottlenecks."""
        bottlenecks: List[Bottleneck] = []
        for op_name, op_data in summary.get("by_operation", {}).items():
            avg_ms = op_data.get("avg_duration_ms", 0)
            max_ms = op_data.get("max_duration_ms", 0)
            if max_ms >= self.IO_CRITICAL_OP_MS:
                bottlenecks.append(Bottleneck(
                    name=f"io_critical:{op_name}",
                    severity=BottleneckSeverity.CRITICAL,
                    category="io",
                    description=f"{op_name} operation took {max_ms:.1f}ms (max)",
                    impact_ms=max_ms,
                    suggestion="Consider using buffered I/O or async file operations.",
                ))
            elif avg_ms >= self.IO_SLOW_OP_MS:
                bottlenecks.append(Bottleneck(
                    name=f"io_slow:{op_name}",
                    severity=BottleneckSeverity.HIGH,
                    category="io",
                    description=f"{op_name} operations averaging {avg_ms:.1f}ms",
                    impact_ms=avg_ms,
                    suggestion="Batch file operations or use memory-mapped files.",
                ))
        return bottlenecks

    def detect_network(self, summary: Dict[str, Any]) -> List[Bottleneck]:
        """Detect network bottlenecks."""
        bottlenecks: List[Bottleneck] = []
        avg_ms = summary.get("avg_duration_ms", 0)
        max_ms = summary.get("max_duration_ms", 0)
        if max_ms >= self.NETWORK_CRITICAL_MS:
            bottlenecks.append(Bottleneck(
                name="network_critical",
                severity=BottleneckSeverity.CRITICAL,
                category="network",
                description=f"Network request took {max_ms:.1f}ms (max)",
                impact_ms=max_ms,
                suggestion="Use connection pooling, request batching, or reduce payload sizes.",
            ))
        elif avg_ms >= self.NETWORK_SLOW_MS:
            bottlenecks.append(Bottleneck(
                name="network_slow",
                severity=BottleneckSeverity.HIGH,
                category="network",
                description=f"Network requests averaging {avg_ms:.1f}ms",
                impact_ms=avg_ms,
                suggestion="Optimize API calls, use caching, or switch to faster endpoints.",
            ))
        total_mb = (summary.get("total_sent_mb", 0) + summary.get("total_received_mb", 0))
        if total_mb > 100:
            bottlenecks.append(Bottleneck(
                name="network_bandwidth",
                severity=BottleneckSeverity.MEDIUM,
                category="network",
                description=f"Total network transfer is {total_mb:.1f} MB",
                impact_ms=0,
                suggestion="Reduce data transfer through compression and selective fetching.",
            ))
        return bottlenecks


# ---------------------------------------------------------------------------
# Profile Visualizer
# ---------------------------------------------------------------------------


class ProfileVisualizer:
    """Generates text-based visualizations of profile data."""

    def render_bar_chart(self, items: List[Tuple[str, float]], title: str = "", width: int = 50) -> str:
        """Render a horizontal bar chart in text."""
        if not items:
            return f"{title}\n  (no data)"
        max_val = max(v for _, v in items) or 1.0
        lines = []
        if title:
            lines.append(title)
        for label, value in items:
            bar_len = int((value / max_val) * width)
            bar = "#" * bar_len
            lines.append(f"  {label:>30s} | {bar} {value:.2f}")
        return "\n".join(lines)

    def render_flame_graph_text(self, stats_summary: Dict[str, Any], width: int = 80) -> str:
        """Render a simplified text flame graph."""
        top_funcs = stats_summary.get("top_functions", [])
        if not top_funcs:
            return "(no profiling data available)"
        total_time = stats_summary.get("total_time", 1.0)
        lines = ["Flame Graph (Top Functions by Cumulative Time)", "=" * width]
        for func in top_funcs[:15]:
            pct = (func["cumulative_time"] / total_time) * 100 if total_time else 0
            bar_width = int((pct / 100) * (width - 40))
            bar = "█" * max(bar_width, 1)
            lines.append(f"  {pct:5.1f}% {bar} {func['function']} ({func['filename']}:{func['lineno']})")
        return "\n".join(lines)

    def render_memory_timeline(self, snapshots: List[ProfileSnapshot], width: int = 60) -> str:
        """Render memory usage over time as ASCII chart."""
        if not snapshots:
            return "(no memory snapshots)"
        points = [(s.timestamp, s.data.get("rss_mb", 0)) for s in snapshots]
        max_mb = max(v for _, v in points) or 1.0
        lines = ["Memory Usage Timeline (RSS MB)", "=" * width]
        for ts, mb in points:
            bar_len = int((mb / max_mb) * 40)
            bar = "#" * bar_len
            time_str = ts.strftime("%H:%M:%S")
            lines.append(f"  {time_str} | {bar} {mb:.1f} MB")
        return "\n".join(lines)

    def render_bottleneck_report(self, bottlenecks: List[Bottleneck]) -> str:
        """Render bottlenecks as a formatted text report."""
        if not bottlenecks:
            return "No bottlenecks detected."
        severity_order = {
            BottleneckSeverity.CRITICAL: 0,
            BottleneckSeverity.HIGH: 1,
            BottleneckSeverity.MEDIUM: 2,
            BottleneckSeverity.LOW: 3,
        }
        sorted_bottlenecks = sorted(bottlenecks, key=lambda b: severity_order.get(b.severity, 99))
        lines = ["Performance Bottlenecks", "=" * 60]
        for b in sorted_bottlenecks:
            lines.append(f"\n  [{b.severity.value.upper()}] {b.name}")
            lines.append(f"    Category: {b.category}")
            lines.append(f"    Description: {b.description}")
            if b.impact_ms > 0:
                lines.append(f"    Impact: {b.impact_ms:.1f}ms")
            if b.location:
                lines.append(f"    Location: {b.location}")
            lines.append(f"    Suggestion: {b.suggestion}")
        return "\n".join(lines)

    def render_network_summary(self, summary: Dict[str, Any]) -> str:
        """Render network summary as formatted text."""
        lines = ["Network Profiling Summary", "=" * 50]
        lines.append(f"  Total Events: {summary.get('total_events', 0)}")
        lines.append(f"  Sent: {summary.get('total_sent_mb', 0):.2f} MB")
        lines.append(f"  Received: {summary.get('total_received_mb', 0):.2f} MB")
        lines.append(f"  Avg Duration: {summary.get('avg_duration_ms', 0):.1f}ms")
        lines.append(f"  Max Duration: {summary.get('max_duration_ms', 0):.1f}ms")
        by_host = summary.get("by_host", {})
        if by_host:
            lines.append("\n  By Host:")
            for host, data in sorted(by_host.items(), key=lambda x: x[1]["total_bytes"], reverse=True)[:10]:
                lines.append(f"    {host}: {data['count']} requests, {data['total_bytes'] / 1024:.1f} KB")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main Profiler
# ---------------------------------------------------------------------------


class PerformanceProfiler:
    """Unified performance profiler for the browser agent."""

    def __init__(self, output_dir: str = ".omega_profiles"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.cpu_profiler = CPUProfiler()
        self.memory_profiler = MemoryProfiler()
        self.io_profiler = IOProfiler()
        self.network_profiler = NetworkProfiler()
        self.bottleneck_detector = BottleneckDetector()
        self.visualizer = ProfileVisualizer()
        self._profiles: Dict[ProfileType, bool] = {}
        self._lock = threading.Lock()

    def start_profiling(self, profile_type: ProfileType = ProfileType.FULL) -> None:
        """Start profiling of the specified type."""
        types_to_start = [profile_type] if profile_type != ProfileType.FULL else list(ProfileType)
        types_to_start = [t for t in types_to_start if t != ProfileType.FULL]
        with self._lock:
            for ptype in types_to_start:
                if ptype == ProfileType.CPU:
                    self.cpu_profiler.start()
                elif ptype == ProfileType.MEMORY:
                    self.memory_profiler.start()
                elif ptype == ProfileType.IO:
                    self.io_profiler.start()
                elif ptype == ProfileType.NETWORK:
                    self.network_profiler.start()
                self._profiles[ptype] = True
        logger.info(f"Started profiling: {[t.value for t in types_to_start]}")

    def stop_profiling(self, profile_type: ProfileType = ProfileType.FULL) -> ProfileReport:
        """Stop profiling and generate a report."""
        types_to_stop = [profile_type] if profile_type != ProfileType.FULL else list(ProfileType)
        types_to_stop = [t for t in types_to_stop if t != ProfileType.FULL]
        with self._lock:
            for ptype in types_to_stop:
                self._profiles.pop(ptype, None)

        end_time = datetime.now(timezone.utc)
        bottlenecks: List[Bottleneck] = []
        summary: Dict[str, Any] = {}

        if profile_type in (ProfileType.CPU, ProfileType.FULL):
            stats = self.cpu_profiler.stop()
            stats_summary = self.cpu_profiler.get_stats_summary(stats) if stats else {}
            summary["cpu"] = stats_summary
            cpu_snapshots = self.cpu_profiler.snapshots
            bottlenecks.extend(self.bottleneck_detector.detect_cpu(cpu_snapshots, stats_summary))

        if profile_type in (ProfileType.MEMORY, ProfileType.FULL):
            self.memory_profiler.stop()
            mem_summary = {}
            snapshots = self.memory_profiler.snapshots
            if snapshots:
                last = snapshots[-1]
                mem_summary = last.data
            diff = self.memory_profiler.get_diff() if len(self.memory_profiler._tracemalloc_snapshots) >= 2 else None
            summary["memory"] = mem_summary
            summary["memory_diff"] = diff
            bottlenecks.extend(self.bottleneck_detector.detect_memory(snapshots, diff))

        if profile_type in (ProfileType.IO, ProfileType.FULL):
            self.io_profiler.stop()
            io_summary = self.io_profiler.get_summary()
            summary["io"] = io_summary
            bottlenecks.extend(self.bottleneck_detector.detect_io(io_summary))

        if profile_type in (ProfileType.NETWORK, ProfileType.FULL):
            self.network_profiler.stop()
            net_summary = self.network_profiler.get_summary()
            summary["network"] = net_summary
            bottlenecks.extend(self.bottleneck_detector.detect_network(net_summary))

        report = ProfileReport(
            start_time=datetime.now(timezone.utc),
            end_time=end_time,
            profile_type=profile_type,
            summary=summary,
            bottlenecks=bottlenecks,
        )
        logger.info(f"Profiling stopped. Found {len(bottlenecks)} bottleneck(s).")
        return report

    def take_snapshot(self, profile_type: ProfileType = ProfileType.FULL) -> Dict[str, ProfileSnapshot]:
        """Take a snapshot across all active profilers."""
        snapshots: Dict[str, ProfileSnapshot] = {}
        with self._lock:
            active = list(self._profiles.keys())
        types = [profile_type] if profile_type != ProfileType.FULL else active
        for ptype in types:
            if ptype == ProfileType.CPU and ptype in self._profiles:
                snapshots["cpu"] = self.cpu_profiler.take_snapshot()
            elif ptype == ProfileType.MEMORY and ptype in self._profiles:
                snapshots["memory"] = self.memory_profiler.take_snapshot()
        return snapshots

    def generate_report(self, report: ProfileReport, format: str = "text") -> str:
        """Generate a formatted report."""
        if format == "json":
            return json.dumps({
                "start_time": report.start_time.isoformat(),
                "end_time": report.end_time.isoformat(),
                "profile_type": report.profile_type.value,
                "summary": report.summary,
                "bottleneck_count": len(report.bottlenecks),
                "bottlenecks": [
                    {
                        "name": b.name,
                        "severity": b.severity.value,
                        "category": b.category,
                        "description": b.description,
                        "impact_ms": b.impact_ms,
                        "suggestion": b.suggestion,
                        "location": b.location,
                    }
                    for b in report.bottlenecks
                ],
            }, indent=2)

        # Text format
        parts: List[str] = []
        parts.append(f"Performance Report [{report.profile_type.value}]")
        parts.append(f"  Start: {report.start_time.isoformat()}")
        parts.append(f"  End:   {report.end_time.isoformat()}")
        parts.append("")

        if "cpu" in report.summary:
            cpu = report.summary["cpu"]
            parts.append(self.visualizer.render_flame_graph_text(cpu))
            parts.append("")

        if "memory" in report.summary:
            mem = report.summary["memory"]
            parts.append(f"Memory: RSS={mem.get('rss_mb', 0):.1f}MB  VMS={mem.get('vms_mb', 0):.1f}MB")
            parts.append("")

        if "io" in report.summary:
            io_s = report.summary["io"]
            parts.append(f"I/O: {io_s.get('total_ops', 0)} ops, "
                         f"read={io_s.get('total_read_mb', 0):.2f}MB, "
                         f"write={io_s.get('total_write_mb', 0):.2f}MB")
            parts.append("")

        if "network" in report.summary:
            net = report.summary["network"]
            parts.append(self.visualizer.render_network_summary(net))
            parts.append("")

        parts.append(self.visualizer.render_bottleneck_report(report.bottlenecks))
        return "\n".join(parts)

    def save_report(self, report: ProfileReport, filename: Optional[str] = None) -> Path:
        """Save a report to disk."""
        if filename is None:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            filename = f"profile_{report.profile_type.value}_{ts}.json"
        path = self.output_dir / filename
        content = self.generate_report(report, format="json")
        path.write_text(content, encoding="utf-8")
        logger.info(f"Profile report saved to {path}")
        return path

    def context(self, profile_type: ProfileType = ProfileType.FULL):
        """Return a context manager for profiling a block of code."""
        return ProfilingContext(self, profile_type)


class ProfilingContext:
    """Context manager for profiling a code block."""

    def __init__(self, profiler: PerformanceProfiler, profile_type: ProfileType):
        self.profiler = profiler
        self.profile_type = profile_type
        self.report: Optional[ProfileReport] = None

    def __enter__(self):
        self.profiler.start_profiling(self.profile_type)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.report = self.profiler.stop_profiling(self.profile_type)
        return False
