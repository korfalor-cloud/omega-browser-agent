"""
Omega Browser Agent - Structured Logging System

Provides JSON structured logging, log-level management, file rotation,
console and file handlers, context injection, and performance logging.
"""

import json
import logging
import logging.handlers
import sys
import threading
import time
import traceback
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Union


# ---------------------------------------------------------------------------
# Context management (thread-local)
# ---------------------------------------------------------------------------

_context = threading.local()


def get_context() -> Dict[str, Any]:
    """Return the current thread-local log context."""
    if not hasattr(_context, "data"):
        _context.data = {}
    return _context.data


def set_context(**kwargs: Any) -> None:
    """Add key/value pairs to the current thread-local context."""
    ctx = get_context()
    ctx.update(kwargs)


def clear_context(**keys: str) -> None:
    """Remove specific keys (or all) from the thread-local context."""
    ctx = get_context()
    if not keys:
        ctx.clear()
    else:
        for k in keys:
            ctx.pop(k, None)


def generate_request_id() -> str:
    """Generate and store a unique request id, returning it."""
    rid = uuid.uuid4().hex[:12]
    set_context(request_id=rid)
    return rid


@contextmanager
def log_context(**kwargs: Any):
    """Context manager that sets temporary log context and restores on exit."""
    previous = get_context().copy()
    set_context(**kwargs)
    try:
        yield
    finally:
        _context.data = previous


# ---------------------------------------------------------------------------
# JSON formatter
# ---------------------------------------------------------------------------


class JSONFormatter(logging.Formatter):
    """Emit each log record as a single JSON line."""

    def __init__(
        self,
        include_stacktrace: bool = True,
        static_fields: Optional[Dict[str, str]] = None,
    ):
        super().__init__()
        self.include_stacktrace = include_stacktrace
        self.static_fields = static_fields or {}

    def format(self, record: logging.LogRecord) -> str:
        entry: Dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "thread": record.thread,
            "thread_name": record.threadName,
            "process": record.process,
        }

        # Merge thread-local context
        ctx = get_context()
        if ctx:
            entry["context"] = dict(ctx)

        # Merge static fields
        if self.static_fields:
            entry.update(self.static_fields)

        # Attach extra fields placed on the record
        standard = logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
        extras = {k: v for k, v in record.__dict__.items() if k not in standard and k != "message"}
        if extras:
            entry["extra"] = extras

        # Performance data
        if hasattr(record, "duration_ms"):
            entry["duration_ms"] = record.duration_ms

        # Exception info
        if record.exc_info and record.exc_info[0] is not None:
            entry["exception"] = {
                "type": record.exc_info[0].__name__,
                "message": str(record.exc_info[1]),
            }
            if self.include_stacktrace:
                entry["exception"]["traceback"] = self.formatException(record.exc_info)

        return json.dumps(entry, default=str, ensure_ascii=False)


class HumanReadableFormatter(logging.Formatter):
    """Colourised console formatter for development use."""

    COLOURS = {
        "DEBUG": "\033[36m",     # cyan
        "INFO": "\033[32m",      # green
        "WARNING": "\033[33m",   # yellow
        "ERROR": "\033[31m",     # red
        "CRITICAL": "\033[35m",  # magenta
    }
    RESET = "\033[0m"

    def __init__(self, use_colour: bool = True):
        super().__init__()
        self.use_colour = use_colour

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        level = record.levelname.ljust(8)
        if self.use_colour and sys.stderr.isatty():
            colour = self.COLOURS.get(record.levelname, "")
            level = f"{colour}{level}{self.RESET}"

        ctx = get_context()
        ctx_str = ""
        if ctx:
            parts = [f"{k}={v}" for k, v in ctx.items()]
            ctx_str = " [" + " ".join(parts) + "]"

        msg = f"{ts} {level} {record.name}{ctx_str} - {record.getMessage()}"

        if record.exc_info and record.exc_info[0] is not None:
            msg += "\n" + self.formatException(record.exc_info)

        return msg


# ---------------------------------------------------------------------------
# Performance logging helpers
# ---------------------------------------------------------------------------

class PerformanceTimer:
    """Simple wall-clock timer for measuring operation duration."""

    def __init__(self, name: str, logger_instance: Optional[logging.Logger] = None):
        self.name = name
        self.logger = logger_instance or logging.getLogger("omega_agent.perf")
        self._start: Optional[float] = None
        self._end: Optional[float] = None

    def __enter__(self) -> "PerformanceTimer":
        self.start()
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.stop()

    def start(self) -> None:
        self._start = time.perf_counter()

    def stop(self, extra: Optional[Dict[str, Any]] = None) -> float:
        if self._start is None:
            raise RuntimeError("Timer was never started")
        self._end = time.perf_counter()
        duration_ms = (self._end - self._start) * 1000

        record = self.logger.makeRecord(
            self.logger.name,
            logging.INFO,
            "(perf)",
            0,
            f"{self.name} completed in {duration_ms:.2f}ms",
            (),
            None,
        )
        record.duration_ms = round(duration_ms, 2)
        if extra:
            for k, v in extra.items():
                setattr(record, k, v)
        self.logger.handle(record)
        return duration_ms

    @property
    def elapsed_ms(self) -> Optional[float]:
        if self._start is None:
            return None
        end = self._end or time.perf_counter()
        return (end - self._start) * 1000


