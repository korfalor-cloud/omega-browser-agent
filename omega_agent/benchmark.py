"""
Omega Browser Agent - Benchmarking

Action, page load, memory, and network benchmarks with comparison
reports and regression detection.
"""

import json
import logging
import os
import statistics
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums and data classes
# ---------------------------------------------------------------------------


class BenchmarkType(Enum):
    ACTION = "action"
    PAGE_LOAD = "page_load"
    MEMORY = "memory"
    NETWORK = "network"
    CUSTOM = "custom"


class RegressionSeverity(Enum):
    NONE = "none"
    MINOR = "minor"
    MODERATE = "moderate"
    SEVERE = "severe"
    CRITICAL = "critical"


@dataclass
class BenchmarkResult:
    """Result of a single benchmark run."""
    name: str
    benchmark_type: BenchmarkType
    iterations: int
    total_time: float
    min_time: float
    max_time: float
    mean_time: float
    median_time: float
    p95_time: float
    p99_time: float
    std_dev: float
    throughput: float  # ops per second
    raw_times: List[float] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class RegressionResult:
    """Result of a regression comparison."""
    benchmark_name: str
    baseline_mean: float
    current_mean: float
    change_percent: float
    severity: RegressionSeverity
    is_regression: bool
    details: str = ""


@dataclass
class ComparisonReport:
    """Comparison between two benchmark runs."""
    baseline_label: str
    current_label: str
    timestamp: datetime
    results: List[RegressionResult]
    summary: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BenchmarkSuite:
    """A named collection of benchmark results."""
    name: str
    results: List[BenchmarkResult]
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Benchmark Runner
# ---------------------------------------------------------------------------


