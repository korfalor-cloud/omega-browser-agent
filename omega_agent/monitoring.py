"""
Monitoring - Complete monitoring, logging, and dashboard system
"""

import asyncio
import json
import time
import logging
import psutil
import os
from typing import Optional, Dict, Any, List, Callable
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum


class LogLevel(Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class LogEntry:
    """Represents a log entry"""
    timestamp: datetime
    level: LogLevel
    category: str
    message: str
    data: Dict[str, Any] = field(default_factory=dict)
    source: str = ""


class ActionLogger:
    """Log all browser actions"""

    def __init__(self, log_dir: str = ".omega_logs"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)

        self.actions: List[Dict[str, Any]] = []
        self.current_session: Optional[str] = None

        # Set up file logging
        self.logger = logging.getLogger("omega_actions")
        self.logger.setLevel(logging.DEBUG)

        # File handler
        log_file = self.log_dir / f"actions_{datetime.now().strftime('%Y%m%d')}.log"
        fh = logging.FileHandler(log_file)
        fh.setLevel(logging.DEBUG)

        # Formatter
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)

    def start_session(self, session_name: str):
        """Start a new logging session"""
        self.current_session = session_name
        self.actions = []
        self.logger.info(f"Session started: {session_name}")

    def log_action(
        self,
        action: str,
        params: Dict[str, Any],
        result: Any = None,
        error: Optional[str] = None,
        duration: float = 0
    ):
        """Log an action"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "session": self.current_session,
            "action": action,
            "params": params,
            "result": str(result)[:500] if result else None,
            "error": error,
            "duration": duration,
        }

        self.actions.append(entry)

        # Log to file
        level = logging.ERROR if error else logging.INFO
        self.logger.log(level, json.dumps(entry, default=str))

    def get_actions(
        self,
        action_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get logged actions"""
        actions = self.actions

        if action_type:
            actions = [a for a in actions if a["action"] == action_type]

        return actions[-limit:]

    def get_summary(self) -> Dict[str, Any]:
        """Get action summary"""
        if not self.actions:
            return {}

        action_counts = defaultdict(int)
        error_count = 0
        total_duration = 0

        for action in self.actions:
            action_counts[action["action"]] += 1
            if action.get("error"):
                error_count += 1
            total_duration += action.get("duration", 0)

        return {
            "total_actions": len(self.actions),
            "action_counts": dict(action_counts),
            "error_count": error_count,
            "total_duration": total_duration,
            "average_duration": total_duration / len(self.actions) if self.actions else 0,
        }

    def export_session(self, filepath: str):
        """Export session actions"""
        with open(filepath, "w") as f:
            json.dump({
                "session": self.current_session,
                "actions": self.actions,
                "summary": self.get_summary(),
            }, f, indent=2)

    def clear(self):
        """Clear logged actions"""
        self.actions.clear()


