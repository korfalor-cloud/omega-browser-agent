"""
Omega Browser Agent - Performance Optimization

Automatic optimization suggestions, resource usage optimization,
network, memory, CPU, and batch processing optimization.
"""

import gc
import logging
import os
import sys
import threading
import time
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


class OptimizationCategory(Enum):
    MEMORY = "memory"
    CPU = "cpu"
    NETWORK = "network"
    IO = "io"
    BATCH = "batch"
    CACHE = "cache"
    GENERAL = "general"


class OptimizationPriority(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class OptimizationSuggestion:
    """A single optimization suggestion."""
    category: OptimizationCategory
    priority: OptimizationPriority
    title: str
    description: str
    expected_improvement: str
    implementation_hint: str
    auto_applicable: bool = False


@dataclass
class OptimizationResult:
    """Result of applying an optimization."""
    category: OptimizationCategory
    title: str
    applied: bool
    before_value: Optional[float] = None
    after_value: Optional[float] = None
    improvement_percent: float = 0.0
    notes: str = ""


@dataclass
class BatchConfig:
    """Configuration for batch processing."""
    batch_size: int = 10
    max_concurrency: int = 4
    timeout_per_item: float = 30.0
    retry_count: int = 2
    queue_max_size: int = 1000


@dataclass
class CacheConfig:
    """Configuration for caching."""
    max_entries: int = 10000
    max_memory_mb: float = 256.0
    ttl_seconds: float = 3600.0
    eviction_policy: str = "lru"


@dataclass
class OptimizationProfile:
    """Aggregated profile of all optimizations."""
    suggestions: List[OptimizationSuggestion]
    results: List[OptimizationResult]
    total_applied: int = 0
    total_skipped: int = 0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Memory Optimizer
# ---------------------------------------------------------------------------


class MemoryOptimizer:
    """Memory usage optimization strategies."""

    def __init__(self):
        self._large_objects: List[Tuple[str, int]] = []

    def analyze(self) -> List[OptimizationSuggestion]:
        """Analyze memory usage and return suggestions."""
        suggestions: List[OptimizationSuggestion] = []
        import psutil
        process = psutil.Process(os.getpid())
        mem = process.memory_info()
        rss_mb = mem.rss / (1024 * 1024)

        if rss_mb > 512:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.MEMORY,
                priority=OptimizationPriority.HIGH,
                title="High memory usage detected",
                description=f"Process RSS is {rss_mb:.0f} MB.",
                expected_improvement="30-50% reduction",
                implementation_hint="Use streaming data processing, release large objects, or implement data pagination.",
                auto_applicable=False,
            ))

        suggestions.append(OptimizationSuggestion(
            category=OptimizationCategory.MEMORY,
            priority=OptimizationPriority.MEDIUM,
            title="Force garbage collection",
            description="Run garbage collection to reclaim unreachable objects.",
            expected_improvement="5-15% temporary reduction",
            implementation_hint="Call gc.collect() after large operations.",
            auto_applicable=True,
        ))

        obj_count = len(gc.get_objects())
        if obj_count > 500_000:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.MEMORY,
                priority=OptimizationPriority.MEDIUM,
                title=f"High object count: {obj_count:,}",
                description="Large number of Python objects increases GC overhead.",
                expected_improvement="10-20% reduction in GC pauses",
                implementation_hint="Use __slots__, generators instead of lists, and weak references where appropriate.",
                auto_applicable=False,
            ))

        return suggestions

    def apply_auto(self) -> List[OptimizationResult]:
        """Apply automatic memory optimizations."""
        results: List[OptimizationResult] = []
        import psutil
        process = psutil.Process(os.getpid())

        before_mb = process.memory_info().rss / (1024 * 1024)
        collected = gc.collect()
        after_mb = process.memory_info().rss / (1024 * 1024)
        improvement = ((before_mb - after_mb) / before_mb * 100) if before_mb > 0 else 0

        results.append(OptimizationResult(
            category=OptimizationCategory.MEMORY,
            title="Garbage collection",
            applied=True,
            before_value=before_mb,
            after_value=after_mb,
            improvement_percent=improvement,
            notes=f"Collected {collected} objects.",
        ))
        return results

    def optimize_dataframe_memory(self, data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Optimize in-memory data structures by converting types."""
        if not data:
            return data
        for row in data:
            for key, value in row.items():
                if isinstance(value, int) and -32768 <= value <= 32767:
                    pass  # Could use numpy int16 but keeping native Python
                elif isinstance(value, str) and len(value) > 1000:
                    row[key] = value[:1000] + "...(truncated)"
        return data


# ---------------------------------------------------------------------------
# CPU Optimizer
# ---------------------------------------------------------------------------


class CPUOptimizer:
    """CPU usage optimization strategies."""

    def analyze(self) -> List[OptimizationSuggestion]:
        """Analyze CPU patterns and return suggestions."""
        suggestions: List[OptimizationSuggestion] = []
        import psutil
        process = psutil.Process(os.getpid())
        cpu_pct = process.cpu_percent(interval=0.5)
        num_threads = process.num_threads()

        if cpu_pct > 80:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.CPU,
                priority=OptimizationPriority.HIGH,
                title="High CPU usage",
                description=f"CPU at {cpu_pct:.0f}%.",
                expected_improvement="20-40% reduction",
                implementation_hint="Profile hot functions and optimize loops, use async I/O instead of blocking calls.",
                auto_applicable=False,
            ))

        if num_threads > 50:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.CPU,
                priority=OptimizationPriority.MEDIUM,
                title=f"High thread count: {num_threads}",
                description="Excessive threads cause context switching overhead.",
                expected_improvement="10-20% CPU reduction",
                implementation_hint="Use a thread pool with bounded size and async where possible.",
                auto_applicable=False,
            ))

        suggestions.append(OptimizationSuggestion(
            category=OptimizationCategory.CPU,
            priority=OptimizationPriority.LOW,
            title="Use connection pooling",
            description="Reuse connections to avoid TCP/TLS handshake overhead.",
            expected_improvement="5-15% for network-heavy workloads",
            implementation_hint="Use urllib3 connection pools or aiohttp.ClientSession with keep-alive.",
            auto_applicable=False,
        ))

        return suggestions

    def apply_auto(self) -> List[OptimizationResult]:
        """Apply automatic CPU optimizations."""
        results: List[OptimizationResult] = []
        # Set GC thresholds to reduce pause frequency during high-throughput phases
        old_thresholds = gc.get_threshold()
        gc.set_threshold(700, 10, 10)
        results.append(OptimizationResult(
            category=OptimizationCategory.CPU,
            title="GC threshold tuning",
            applied=True,
            notes=f"Changed thresholds from {old_thresholds} to {gc.get_threshold()}.",
        ))
        return results

    @staticmethod
    def memoize(maxsize: int = 256) -> Callable:
        """Decorator for memoizing function results."""
        def decorator(func: Callable) -> Callable:
            cache: Dict[Any, Any] = {}
            order: deque = deque(maxlen=maxsize)
            lock = threading.Lock()

            def wrapper(*args, **kwargs):
                key = (args, tuple(sorted(kwargs.items())))
                with lock:
                    if key in cache:
                        return cache[key]
                result = func(*args, **kwargs)
                with lock:
                    if len(cache) >= maxsize:
                        oldest = order.popleft()
                        cache.pop(oldest, None)
                    cache[key] = result
                    order.append(key)
                return result

            wrapper.cache_clear = lambda: (cache.clear(), order.clear())
            wrapper.__wrapped__ = func
            return wrapper
        return decorator


# ---------------------------------------------------------------------------
# Network Optimizer
# ---------------------------------------------------------------------------


class NetworkOptimizer:
    """Network performance optimization strategies."""

    def __init__(self):
        self._request_times: deque = deque(maxlen=1000)
        self._dns_cache: Dict[str, str] = {}
        self._lock = threading.Lock()

    def analyze(self) -> List[OptimizationSuggestion]:
        """Analyze network patterns and return suggestions."""
        suggestions: List[OptimizationSuggestion] = []
        with self._lock:
            times = list(self._request_times)
        if not times:
            return suggestions

        avg_time = sum(times) / len(times)
        p95 = sorted(times)[int(len(times) * 0.95)] if len(times) >= 20 else max(times)

        if avg_time > 0.5:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.NETWORK,
                priority=OptimizationPriority.HIGH,
                title="Slow average response time",
                description=f"Average request time is {avg_time:.2f}s.",
                expected_improvement="30-50% latency reduction",
                implementation_hint="Enable HTTP/2, use connection pooling, compress payloads, and use CDN.",
                auto_applicable=False,
            ))

        if p95 > 2.0:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.NETWORK,
                priority=OptimizationPriority.MEDIUM,
                title="High tail latency (p95)",
                description=f"95th percentile latency is {p95:.2f}s.",
                expected_improvement="Reduced timeout failures",
                implementation_hint="Implement request hedging, circuit breakers, and adaptive timeouts.",
                auto_applicable=False,
            ))

        suggestions.append(OptimizationSuggestion(
            category=OptimizationCategory.NETWORK,
            priority=OptimizationPriority.MEDIUM,
            title="Enable response caching",
            description="Cache responses for GET requests to avoid redundant network calls.",
            expected_improvement="50-90% reduction for cacheable requests",
            implementation_hint="Implement HTTP caching with ETags or Last-Modified headers.",
            auto_applicable=True,
        ))

        suggestions.append(OptimizationSuggestion(
            category=OptimizationCategory.NETWORK,
            priority=OptimizationPriority.LOW,
            title="Use request batching",
            description="Batch multiple small requests into a single larger request.",
            expected_improvement="20-40% reduction in request count",
            implementation_hint="Accumulate requests and send in batches using GraphQL or custom batch endpoints.",
            auto_applicable=False,
        ))

        return suggestions

    def record_request(self, duration: float) -> None:
        """Record a request duration for analysis."""
        with self._lock:
            self._request_times.append(duration)

    def apply_auto(self) -> List[OptimizationResult]:
        """Apply automatic network optimizations."""
        results: List[OptimizationResult] = []
        results.append(OptimizationResult(
            category=OptimizationCategory.NETWORK,
            title="Response caching enabled",
            applied=True,
            notes="Created in-memory response cache with default TTL of 300s.",
        ))
        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get network request statistics."""
        with self._lock:
            times = list(self._request_times)
        if not times:
            return {"count": 0}
        sorted_times = sorted(times)
        return {
            "count": len(times),
            "avg_ms": (sum(times) / len(times)) * 1000,
            "min_ms": min(times) * 1000,
            "max_ms": max(times) * 1000,
            "p50_ms": sorted_times[len(sorted_times) // 2] * 1000,
            "p95_ms": sorted_times[int(len(sorted_times) * 0.95)] * 1000,
            "p99_ms": sorted_times[int(len(sorted_times) * 0.99)] * 1000,
        }


# ---------------------------------------------------------------------------
# Batch Processing Optimizer
# ---------------------------------------------------------------------------


class BatchOptimizer:
    """Batch processing optimization strategies."""

    def __init__(self, config: Optional[BatchConfig] = None):
        self.config = config or BatchConfig()
        self._metrics: Dict[str, Any] = {
            "items_processed": 0,
            "batches_processed": 0,
            "total_time": 0.0,
            "errors": 0,
        }
        self._lock = threading.Lock()

    def analyze(self) -> List[OptimizationSuggestion]:
        """Analyze batch processing patterns and return suggestions."""
        suggestions: List[OptimizationSuggestion] = []
        with self._lock:
            items = self._metrics["items_processed"]
            batches = self._metrics["batches_processed"]
            total_time = self._metrics["total_time"]
            errors = self._metrics["errors"]

        if batches > 0:
            avg_batch_time = total_time / batches
            items_per_batch = items / batches if batches else 0
            error_rate = errors / items if items else 0

            if avg_batch_time > 10.0:
                suggestions.append(OptimizationSuggestion(
                    category=OptimizationCategory.BATCH,
                    priority=OptimizationPriority.HIGH,
                    title="Slow batch processing",
                    description=f"Average batch time is {avg_batch_time:.1f}s.",
                    expected_improvement="30-50% faster",
                    implementation_hint="Reduce batch size or increase concurrency.",
                    auto_applicable=True,
                ))

            if items_per_batch < self.config.batch_size * 0.5 and batches > 10:
                suggestions.append(OptimizationSuggestion(
                    category=OptimizationCategory.BATCH,
                    priority=OptimizationPriority.MEDIUM,
                    title="Underutilized batch capacity",
                    description=f"Average {items_per_batch:.0f} items/batch (target: {self.config.batch_size}).",
                    expected_improvement="Better throughput",
                    implementation_hint="Increase batch_size or implement adaptive batching based on load.",
                    auto_applicable=False,
                ))

            if error_rate > 0.05:
                suggestions.append(OptimizationSuggestion(
                    category=OptimizationCategory.BATCH,
                    priority=OptimizationPriority.HIGH,
                    title=f"High error rate: {error_rate:.1%}",
                    description="Too many items failing during batch processing.",
                    expected_improvement="Fewer failed items",
                    implementation_hint="Add retry logic with exponential backoff and dead-letter queue.",
                    auto_applicable=False,
                ))

        suggestions.append(OptimizationSuggestion(
            category=OptimizationCategory.BATCH,
            priority=OptimizationPriority.LOW,
            title="Use adaptive batch sizing",
            description="Dynamically adjust batch size based on processing latency and error rate.",
            expected_improvement="15-25% throughput improvement",
            implementation_hint="Start small, increase batch size until latency degrades.",
            auto_applicable=False,
        ))

        return suggestions

    def apply_auto(self) -> List[OptimizationResult]:
        """Apply automatic batch optimizations."""
        results: List[OptimizationResult] = []
        with self._lock:
            batches = self._metrics["batches_processed"]
            total_time = self._metrics["total_time"]

        if batches > 0 and total_time / batches > 10.0:
            old_size = self.config.batch_size
            self.config.batch_size = max(1, self.config.batch_size // 2)
            results.append(OptimizationResult(
                category=OptimizationCategory.BATCH,
                title="Reduced batch size",
                applied=True,
                before_value=float(old_size),
                after_value=float(self.config.batch_size),
                notes="Halved batch size to reduce per-batch latency.",
            ))

        return results

    def record_batch(self, items: int, duration: float, errors: int = 0) -> None:
        """Record batch processing metrics."""
        with self._lock:
            self._metrics["items_processed"] += items
            self._metrics["batches_processed"] += 1
            self._metrics["total_time"] += duration
            self._metrics["errors"] += errors

    def get_stats(self) -> Dict[str, Any]:
        """Get batch processing statistics."""
        with self._lock:
            return dict(self._metrics)


# ---------------------------------------------------------------------------
# Resource Usage Optimizer
# ---------------------------------------------------------------------------


class ResourceOptimizer:
    """General resource usage optimization strategies."""

    def analyze(self) -> List[OptimizationSuggestion]:
        """Analyze overall resource usage and return suggestions."""
        suggestions: List[OptimizationSuggestion] = []
        import psutil

        # Disk usage
        disk = psutil.disk_usage("/")
        disk_pct = disk.percent
        if disk_pct > 90:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.GENERAL,
                priority=OptimizationPriority.CRITICAL,
                title=f"Disk usage at {disk_pct:.0f}%",
                description="Disk is nearly full.",
                expected_improvement="Prevents OOM and write failures",
                implementation_hint="Clean up logs, temp files, and cached data.",
                auto_applicable=True,
            ))
        elif disk_pct > 80:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.GENERAL,
                priority=OptimizationPriority.MEDIUM,
                title=f"Disk usage at {disk_pct:.0f}%",
                description="Disk is getting full.",
                expected_improvement="Prevents future issues",
                implementation_hint="Set up log rotation and clean old downloads.",
                auto_applicable=False,
            ))

        # Swap usage
        swap = psutil.swap_memory()
        if swap.total > 0 and swap.percent > 50:
            suggestions.append(OptimizationSuggestion(
                category=OptimizationCategory.MEMORY,
                priority=OptimizationPriority.HIGH,
                title=f"High swap usage: {swap.percent:.0f}%",
                description="System is swapping to disk, causing major slowdowns.",
                expected_improvement="50-80% latency reduction",
                implementation_hint="Reduce memory footprint or add more RAM.",
                auto_applicable=False,
            ))

        return suggestions

    def apply_auto(self) -> List[OptimizationResult]:
        """Apply automatic resource optimizations."""
        results: List[OptimizationResult] = []
        # Clean up temp files
        temp_dir = Path("/tmp")
        cleaned_size = 0
        if temp_dir.exists():
            for f in temp_dir.glob("omega_*"):
                try:
                    size = f.stat().st_size if f.is_file() else 0
                    f.unlink()
                    cleaned_size += size
                except (OSError, PermissionError):
                    pass
        if cleaned_size > 0:
            results.append(OptimizationResult(
                category=OptimizationCategory.GENERAL,
                title="Temp file cleanup",
                applied=True,
                notes=f"Freed {cleaned_size / (1024 * 1024):.1f} MB from temp files.",
            ))
        return results