class BenchmarkRunner:
    """Runs benchmarks and collects results."""

    def __init__(self, warmup_iterations: int = 3, default_iterations: int = 20):
        self.warmup_iterations = warmup_iterations
        self.default_iterations = default_iterations
        self._results: Dict[str, List[BenchmarkResult]] = defaultdict(list)
        self._lock = threading.Lock()

    def run(
        self,
        name: str,
        func: Callable,
        benchmark_type: BenchmarkType = BenchmarkType.CUSTOM,
        iterations: Optional[int] = None,
        setup: Optional[Callable] = None,
        teardown: Optional[Callable] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> BenchmarkResult:
        """Run a benchmark function for N iterations."""
        n = iterations or self.default_iterations
        total_iters = self.warmup_iterations + n

        # Warmup
        for i in range(self.warmup_iterations):
            if setup:
                setup()
            try:
                func()
            except Exception as e:
                logger.warning(f"Warmup iteration {i} failed: {e}")
            if teardown:
                teardown()

        # Timed runs
        times: List[float] = []
        for i in range(n):
            if setup:
                setup()
            start = time.perf_counter()
            try:
                func()
            except Exception as e:
                logger.error(f"Benchmark iteration {i} failed: {e}")
                times.append(float("inf"))
                if teardown:
                    teardown()
                continue
            elapsed = time.perf_counter() - start
            times.append(elapsed)
            if teardown:
                teardown()

        # Filter out failed iterations
        valid_times = [t for t in times if t != float("inf")]
        if not valid_times:
            valid_times = [0.0]

        sorted_times = sorted(valid_times)
        n_valid = len(valid_times)
        total_time = sum(valid_times)
        mean_time = total_time / n_valid

        result = BenchmarkResult(
            name=name,
            benchmark_type=benchmark_type,
            iterations=n_valid,
            total_time=total_time,
            min_time=min(valid_times),
            max_time=max(valid_times),
            mean_time=mean_time,
            median_time=sorted_times[n_valid // 2],
            p95_time=sorted_times[int(n_valid * 0.95)] if n_valid >= 2 else sorted_times[-1],
            p99_time=sorted_times[int(n_valid * 0.99)] if n_valid >= 2 else sorted_times[-1],
            std_dev=statistics.stdev(valid_times) if n_valid >= 2 else 0.0,
            throughput=n_valid / total_time if total_time > 0 else 0.0,
            raw_times=valid_times,
            metadata=metadata or {},
        )

        with self._lock:
            self._results[name].append(result)

        logger.info(
            f"Benchmark '{name}': mean={mean_time*1000:.2f}ms, "
            f"p95={result.p95_time*1000:.2f}ms, "
            f"throughput={result.throughput:.1f} ops/s"
        )
        return result

    def get_results(self, name: Optional[str] = None) -> Dict[str, List[BenchmarkResult]]:
        """Get benchmark results, optionally filtered by name."""
        with self._lock:
            if name:
                return {name: list(self._results.get(name, []))}
            return {k: list(v) for k, v in self._results.items()}

    def get_latest(self, name: str) -> Optional[BenchmarkResult]:
        """Get the latest result for a benchmark."""
        with self._lock:
            results = self._results.get(name, [])
            return results[-1] if results else None

    def clear(self, name: Optional[str] = None) -> None:
        """Clear benchmark results."""
        with self._lock:
            if name:
                self._results.pop(name, None)
            else:
                self._results.clear()


# ---------------------------------------------------------------------------
# Action Benchmarks
# ---------------------------------------------------------------------------


class ActionBenchmarks:
    """Benchmarks for browser agent actions."""

    def __init__(self, runner: Optional[BenchmarkRunner] = None):
        self.runner = runner or BenchmarkRunner()

    def benchmark_click(self, click_func: Callable, iterations: int = 50) -> BenchmarkResult:
        """Benchmark a click action."""
        return self.runner.run(
            name="action.click",
            func=click_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "click"},
        )

    def benchmark_type_text(self, type_func: Callable, iterations: int = 50) -> BenchmarkResult:
        """Benchmark a type/text input action."""
        return self.runner.run(
            name="action.type_text",
            func=type_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "type_text"},
        )

    def benchmark_navigate(self, nav_func: Callable, iterations: int = 20) -> BenchmarkResult:
        """Benchmark a navigation action."""
        return self.runner.run(
            name="action.navigate",
            func=nav_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "navigate"},
        )

    def benchmark_scroll(self, scroll_func: Callable, iterations: int = 50) -> BenchmarkResult:
        """Benchmark a scroll action."""
        return self.runner.run(
            name="action.scroll",
            func=scroll_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "scroll"},
        )

    def benchmark_wait_for_element(self, wait_func: Callable, iterations: int = 30) -> BenchmarkResult:
        """Benchmark waiting for an element."""
        return self.runner.run(
            name="action.wait_for_element",
            func=wait_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "wait_for_element"},
        )

    def benchmark_screenshot(self, screenshot_func: Callable, iterations: int = 30) -> BenchmarkResult:
        """Benchmark taking a screenshot."""
        return self.runner.run(
            name="action.screenshot",
            func=screenshot_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "screenshot"},
        )

    def benchmark_dom_read(self, dom_func: Callable, iterations: int = 30) -> BenchmarkResult:
        """Benchmark DOM reading."""
        return self.runner.run(
            name="action.dom_read",
            func=dom_func,
            benchmark_type=BenchmarkType.ACTION,
            iterations=iterations,
            metadata={"action": "dom_read"},
        )

    def run_all(
        self,
        click_func: Optional[Callable] = None,
        type_func: Optional[Callable] = None,
        nav_func: Optional[Callable] = None,
        scroll_func: Optional[Callable] = None,
    ) -> BenchmarkSuite:
        """Run all available action benchmarks."""
        results: List[BenchmarkResult] = []
        if click_func:
            results.append(self.benchmark_click(click_func))
        if type_func:
            results.append(self.benchmark_type_text(type_func))
        if nav_func:
            results.append(self.benchmark_navigate(nav_func))
        if scroll_func:
            results.append(self.benchmark_scroll(scroll_func))
        return BenchmarkSuite(name="action_benchmarks", results=results)