class ErrorReporter:
    """Report and track errors"""

    def __init__(self, report_dir: str = ".omega_errors"):
        self.report_dir = Path(report_dir)
        self.report_dir.mkdir(exist_ok=True)

        self.errors: List[Dict[str, Any]] = []
        self.error_counts: Dict[str, int] = defaultdict(int)

    def report_error(
        self,
        error: Exception,
        context: Dict[str, Any] = None,
        severity: str = "error"
    ):
        """Report an error"""
        error_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": type(error).__name__,
            "message": str(error),
            "severity": severity,
            "context": context or {},
            "traceback": self._get_traceback(error),
        }

        self.errors.append(error_entry)
        self.error_counts[type(error).__name__] += 1

        # Save to file
        error_file = self.report_dir / f"error_{int(time.time())}.json"
        with open(error_file, "w") as f:
            json.dump(error_entry, f, indent=2)

    def _get_traceback(self, error: Exception) -> str:
        """Get error traceback"""
        import traceback
        return "".join(traceback.format_exception(type(error), error, error.__traceback__))

    def get_errors(
        self,
        error_type: Optional[str] = None,
        severity: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get reported errors"""
        errors = self.errors

        if error_type:
            errors = [e for e in errors if e["type"] == error_type]
        if severity:
            errors = [e for e in errors if e["severity"] == severity]

        return errors[-limit:]

    def get_error_summary(self) -> Dict[str, Any]:
        """Get error summary"""
        return {
            "total_errors": len(self.errors),
            "error_counts": dict(self.error_counts),
            "recent_errors": self.errors[-10:],
        }


class PerformanceMonitor:
    """Monitor performance metrics"""

    def __init__(self):
        self.metrics: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
        self.start_times: Dict[str, float] = {}

    def start_timer(self, name: str):
        """Start a timer"""
        self.start_times[name] = time.time()

    def stop_timer(self, name: str) -> float:
        """Stop a timer and record duration"""
        if name not in self.start_times:
            return 0

        duration = time.time() - self.start_times[name]
        self.metrics[name].append({
            "value": duration,
            "timestamp": datetime.now().isoformat(),
        })
        del self.start_times[name]
        return duration

    def record_metric(self, name: str, value: float):
        """Record a metric value"""
        self.metrics[name].append({
            "value": value,
            "timestamp": datetime.now().isoformat(),
        })

    def get_stats(self, name: str, window_minutes: int = 60) -> Dict[str, float]:
        """Get metric statistics"""
        if name not in self.metrics:
            return {}

        cutoff = datetime.now() - timedelta(minutes=window_minutes)
        recent = [
            m["value"] for m in self.metrics[name]
            if datetime.fromisoformat(m["timestamp"]) > cutoff
        ]

        if not recent:
            return {}

        return {
            "mean": sum(recent) / len(recent),
            "min": min(recent),
            "max": max(recent),
            "count": len(recent),
            "p50": sorted(recent)[len(recent) // 2],
            "p95": sorted(recent)[int(len(recent) * 0.95)],
            "p99": sorted(recent)[int(len(recent) * 0.99)],
        }

    def get_all_stats(self) -> Dict[str, Dict[str, float]]:
        """Get all metric statistics"""
        return {name: self.get_stats(name) for name in self.metrics}


class ResourceMonitor:
    """Monitor system resources"""

    def __init__(self, interval: float = 5.0):
        self.interval = interval
        self.metrics: Dict[str, List[Dict[str, Any]]] = {
            "cpu": [],
            "memory": [],
            "disk": [],
            "network": [],
        }
        self._monitoring = False
        self._task: Optional[asyncio.Task] = None

    async def start(self):
        """Start monitoring"""
        self._monitoring = True
        self._task = asyncio.create_task(self._monitor_loop())

    async def stop(self):
        """Stop monitoring"""
        self._monitoring = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _monitor_loop(self):
        """Main monitoring loop"""
        while self._monitoring:
            try:
                # CPU
                cpu_percent = psutil.cpu_percent(interval=0.1)
                self.metrics["cpu"].append({
                    "value": cpu_percent,
                    "timestamp": datetime.now().isoformat(),
                })

                # Memory
                memory = psutil.virtual_memory()
                self.metrics["memory"].append({
                    "value": memory.percent,
                    "used": memory.used,
                    "available": memory.available,
                    "timestamp": datetime.now().isoformat(),
                })

                # Disk
                disk = psutil.disk_usage("/")
                self.metrics["disk"].append({
                    "value": disk.percent,
                    "used": disk.used,
                    "free": disk.free,
                    "timestamp": datetime.now().isoformat(),
                })

                # Network
                net_io = psutil.net_io_counters()
                self.metrics["network"].append({
                    "bytes_sent": net_io.bytes_sent,
                    "bytes_recv": net_io.bytes_recv,
                    "timestamp": datetime.now().isoformat(),
                })

                # Trim old metrics
                for key in self.metrics:
                    if len(self.metrics[key]) > 1000:
                        self.metrics[key] = self.metrics[key][-1000:]

            except Exception as e:
                print(f"Resource monitor error: {e}")

            await asyncio.sleep(self.interval)

    def get_current(self) -> Dict[str, Any]:
        """Get current resource usage"""
        return {
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "memory_used_gb": psutil.virtual_memory().used / (1024**3),
            "disk_percent": psutil.disk_usage("/").percent,
            "disk_free_gb": psutil.disk_usage("/").free / (1024**3),
        }

    def get_history(self, metric: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Get metric history"""
        return self.metrics.get(metric, [])[-limit:]


class NetworkMonitor:
    """Monitor network requests"""

    def __init__(self):
        self.requests: List[Dict[str, Any]] = []
        self.responses: List[Dict[str, Any]] = []
        self.errors: List[Dict[str, Any]] = []

    def log_request(self, request):
        """Log a network request"""
        self.requests.append({
            "timestamp": datetime.now().isoformat(),
            "method": request.method,
            "url": request.url,
            "resource_type": request.resource_type,
            "headers": dict(request.headers),
        })

    def log_response(self, response):
        """Log a network response"""
        self.responses.append({
            "timestamp": datetime.now().isoformat(),
            "url": response.url,
            "status": response.status,
            "headers": dict(response.headers),
        })

    def log_error(self, error):
        """Log a network error"""
        self.errors.append({
            "timestamp": datetime.now().isoformat(),
            "error": str(error),
        })

    def get_summary(self) -> Dict[str, Any]:
        """Get network summary"""
        status_counts = defaultdict(int)
        for resp in self.responses:
            status_counts[resp["status"]] += 1

        return {
            "total_requests": len(self.requests),
            "total_responses": len(self.responses),
            "total_errors": len(self.errors),
            "status_counts": dict(status_counts),
        }

    def get_requests(
        self,
        method: Optional[str] = None,
        resource_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get filtered requests"""
        requests = self.requests

        if method:
            requests = [r for r in requests if r["method"] == method]
        if resource_type:
            requests = [r for r in requests if r["resource_type"] == resource_type]

        return requests[-limit:]


class ConsoleLogger:
    """Capture browser console logs"""

    def __init__(self):
        self.logs: List[Dict[str, Any]] = []

    def log(self, message, level: str = "info"):
        """Log a console message"""
        self.logs.append({
            "timestamp": datetime.now().isoformat(),
            "level": level,
            "message": str(message),
        })

    def get_logs(self, level: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """Get console logs"""
        logs = self.logs
        if level:
            logs = [l for l in logs if l["level"] == level]
        return logs[-limit:]

    def clear(self):
        """Clear logs"""
        self.logs.clear()


class Breakpoint:
    """Debug breakpoint"""

    def __init__(self, condition: Optional[str] = None, action: Optional[str] = None):
        self.id = str(id(self))
        self.condition = condition
        self.action = action
        self.enabled = True
        self.hit_count = 0

    def should_break(self, context: Dict[str, Any]) -> bool:
        """Check if breakpoint should trigger"""
        if not self.enabled:
            return False

        self.hit_count += 1

        if self.condition:
            # Simple condition evaluation
            try:
                return eval(self.condition, {"__builtins__": {}}, context)
            except:
                return True

        return True


class DebugMode:
    """Debug mode for step-by-step execution"""

    def __init__(self):
        self.enabled = False
        self.breakpoints: Dict[str, Breakpoint] = {}
        self.step_mode = False
        self.paused = False
        self.current_step = 0
        self.execution_history: List[Dict[str, Any]] = []

    def enable(self):
        """Enable debug mode"""
        self.enabled = True

    def disable(self):
        """Disable debug mode"""
        self.enabled = False

    def add_breakpoint(self, breakpoint: Breakpoint):
        """Add a breakpoint"""
        self.breakpoints[breakpoint.id] = breakpoint

    def remove_breakpoint(self, breakpoint_id: str):
        """Remove a breakpoint"""
        self.breakpoints.pop(breakpoint_id, None)

    async def check_breakpoint(self, step: int, context: Dict[str, Any]) -> bool:
        """Check if execution should pause"""
        if not self.enabled:
            return False

        # Step mode
        if self.step_mode:
            self.paused = True
            await self._wait_for_resume()
            return True

        # Check breakpoints
        for bp in self.breakpoints.values():
            if bp.should_break(context):
                self.paused = True
                await self._wait_for_resume()
                return True

        return False

    async def _wait_for_resume(self):
        """Wait for user to resume execution"""
        while self.paused:
            await asyncio.sleep(0.1)

    def resume(self):
        """Resume execution"""
        self.paused = False

    def step(self):
        """Execute next step"""
        self.paused = False
        self.step_mode = True

    def continue_execution(self):
        """Continue execution until next breakpoint"""
        self.paused = False
        self.step_mode = False

    def record_step(self, step: int, action: str, params: Dict[str, Any], result: Any):
        """Record execution step"""
        self.execution_history.append({
            "step": step,
            "action": action,
            "params": params,
            "result": str(result)[:200],
            "timestamp": datetime.now().isoformat(),
        })
        self.current_step = step


class LiveDOMInspector:
    """Inspect DOM elements in real-time"""

    def __init__(self):
        self.selected_element: Optional[Dict[str, Any]] = None
        self.element_history: List[Dict[str, Any]] = []

    async def inspect_element(self, page, selector: str) -> Dict[str, Any]:
        """Inspect a DOM element"""
        element_info = await page.evaluate(f"""
        (selector) => {{
            const el = document.querySelector(selector);
            if (!el) return null;

            const rect = el.getBoundingClientRect();
            const styles = window.getComputedStyle(el);

            return {{
                tag: el.tagName.toLowerCase(),
                id: el.id,
                classes: Array.from(el.classList),
                attributes: Object.fromEntries(
                    Array.from(el.attributes).map(a => [a.name, a.value])
                ),
                text: el.textContent?.trim().substring(0, 500),
                innerHTML: el.innerHTML.substring(0, 1000),
                bounds: {{
                    x: rect.x,
                    y: rect.y,
                    width: rect.width,
                    height: rect.height,
                }},
                styles: {{
                    display: styles.display,
                    visibility: styles.visibility,
                    opacity: styles.opacity,
                    position: styles.position,
                    zIndex: styles.zIndex,
                }},
                children: el.children.length,
                parent: el.parentElement?.tagName.toLowerCase(),
            }};
        }}
        """, selector)

        if element_info:
            self.selected_element = element_info
            self.element_history.append(element_info)

        return element_info or {}

    async def get_element_tree(self, page, max_depth: int = 5) -> Dict[str, Any]:
        """Get DOM tree structure"""
        return await page.evaluate(f"""
        (maxDepth) => {{
            function getNode(el, depth) {{
                if (depth > maxDepth) return null;

                return {{
                    tag: el.tagName.toLowerCase(),
                    id: el.id || undefined,
                    classes: Array.from(el.classList).length > 0 ?
                        Array.from(el.classList) : undefined,
                    children: Array.from(el.children)
                        .map(c => getNode(c, depth + 1))
                        .filter(Boolean),
                }};
            }}

            return getNode(document.body, 0);
        }}
        """, max_depth)

    async def highlight_element(self, page, selector: str):
        """Highlight an element on the page"""
        await page.evaluate(f"""
        (selector) => {{
            // Remove existing highlights
            document.querySelectorAll('.omega-highlight').forEach(el => {{
                el.classList.remove('omega-highlight');
                el.style.outline = '';
            }});

            // Add highlight
            const el = document.querySelector(selector);
            if (el) {{
                el.classList.add('omega-highlight');
                el.style.outline = '3px solid #ff0000';
                el.style.outlineOffset = '2px';
                el.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
            }}
        }}
        """, selector)

    async def remove_highlight(self, page):
        """Remove all highlights"""
        await page.evaluate("""
        () => {
            document.querySelectorAll('.omega-highlight').forEach(el => {
                el.classList.remove('omega-highlight');
                el.style.outline = '';
            });
        }
        """)


class WebDashboard:
    """Web-based dashboard for monitoring"""

    def __init__(self, port: int = 8080):
        self.port = port
        self.app = None
        self._setup_app()

    def _setup_app(self):
        """Set up web application"""
        try:
            from aiohttp import web
            self.app = web.Application()
            self._setup_routes()
        except ImportError:
            print("aiohttp not installed. Dashboard disabled.")

    def _setup_routes(self):
        """Set up API routes"""
        if not self.app:
            return

        from aiohttp import web

        self.app.router.add_get("/", self._handle_index)
        self.app.router.add_get("/api/status", self._handle_status)
        self.app.router.add_get("/api/workflows", self._handle_workflows)
        self.app.router.add_get("/api/logs", self._handle_logs)
        self.app.router.add_get("/api/errors", self._handle_errors)
        self.app.router.add_get("/api/resources", self._handle_resources)

    async def _handle_index(self, request):
        """Handle dashboard index"""
        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Omega Browser Agent Dashboard</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 20px; background: #1a1a1a; color: #fff; }
                .card { background: #2a2a2a; padding: 20px; margin: 10px 0; border-radius: 8px; }
                .metric { display: inline-block; margin: 10px 20px; }
                .metric-value { font-size: 2em; font-weight: bold; color: #4CAF50; }
                .metric-label { font-size: 0.9em; color: #888; }
                h1 { color: #4CAF50; }
                h2 { color: #ddd; }
                table { width: 100%; border-collapse: collapse; }
                th, td { padding: 10px; text-align: left; border-bottom: 1px solid #333; }
                th { background: #333; }
                .status-running { color: #4CAF50; }
                .status-failed { color: #f44336; }
                .status-pending { color: #ff9800; }
            </style>
        </head>
        <body>
            <h1>🤖 Omega Browser Agent Dashboard</h1>
            <div id="status" class="card">
                <h2>System Status</h2>
                <div class="metric">
                    <div class="metric-value" id="cpu">-</div>
                    <div class="metric-label">CPU %</div>
                </div>
                <div class="metric">
                    <div class="metric-value" id="memory">-</div>
                    <div class="metric-label">Memory %</div>
                </div>
                <div class="metric">
                    <div class="metric-value" id="disk">-</div>
                    <div class="metric-label">Disk %</div>
                </div>
            </div>
            <div id="workflows" class="card">
                <h2>Workflows</h2>
                <table>
                    <thead>
                        <tr><th>Name</th><th>Status</th><th>Created</th></tr>
                    </thead>
                    <tbody id="workflow-list"></tbody>
                </table>
            </div>
            <div id="logs" class="card">
                <h2>Recent Logs</h2>
                <pre id="log-output" style="max-height: 400px; overflow-y: auto;"></pre>
            </div>
            <script>
                async function updateDashboard() {
                    try {
                        const resources = await (await fetch('/api/resources')).json();
                        document.getElementById('cpu').textContent = resources.cpu_percent?.toFixed(1) || '-';
                        document.getElementById('memory').textContent = resources.memory_percent?.toFixed(1) || '-';
                        document.getElementById('disk').textContent = resources.disk_percent?.toFixed(1) || '-';

                        const workflows = await (await fetch('/api/workflows')).json();
                        const tbody = document.getElementById('workflow-list');
                        tbody.innerHTML = workflows.map(w =>
                            `<tr>
                                <td>${w.name}</td>
                                <td class="status-${w.status}">${w.status}</td>
                                <td>${w.created_at}</td>
                            </tr>`
                        ).join('');

                        const logs = await (await fetch('/api/logs')).json();
                        document.getElementById('log-output').textContent =
                            logs.map(l => `[${l.timestamp}] ${l.level}: ${l.message}`).join('\\n');
                    } catch (e) {
                        console.error('Update error:', e);
                    }
                }

                updateDashboard();
                setInterval(updateDashboard, 5000);
            </script>
        </body>
        </html>
        """
        from aiohttp import web
        return web.Response(text=html, content_type="text/html")

    async def _handle_status(self, request):
        """Handle status API"""
        from aiohttp import web
        return web.json_response({"status": "running"})

    async def _handle_workflows(self, request):
        """Handle workflows API"""
        from aiohttp import web
        return web.json_response([])

    async def _handle_logs(self, request):
        """Handle logs API"""
        from aiohttp import web
        return web.json_response([])

    async def _handle_errors(self, request):
        """Handle errors API"""
        from aiohttp import web
        return web.json_response([])

    async def _handle_resources(self, request):
        """Handle resources API"""
        from aiohttp import web
        return web.json_response({
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_percent": psutil.disk_usage("/").percent,
        })

    async def start(self):
        """Start the dashboard server"""
        if self.app:
            from aiohttp import web
            runner = web.AppRunner(self.app)
            await runner.setup()
            site = web.TCPSite(runner, "localhost", self.port)
            await site.start()
            print(f"Dashboard running at http://localhost:{self.port}")


class VideoRecorder:
    """Record browser sessions as video"""

    def __init__(self, output_dir: str = ".omega_videos"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.recording = False
        self.frames: List[bytes] = []
        self.fps = 10

    async def start_recording(self, page, fps: int = 10):
        """Start recording"""
        self.recording = True
        self.frames = []
        self.fps = fps

        while self.recording:
            try:
                screenshot = await page.screenshot(type="png")
                self.frames.append(screenshot)
            except Exception:
                pass
            await asyncio.sleep(1.0 / fps)

    async def stop_recording(self, filename: Optional[str] = None) -> str:
        """Stop recording and save video"""
        self.recording = False

        if not filename:
            filename = f"recording_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"

        output_path = self.output_dir / filename

        # Save frames as images (video encoding would need ffmpeg)
        frames_dir = self.output_dir / f"frames_{int(time.time())}"
        frames_dir.mkdir(exist_ok=True)

        for i, frame in enumerate(self.frames):
            frame_path = frames_dir / f"frame_{i:06d}.png"
            with open(frame_path, "wb") as f:
                f.write(frame)

        print(f"Saved {len(self.frames)} frames to {frames_dir}")
        return str(frames_dir)


class Monitoring:
    """
    Complete monitoring system
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

        # Components
        self.action_logger = ActionLogger(self.config.get("log_dir", ".omega_logs"))
        self.error_reporter = ErrorReporter(self.config.get("error_dir", ".omega_errors"))
        self.performance_monitor = PerformanceMonitor()
        self.resource_monitor = ResourceMonitor()
        self.network_monitor = NetworkMonitor()
        self.console_logger = ConsoleLogger()
        self.debug_mode = DebugMode()
        self.dom_inspector = LiveDOMInspector()
        self.video_recorder = VideoRecorder(self.config.get("video_dir", ".omega_videos"))
        self.dashboard = WebDashboard(self.config.get("dashboard_port", 8080))

        # State
        self._monitoring = False

    async def start(self):
        """Start monitoring"""
        self._monitoring = True
        await self.resource_monitor.start()

        if self.config.get("enable_dashboard", False):
            await self.dashboard.start()

    async def stop(self):
        """Stop monitoring"""
        self._monitoring = False
        await self.resource_monitor.stop()

    def get_all_stats(self) -> Dict[str, Any]:
        """Get all monitoring statistics"""
        return {
            "actions": self.action_logger.get_summary(),
            "errors": self.error_reporter.get_error_summary(),
            "performance": self.performance_monitor.get_all_stats(),
            "resources": self.resource_monitor.get_current(),
            "network": self.network_monitor.get_summary(),
        }