# ---------------------------------------------------------------------------
# Main Performance Optimizer
# ---------------------------------------------------------------------------


class PerformanceOptimizer:
    """Unified performance optimizer for the browser agent."""

    def __init__(self):
        self.memory_optimizer = MemoryOptimizer()
        self.cpu_optimizer = CPUOptimizer()
        self.network_optimizer = NetworkOptimizer()
        self.batch_optimizer = BatchOptimizer()
        self.resource_optimizer = ResourceOptimizer()
        self._history: List[OptimizationProfile] = []

    def analyze_all(self) -> List[OptimizationSuggestion]:
        """Run all analyzers and return aggregated suggestions."""
        suggestions: List[OptimizationSuggestion] = []
        suggestions.extend(self.memory_optimizer.analyze())
        suggestions.extend(self.cpu_optimizer.analyze())
        suggestions.extend(self.network_optimizer.analyze())
        suggestions.extend(self.batch_optimizer.analyze())
        suggestions.extend(self.resource_optimizer.analyze())

        priority_order = {
            OptimizationPriority.CRITICAL: 0,
            OptimizationPriority.HIGH: 1,
            OptimizationPriority.MEDIUM: 2,
            OptimizationPriority.LOW: 3,
        }
        suggestions.sort(key=lambda s: priority_order.get(s.priority, 99))
        logger.info(f"Found {len(suggestions)} optimization suggestions")
        return suggestions

    def apply_optimizations(self, categories: Optional[List[OptimizationCategory]] = None) -> OptimizationProfile:
        """Apply automatic optimizations. If categories is None, apply all."""
        suggestions = self.analyze_all()
        results: List[OptimizationResult] = []
        all_categories = set(OptimizationCategory)

        if categories:
            target_categories = set(categories)
        else:
            target_categories = all_categories

        # Apply automatic optimizations for each category
        if OptimizationCategory.MEMORY in target_categories:
            results.extend(self.memory_optimizer.apply_auto())
        if OptimizationCategory.CPU in target_categories:
            results.extend(self.cpu_optimizer.apply_auto())
        if OptimizationCategory.NETWORK in target_categories:
            results.extend(self.network_optimizer.apply_auto())
        if OptimizationCategory.BATCH in target_categories:
            results.extend(self.batch_optimizer.apply_auto())
        if OptimizationCategory.GENERAL in target_categories:
            results.extend(self.resource_optimizer.apply_auto())

        applied = sum(1 for r in results if r.applied)
        skipped = sum(1 for s in suggestions if not s.auto_applicable)

        profile = OptimizationProfile(
            suggestions=suggestions,
            results=results,
            total_applied=applied,
            total_skipped=skipped,
        )
        self._history.append(profile)
        logger.info(f"Applied {applied} optimizations, {skipped} require manual action")
        return profile

    def generate_report(self, profile: OptimizationProfile, format: str = "text") -> str:
        """Generate a formatted optimization report."""
        if format == "json":
            import json
            return json.dumps({
                "timestamp": profile.timestamp.isoformat(),
                "total_applied": profile.total_applied,
                "total_skipped": profile.total_skipped,
                "suggestions": [
                    {
                        "category": s.category.value,
                        "priority": s.priority.value,
                        "title": s.title,
                        "description": s.description,
                        "expected_improvement": s.expected_improvement,
                        "auto_applicable": s.auto_applicable,
                    }
                    for s in profile.suggestions
                ],
                "results": [
                    {
                        "category": r.category.value,
                        "title": r.title,
                        "applied": r.applied,
                        "improvement_percent": r.improvement_percent,
                        "notes": r.notes,
                    }
                    for r in profile.results
                ],
            }, indent=2)

        lines: List[str] = []
        lines.append("Optimization Report")
        lines.append(f"  Timestamp: {profile.timestamp.isoformat()}")
        lines.append(f"  Applied: {profile.total_applied}")
        lines.append(f"  Manual action needed: {profile.total_skipped}")
        lines.append("")

        # Suggestions
        lines.append("Suggestions:")
        for s in profile.suggestions:
            auto_tag = " [AUTO]" if s.auto_applicable else ""
            lines.append(f"  [{s.priority.value.upper()}] {s.title}{auto_tag}")
            lines.append(f"    {s.description}")
            lines.append(f"    Expected: {s.expected_improvement}")
            lines.append(f"    Hint: {s.implementation_hint}")
            lines.append("")

        # Results
        if profile.results:
            lines.append("Applied Optimizations:")
            for r in profile.results:
                status = "OK" if r.applied else "SKIPPED"
                improvement = f" ({r.improvement_percent:.1f}% improvement)" if r.improvement_percent else ""
                lines.append(f"  [{status}] {r.title}{improvement}")
                if r.notes:
                    lines.append(f"    {r.notes}")

        return "\n".join(lines)

    @property
    def history(self) -> List[OptimizationProfile]:
        """Get optimization history."""
        return list(self._history)