# ---------------------------------------------------------------------------
# Page Load Benchmarks
# ---------------------------------------------------------------------------


class PageLoadBenchmarks:
    """Benchmarks for page loading performance."""

    def __init__(self, runner: Optional[BenchmarkRunner] = None):
        self.runner = runner or BenchmarkRunner()

    def benchmark_page_load(self, load_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark full page load time."""
        return self.runner.run(
            name="page_load.full",
            func=load_func,
            benchmark_type=BenchmarkType.PAGE_LOAD,
            iterations=iterations,
            metadata={"metric": "full_load"},
        )

    def benchmark_dom_ready(self, dom_ready_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark time to DOM ready."""
        return self.runner.run(
            name="page_load.dom_ready",
            func=dom_ready_func,
            benchmark_type=BenchmarkType.PAGE_LOAD,
            iterations=iterations,
            metadata={"metric": "dom_ready"},
        )

    def benchmark_first_paint(self, paint_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark first paint time."""
        return self.runner.run(
            name="page_load.first_paint",
            func=paint_func,
            benchmark_type=BenchmarkType.PAGE_LOAD,
            iterations=iterations,
            metadata={"metric": "first_paint"},
        )

    def benchmark_resource_load(self, resource_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark resource loading."""
        return self.runner.run(
            name="page_load.resources",
            func=resource_func,
            benchmark_type=BenchmarkType.PAGE_LOAD,
            iterations=iterations,
            metadata={"metric": "resources"},
        )


# ---------------------------------------------------------------------------
# Memory Benchmarks
# ---------------------------------------------------------------------------


class MemoryBenchmarks:
    """Benchmarks for memory usage patterns."""

    def __init__(self, runner: Optional[BenchmarkRunner] = None):
        self.runner = runner or BenchmarkRunner()

    def benchmark_startup_memory(self, startup_func: Callable, iterations: int = 5) -> BenchmarkResult:
        """Benchmark memory usage at startup."""
        return self.runner.run(
            name="memory.startup",
            func=startup_func,
            benchmark_type=BenchmarkType.MEMORY,
            iterations=iterations,
            metadata={"metric": "startup_rss"},
        )

    def benchmark_steady_state_memory(self, steady_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark steady-state memory usage."""
        return self.runner.run(
            name="memory.steady_state",
            func=steady_func,
            benchmark_type=BenchmarkType.MEMORY,
            iterations=iterations,
            metadata={"metric": "steady_state_rss"},
        )

    def benchmark_memory_per_tab(self, tab_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark memory per browser tab."""
        return self.runner.run(
            name="memory.per_tab",
            func=tab_func,
            benchmark_type=BenchmarkType.MEMORY,
            iterations=iterations,
            metadata={"metric": "per_tab"},
        )

    def benchmark_memory_leak(self, action_func: Callable, iterations: int = 100) -> BenchmarkResult:
        """Benchmark for memory leaks over repeated actions."""
        return self.runner.run(
            name="memory.leak_test",
            func=action_func,
            benchmark_type=BenchmarkType.MEMORY,
            iterations=iterations,
            metadata={"metric": "leak_test"},
        )


# ---------------------------------------------------------------------------
# Network Benchmarks
# ---------------------------------------------------------------------------


class NetworkBenchmarks:
    """Benchmarks for network performance."""

    def __init__(self, runner: Optional[BenchmarkRunner] = None):
        self.runner = runner or BenchmarkRunner()

    def benchmark_request_latency(self, request_func: Callable, iterations: int = 30) -> BenchmarkResult:
        """Benchmark request latency."""
        return self.runner.run(
            name="network.request_latency",
            func=request_func,
            benchmark_type=BenchmarkType.NETWORK,
            iterations=iterations,
            metadata={"metric": "latency"},
        )

    def benchmark_download_speed(self, download_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark download speed."""
        return self.runner.run(
            name="network.download_speed",
            func=download_func,
            benchmark_type=BenchmarkType.NETWORK,
            iterations=iterations,
            metadata={"metric": "download_speed"},
        )

    def benchmark_concurrent_requests(self, concurrent_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark concurrent request handling."""
        return self.runner.run(
            name="network.concurrent_requests",
            func=concurrent_func,
            benchmark_type=BenchmarkType.NETWORK,
            iterations=iterations,
            metadata={"metric": "concurrency"},
        )

    def benchmark_websocket_throughput(self, ws_func: Callable, iterations: int = 10) -> BenchmarkResult:
        """Benchmark WebSocket throughput."""
        return self.runner.run(
            name="network.websocket_throughput",
            func=ws_func,
            benchmark_type=BenchmarkType.NETWORK,
            iterations=iterations,
            metadata={"metric": "websocket_throughput"},
        )


# ---------------------------------------------------------------------------
# Regression Detector
# ---------------------------------------------------------------------------


class RegressionDetector:
    """Detects performance regressions between benchmark runs."""

    # Thresholds for regression severity
    THRESHOLDS = {
        RegressionSeverity.MINOR: 5.0,      # 5-10% slower
        RegressionSeverity.MODERATE: 10.0,   # 10-25% slower
        RegressionSeverity.SEVERE: 25.0,     # 25-50% slower
        RegressionSeverity.CRITICAL: 50.0,   # >50% slower
    }

    def compare(self, baseline: BenchmarkResult, current: BenchmarkResult) -> RegressionResult:
        """Compare a current result against a baseline."""
        if baseline.mean_time == 0:
            change_pct = 0.0
        else:
            change_pct = ((current.mean_time - baseline.mean_time) / baseline.mean_time) * 100

        is_regression = change_pct > self.THRESHOLDS[RegressionSeverity.MINOR]
        if change_pct > self.THRESHOLDS[RegressionSeverity.CRITICAL]:
            severity = RegressionSeverity.CRITICAL
        elif change_pct > self.THRESHOLDS[RegressionSeverity.SEVERE]:
            severity = RegressionSeverity.SEVERE
        elif change_pct > self.THRESHOLDS[RegressionSeverity.MODERATE]:
            severity = RegressionSeverity.MODERATE
        elif change_pct > self.THRESHOLDS[RegressionSeverity.MINOR]:
            severity = RegressionSeverity.MINOR
        else:
            severity = RegressionSeverity.NONE

        details_parts = []
        details_parts.append(f"Baseline: mean={baseline.mean_time*1000:.2f}ms, p95={baseline.p95_time*1000:.2f}ms")
        details_parts.append(f"Current:  mean={current.mean_time*1000:.2f}ms, p95={current.p95_time*1000:.2f}ms")
        if change_pct > 0:
            details_parts.append(f"Regression: +{change_pct:.1f}% slower")
        else:
            details_parts.append(f"Improvement: {abs(change_pct):.1f}% faster")

        return RegressionResult(
            benchmark_name=current.name,
            baseline_mean=baseline.mean_time,
            current_mean=current.mean_time,
            change_percent=change_pct,
            severity=severity,
            is_regression=is_regression,
            details="\n".join(details_parts),
        )

    def compare_suites(self, baseline: BenchmarkSuite, current: BenchmarkSuite) -> ComparisonReport:
        """Compare two benchmark suites."""
        baseline_map = {r.name: r for r in baseline.results}
        current_map = {r.name: r for r in current.results}
        common_names = set(baseline_map.keys()) & set(current_map.keys())

        results: List[RegressionResult] = []
        regressions = 0
        improvements = 0
        for name in sorted(common_names):
            result = self.compare(baseline_map[name], current_map[name])
            results.append(result)
            if result.is_regression:
                regressions += 1
            elif result.change_percent < -5:
                improvements += 1

        return ComparisonReport(
            baseline_label=baseline.name,
            current_label=current.name,
            timestamp=datetime.now(timezone.utc),
            results=results,
            summary={
                "total_compared": len(results),
                "regressions": regressions,
                "improvements": improvements,
                "unchanged": len(results) - regressions - improvements,
            },
        )

    def detect_from_history(self, name: str, results: List[BenchmarkResult], window: int = 5) -> Optional[RegressionResult]:
        """Detect regression from a series of results using a rolling window."""
        if len(results) < window * 2:
            return None
        baseline_results = results[:window]
        current_results = results[-window:]
        baseline_mean = statistics.mean(r.mean_time for r in baseline_results)
        current_mean = statistics.mean(r.mean_time for r in current_results)
        synthetic_baseline = BenchmarkResult(
            name=name,
            benchmark_type=results[0].benchmark_type,
            iterations=window,
            total_time=baseline_mean * window,
            min_time=baseline_mean,
            max_time=baseline_mean,
            mean_time=baseline_mean,
            median_time=baseline_mean,
            p95_time=baseline_mean,
            p99_time=baseline_mean,
            std_dev=0.0,
            throughput=1.0 / baseline_mean if baseline_mean > 0 else 0,
        )
        synthetic_current = BenchmarkResult(
            name=name,
            benchmark_type=results[0].benchmark_type,
            iterations=window,
            total_time=current_mean * window,
            min_time=current_mean,
            max_time=current_mean,
            mean_time=current_mean,
            median_time=current_mean,
            p95_time=current_mean,
            p99_time=current_mean,
            std_dev=0.0,
            throughput=1.0 / current_mean if current_mean > 0 else 0,
        )
        return self.compare(synthetic_baseline, synthetic_current)


# ---------------------------------------------------------------------------
# Benchmark Visualizer
# ---------------------------------------------------------------------------


class BenchmarkVisualizer:
    """Generates text-based visualizations of benchmark results."""

    def render_result(self, result: BenchmarkResult) -> str:
        """Render a single benchmark result."""
        lines = [
            f"Benchmark: {result.name}",
            f"  Type: {result.benchmark_type.value}",
            f"  Iterations: {result.iterations}",
            f"  Mean:    {result.mean_time*1000:.3f}ms",
            f"  Median:  {result.median_time*1000:.3f}ms",
            f"  Min:     {result.min_time*1000:.3f}ms",
            f"  Max:     {result.max_time*1000:.3f}ms",
            f"  p95:     {result.p95_time*1000:.3f}ms",
            f"  p99:     {result.p99_time*1000:.3f}ms",
            f"  StdDev:  {result.std_dev*1000:.3f}ms",
            f"  Throughput: {result.throughput:.1f} ops/s",
        ]
        return "\n".join(lines)

    def render_histogram(self, result: BenchmarkResult, width: int = 50) -> str:
        """Render a histogram of benchmark times."""
        if not result.raw_times:
            return "(no data)"
        times_ms = [t * 1000 for t in result.raw_times]
        n_bins = min(20, len(times_ms))
        min_t = min(times_ms)
        max_t = max(times_ms)
        if max_t == min_t:
            return f"All iterations: {min_t:.3f}ms"
        bin_width = (max_t - min_t) / n_bins
        bins = [0] * n_bins
        for t in times_ms:
            idx = min(int((t - min_t) / bin_width), n_bins - 1)
            bins[idx] += 1
        max_count = max(bins) or 1
        lines = [f"Histogram: {result.name}"]
        for i, count in enumerate(bins):
            lower = min_t + i * bin_width
            bar_len = int((count / max_count) * width)
            bar = "#" * bar_len
            lines.append(f"  {lower:8.2f}ms | {bar} ({count})")
        return "\n".join(lines)

    def render_comparison(self, report: ComparisonReport) -> str:
        """Render a comparison report."""
        lines = [
            f"Comparison: {report.baseline_label} vs {report.current_label}",
            f"  Timestamp: {report.timestamp.isoformat()}",
            f"  Compared: {report.summary.get('total_compared', 0)} benchmarks",
            f"  Regressions: {report.summary.get('regressions', 0)}",
            f"  Improvements: {report.summary.get('improvements', 0)}",
            "",
        ]
        for r in report.results:
            if r.severity != RegressionSeverity.NONE:
                marker = "REGRESSION" if r.is_regression else "IMPROVED"
                lines.append(f"  [{marker}] {r.benchmark_name}: {r.change_percent:+.1f}%")
                lines.append(f"    {r.details}")
                lines.append("")
        if report.summary.get("regressions", 0) == 0:
            lines.append("  No regressions detected.")
        return "\n".join(lines)

    def render_suite(self, suite: BenchmarkSuite) -> str:
        """Render all results in a suite."""
        lines = [f"Benchmark Suite: {suite.name}", f"  Timestamp: {suite.timestamp.isoformat()}", ""]
        for result in suite.results:
            lines.append(self.render_result(result))
            lines.append("")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Benchmark Persistence
# ---------------------------------------------------------------------------


class BenchmarkStore:
    """Persist and load benchmark results."""

    def __init__(self, store_dir: str = ".omega_benchmarks"):
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(exist_ok=True)

    def save(self, suite: BenchmarkSuite, filename: Optional[str] = None) -> Path:
        """Save a benchmark suite to disk."""
        if filename is None:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            filename = f"benchmark_{suite.name}_{ts}.json"
        path = self.store_dir / filename
        data = {
            "name": suite.name,
            "timestamp": suite.timestamp.isoformat(),
            "metadata": suite.metadata,
            "results": [
                {
                    "name": r.name,
                    "benchmark_type": r.benchmark_type.value,
                    "iterations": r.iterations,
                    "total_time": r.total_time,
                    "min_time": r.min_time,
                    "max_time": r.max_time,
                    "mean_time": r.mean_time,
                    "median_time": r.median_time,
                    "p95_time": r.p95_time,
                    "p99_time": r.p99_time,
                    "std_dev": r.std_dev,
                    "throughput": r.throughput,
                    "metadata": r.metadata,
                    "timestamp": r.timestamp.isoformat(),
                }
                for r in suite.results
            ],
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.info(f"Benchmark suite saved to {path}")
        return path

    def load(self, path: Path) -> BenchmarkSuite:
        """Load a benchmark suite from disk."""
        data = json.loads(path.read_text(encoding="utf-8"))
        results = [
            BenchmarkResult(
                name=r["name"],
                benchmark_type=BenchmarkType(r["benchmark_type"]),
                iterations=r["iterations"],
                total_time=r["total_time"],
                min_time=r["min_time"],
                max_time=r["max_time"],
                mean_time=r["mean_time"],
                median_time=r["median_time"],
                p95_time=r["p95_time"],
                p99_time=r["p99_time"],
                std_dev=r["std_dev"],
                throughput=r["throughput"],
                metadata=r.get("metadata", {}),
                timestamp=datetime.fromisoformat(r["timestamp"]),
            )
            for r in data["results"]
        ]
        return BenchmarkSuite(
            name=data["name"],
            results=results,
            timestamp=datetime.fromisoformat(data["timestamp"]),
            metadata=data.get("metadata", {}),
        )

    def list_saved(self) -> List[Path]:
        """List all saved benchmark files."""
        return sorted(self.store_dir.glob("benchmark_*.json"))

    def load_latest(self, name: str) -> Optional[BenchmarkSuite]:
        """Load the most recent suite matching a name."""
        files = sorted(self.store_dir.glob(f"benchmark_{name}_*.json"), reverse=True)
        if not files:
            return None
        return self.load(files[0])