def log_performance(
    logger_instance: logging.Logger,
    operation: str,
    duration_ms: float,
    **extra: Any,
) -> None:
    """Emit a structured performance log entry."""
    record = logger_instance.makeRecord(
        logger_instance.name,
        logging.INFO,
        "(perf)",
        0,
        f"{operation} took {duration_ms:.2f}ms",
        (),
        None,
    )
    record.duration_ms = round(duration_ms, 2)
    for k, v in extra.items():
        setattr(record, k, v)
    logger_instance.handle(record)


# ---------------------------------------------------------------------------
# Recent-log buffer (useful for attaching breadcrumbs to errors)
# ---------------------------------------------------------------------------

class RecentLogBuffer(logging.Handler):
    """In-memory ring buffer that keeps the *N* most recent log records."""

    def __init__(self, capacity: int = 200):
        super().__init__()
        self.capacity = capacity
        self._buffer: Deque[Dict[str, Any]] = deque(maxlen=capacity)

    def emit(self, record: logging.LogRecord) -> None:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        self._buffer.append(entry)

    def get_breadcrumbs(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return recent log entries (oldest first)."""
        items = list(self._buffer)
        if limit is not None:
            items = items[-limit:]
        return items


# ---------------------------------------------------------------------------
# Logger factory
# ---------------------------------------------------------------------------

# Module-level singletons
_root_configured = False
_recent_buffer: Optional[RecentLogBuffer] = None


def setup_logging(
    level: Union[str, int] = "INFO",
    log_file: Optional[Union[str, Path]] = None,
    max_bytes: int = 10_485_760,
    backup_count: int = 5,
    json_format: bool = True,
    console: bool = True,
    static_fields: Optional[Dict[str, str]] = None,
    capture_warnings: bool = True,
    recent_buffer_size: int = 200,
) -> logging.Logger:
    """Configure the root ``omega_agent`` logger.

    This function is idempotent -- calling it multiple times will reconfigure
    the handlers without duplicating them.
    """
    global _root_configured, _recent_buffer

    root = logging.getLogger("omega_agent")

    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    root.setLevel(level)

    # Remove existing handlers to avoid duplicates on re-init
    root.handlers.clear()

    # JSON or human-readable formatter
    if json_format:
        formatter: logging.Formatter = JSONFormatter(static_fields=static_fields)
    else:
        formatter = HumanReadableFormatter()

    # Console handler
    if console:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(level)
        if not json_format:
            console_handler.setFormatter(HumanReadableFormatter(use_colour=True))
        else:
            console_handler.setFormatter(formatter)
        root.addHandler(console_handler)

    # File handler with rotation
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            str(log_path),
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        # Always use JSON for the file regardless of console preference
        file_handler.setFormatter(JSONFormatter(static_fields=static_fields))
        root.addHandler(file_handler)

    # Recent-log ring buffer (always attach)
    _recent_buffer = RecentLogBuffer(capacity=recent_buffer_size)
    _recent_buffer.setLevel(logging.DEBUG)
    root.addHandler(_recent_buffer)

    # Capture stdlib warnings
    if capture_warnings:
        logging.captureWarnings(True)
        warnings_logger = logging.getLogger("py.warnings")
        warnings_logger.setLevel(logging.WARNING)

    _root_configured = True
    root.debug("Logging initialised (level=%s, file=%s)", logging.getLevelName(level), log_file)
    return root


def get_logger(name: str) -> logging.Logger:
    """Get (or create) a child logger under the ``omega_agent`` namespace.

    If :func:`setup_logging` has not been called yet, the logger will still
    work but will use the default stdlib configuration.
    """
    if not name.startswith("omega_agent."):
        name = f"omega_agent.{name}"
    return logging.getLogger(name)


def get_breadcrumbs(limit: int = 50) -> List[Dict[str, Any]]:
    """Return recent log entries from the ring buffer (useful for error tracking)."""
    if _recent_buffer is None:
        return []
    return _recent_buffer.get_breadcrumbs(limit)


# ---------------------------------------------------------------------------
# Convenience decorator
# ---------------------------------------------------------------------------


def log_call(
    logger_instance: Optional[logging.Logger] = None,
    level: int = logging.INFO,
    include_args: bool = False,
    include_result: bool = False,
):
    """Decorator that logs function entry, exit, and duration."""

    def decorator(fn):
        nonlocal logger_instance
        if logger_instance is None:
            logger_instance = logging.getLogger(f"omega_agent.{fn.__module__}")

        def wrapper(*args, **kwargs):
            log = logger_instance
            fn_name = fn.__qualname__
            extra: Dict[str, Any] = {}
            if include_args:
                extra["args"] = repr(args)
                extra["kwargs"] = repr(kwargs)

            log.log(level, ">>> %s", fn_name, extra=extra)
            start = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
                duration_ms = (time.perf_counter() - start) * 1000
                out: Dict[str, Any] = {"duration_ms": round(duration_ms, 2)}
                if include_result:
                    out["result"] = repr(result)
                log.log(level, "<<< %s (%.2fms)", fn_name, duration_ms, extra=out)
                return result
            except Exception as exc:
                duration_ms = (time.perf_counter() - start) * 1000
                log.error(
                    "!!! %s failed after %.2fms: %s",
                    fn_name,
                    duration_ms,
                    exc,
                    exc_info=True,
                )
                raise

        return wrapper

    return decorator
