"""
Omega Browser Agent - Error Tracking

Sentry integration, error grouping, breadcrumbs, and user context management.
Falls back gracefully when Sentry SDK is not installed.
"""

import logging
import sys
import threading
import traceback
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple, Type, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional Sentry import
# ---------------------------------------------------------------------------

try:
    import sentry_sdk
    from sentry_sdk import configure_scope, push_scope, capture_exception, capture_message
    from sentry_sdk.integrations.logging import LoggingIntegration

    SENTRY_AVAILABLE = True
except ImportError:
    SENTRY_AVAILABLE = False

# ---------------------------------------------------------------------------
# Breadcrumb store (works without Sentry)
# ---------------------------------------------------------------------------


class BreadcrumbStore:
    """Thread-safe ring buffer for breadcrumbs.

    Breadcrumbs are lightweight records of events leading up to an error,
    useful for debugging even without Sentry.
    """

    def __init__(self, max_crumbs: int = 50):
        self.max_crumbs = max_crumbs
        self._lock = threading.Lock()
        self._crumbs: Deque[Dict[str, Any]] = deque(maxlen=max_crumbs)

    def record(
        self,
        message: str,
        category: str = "default",
        level: str = "info",
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Add a breadcrumb."""
        crumb = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": message,
            "category": category,
            "level": level,
        }
        if data:
            crumb["data"] = data

        with self._lock:
            self._crumbs.append(crumb)

        # Also push to Sentry if available
        if SENTRY_AVAILABLE:
            try:
                sentry_sdk.add_breadcrumb(
                    message=message,
                    category=category,
                    level=level,
                    data=data,
                )
            except Exception:
                pass

    def get_all(self) -> List[Dict[str, Any]]:
        """Return all stored breadcrumbs (oldest first)."""
        with self._lock:
            return list(self._crumbs)

    def clear(self) -> None:
        with self._lock:
            self._crumbs.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._crumbs)


# ---------------------------------------------------------------------------
# Error grouper
# ---------------------------------------------------------------------------


class ErrorGrouper:
    """Groups similar errors by type + location fingerprint."""

    def __init__(self):
        self._lock = threading.Lock()
        self._groups: Dict[str, Dict[str, Any]] = {}

    def fingerprint(self, exc: BaseException) -> str:
        """Generate a fingerprint string for an exception."""
        tb = exc.__traceback__
        frames = []
        while tb is not None:
            frame = tb.tb_frame
            frames.append(f"{frame.f_code.co_filename}:{tb.tb_lineno}:{frame.f_code.co_name}")
            tb = tb.tb_next

        key_parts = [type(exc).__name__] + frames[-3:]  # last 3 frames
        return "|".join(key_parts)

    def record(self, exc: BaseException, extra: Optional[Dict[str, Any]] = None) -> str:
        """Record an exception and return its group fingerprint."""
        fp = self.fingerprint(exc)
        with self._lock:
            if fp not in self._groups:
                self._groups[fp] = {
                    "fingerprint": fp,
                    "exception_type": type(exc).__name__,
                    "message": str(exc),
                    "first_seen": datetime.now(timezone.utc).isoformat(),
                    "last_seen": datetime.now(timezone.utc).isoformat(),
                    "count": 0,
                    "sample_traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
                }
            group = self._groups[fp]
            group["count"] += 1
            group["last_seen"] = datetime.now(timezone.utc).isoformat()
            if extra:
                group.setdefault("extra", {}).update(extra)
        return fp

    def get_groups(self) -> List[Dict[str, Any]]:
        """Return all error groups sorted by count (descending)."""
        with self._lock:
            return sorted(self._groups.values(), key=lambda g: g["count"], reverse=True)

    def get_group(self, fingerprint: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._groups.get(fingerprint)

    def clear(self) -> None:
        with self._lock:
            self._groups.clear()


# ---------------------------------------------------------------------------
# User context
# ---------------------------------------------------------------------------


class UserContext:
    """Manage user/session identity attached to error reports."""

    def __init__(self):
        self._lock = threading.Lock()
        self._data: Dict[str, Any] = {}

    def set(self, user_id: str, **extra: Any) -> None:
        """Set the current user identity."""
        with self._lock:
            self._data = {"user_id": user_id, **extra}

        if SENTRY_AVAILABLE:
            try:
                with configure_scope() as scope:
                    scope.user = {"id": user_id, **extra}
            except Exception:
                pass

    def get(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._data)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

        if SENTRY_AVAILABLE:
            try:
                with configure_scope() as scope:
                    scope.user = None
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Main error tracker
# ---------------------------------------------------------------------------


class ErrorTracker:
    """Central error tracking with optional Sentry integration.

    Features:
    - Breadcrumb recording
    - Error grouping / deduplication
    - User context injection
    - Sentry integration (when SDK installed and DSN configured)
    - Local error log for offline / fallback use
    """

    def __init__(
        self,
        sentry_dsn: Optional[str] = None,
        environment: str = "development",
        release: Optional[str] = None,
        sample_rate: float = 1.0,
        traces_sample_rate: float = 0.0,
        max_breadcrumbs: int = 50,
        enable_logging_integration: bool = True,
        tags: Optional[Dict[str, str]] = None,
    ):
        self.environment = environment
        self.release = release
        self.tags = tags or {}
        self.breadcrumbs = BreadcrumbStore(max_crumbs=max_breadcrumbs)
        self.error_grouper = ErrorGrouper()
        self.user_context = UserContext()
        self._local_errors: Deque[Dict[str, Any]] = deque(maxlen=500)
        self._lock = threading.Lock()
        self._sentry_initialized = False

        # Additional context that will be attached to every event
        self._extra_context: Dict[str, Any] = {}

        # Hooks
        self._before_capture: List[Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]] = []

        # Initialise Sentry if DSN is provided
        if sentry_dsn:
            self.init_sentry(
                dsn=sentry_dsn,
                sample_rate=sample_rate,
                traces_sample_rate=traces_sample_rate,
                enable_logging_integration=enable_logging_integration,
            )

    # ---- Sentry ----

    def init_sentry(
        self,
        dsn: str,
        sample_rate: float = 1.0,
        traces_sample_rate: float = 0.0,
        enable_logging_integration: bool = True,
    ) -> None:
        """Initialise the Sentry SDK."""
        if not SENTRY_AVAILABLE:
            logger.warning("sentry-sdk is not installed; error tracking will use local storage only")
            return

        integrations = []
        if enable_logging_integration:
            integrations.append(
                LoggingIntegration(
                    level=logging.INFO,        # breadcrumbs from INFO+
                    event_level=logging.ERROR,  # send events from ERROR+
                )
            )

        sentry_sdk.init(
            dsn=dsn,
            environment=self.environment,
            release=self.release,
            sample_rate=sample_rate,
            traces_sample_rate=traces_sample_rate,
            integrations=integrations,
            before_send=self._sentry_before_send,
        )

        # Apply global tags
        with configure_scope() as scope:
            for k, v in self.tags.items():
                scope.set_tag(k, v)

        self._sentry_initialized = True
        logger.info("Sentry error tracking initialised (env=%s)", self.environment)

    def _sentry_before_send(self, event: Dict[str, Any], hint: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Sentry before-send hook that runs user-registered hooks."""
        for hook in self._before_capture:
            try:
                result = hook(event)
                if result is not None:
                    event = result
                else:
                    return None  # hook vetoed the event
            except Exception:
                logger.exception("before_capture hook failed")
        return event

    # ---- Hooks ----

    def before_capture(self, fn: Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]) -> Callable:
        """Register a hook called before each Sentry event.  Return *None* to suppress."""
        self._before_capture.append(fn)
        return fn

    # ---- Context ----

    def set_tag(self, key: str, value: str) -> None:
        """Set a tag on all subsequent events."""
        self.tags[key] = value
        if SENTRY_AVAILABLE and self._sentry_initialized:
            try:
                with configure_scope() as scope:
                    scope.set_tag(key, value)
            except Exception:
                pass

    def set_extra(self, key: str, value: Any) -> None:
        """Set extra context data attached to every event."""
        self._extra_context[key] = value
        if SENTRY_AVAILABLE and self._sentry_initialized:
            try:
                with configure_scope() as scope:
                    scope.set_extra(key, value)
            except Exception:
                pass

    def set_user(self, user_id: str, **extra: Any) -> None:
        """Identify the current user."""
        self.user_context.set(user_id, **extra)

    def clear_user(self) -> None:
        self.user_context.clear()

    # ---- Breadcrumbs ----

    def add_breadcrumb(
        self,
        message: str,
        category: str = "default",
        level: str = "info",
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record a breadcrumb."""
        self.breadcrumbs.record(message, category=category, level=level, data=data)

    # ---- Capture ----

    def capture_exception(
        self,
        exc: Optional[BaseException] = None,
        message: Optional[str] = None,
        level: str = "error",
        extra: Optional[Dict[str, Any]] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> str:
        """Capture an exception (or message) and return its event ID.

        If *exc* is ``None`` the current exception info is used (from ``sys.exc_info()``).
        """
        if exc is None:
            exc_info = sys.exc_info()
            if exc_info[1] is not None:
                exc = exc_info[1]

        # Local record
        event_id = uuid.uuid4().hex
        local_record = {
            "event_id": event_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "message": message or (str(exc) if exc else ""),
            "exception_type": type(exc).__name__ if exc else None,
            "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)) if exc else None,
            "breadcrumbs": self.breadcrumbs.get_all()[-20:],
            "user": self.user_context.get(),
            "tags": {**self.tags, **(tags or {})},
            "extra": {**self._extra_context, **(extra or {})},
        }
        with self._lock:
            self._local_errors.append(local_record)

        # Group
        if exc is not None:
            self.error_grouper.record(exc, extra=extra)

        # Sentry
        if SENTRY_AVAILABLE and self._sentry_initialized:
            try:
                with push_scope() as scope:
                    scope.level = level
                    if tags:
                        for k, v in tags.items():
                            scope.set_tag(k, v)
                    if extra:
                        for k, v in extra.items():
                            scope.set_extra(k, v)

                    if exc is not None:
                        sentry_event_id = capture_exception(exc)
                    else:
                        sentry_event_id = capture_message(message or "Unknown error", level=level)

                    if sentry_event_id:
                        event_id = sentry_event_id
            except Exception:
                logger.exception("Failed to send event to Sentry")
        else:
            # Log locally so it is not silently lost
            logger.log(
                getattr(logging, level.upper(), logging.ERROR),
                "[%s] %s",
                event_id,
                message or str(exc) or "Unknown error",
                exc_info=exc if exc else False,
            )

        return event_id

    def capture_message(
        self,
        message: str,
        level: str = "info",
        extra: Optional[Dict[str, Any]] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> str:
        """Capture a plain message (no exception)."""
        return self.capture_exception(
            exc=None, message=message, level=level, extra=extra, tags=tags
        )

    # ---- Access ----

    def get_local_errors(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Return the most recent local error records."""
        with self._lock:
            items = list(self._local_errors)
        return items[-limit:]

    def get_error_summary(self) -> Dict[str, Any]:
        """Return a summary of tracked errors grouped by type."""
        groups = self.error_grouper.get_groups()
        return {
            "total_groups": len(groups),
            "total_errors": sum(g["count"] for g in groups),
            "groups": groups[:20],
        }

    # ---- Context manager ----

    @contextmanager
    def task_context(
        self,
        task_name: str,
        user_id: Optional[str] = None,
        **extra: Any,
    ):
        """Context manager that sets task context and captures any unhandled exceptions.

        Usage::

            with tracker.task_context("checkout_flow", user_id="u123"):
                do_stuff()
        """
        self.add_breadcrumb(f"Starting task: {task_name}", category="task", level="info")
        self.set_extra("current_task", task_name)
        if user_id:
            self.set_user(user_id)

        try:
            yield self
            self.add_breadcrumb(f"Completed task: {task_name}", category="task", level="info")
        except Exception as exc:
            self.add_breadcrumb(f"Task failed: {task_name}", category="task", level="error")
            self.capture_exception(exc, extra={"task": task_name, **extra})
            raise
        finally:
            self.set_extra("current_task", None)

    # ---- Convenience decorator ----

    def track(
        self,
        task_name: Optional[str] = None,
        reraise: bool = True,
        level: str = "error",
    ):
        """Decorator that captures exceptions from the wrapped function.

        Usage::

            @tracker.track(task_name="fetch_data")
            def fetch_data():
                ...
        """

        def decorator(fn):
            nonlocal task_name
            if task_name is None:
                task_name_ = fn.__qualname__
            else:
                task_name_ = task_name

            def wrapper(*args, **kwargs):
                self.add_breadcrumb(f"Calling {task_name_}", category="function", level="debug")
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    self.capture_exception(
                        exc,
                        message=f"Exception in {task_name_}",
                        level=level,
                        extra={"function": task_name_},
                    )
                    if reraise:
                        raise
                    return None

            return wrapper

        return decorator


# ---------------------------------------------------------------------------
# Convenience factory
# ---------------------------------------------------------------------------

_default_tracker: Optional[ErrorTracker] = None


def get_error_tracker(**kwargs: Any) -> ErrorTracker:
    """Return (and lazily create) a module-level default ErrorTracker."""
    global _default_tracker
    if _default_tracker is None:
        _default_tracker = ErrorTracker(**kwargs)
    return _default_tracker


def setup_error_tracking(
    sentry_dsn: Optional[str] = None,
    environment: str = "development",
    release: Optional[str] = None,
    sample_rate: float = 1.0,
    traces_sample_rate: float = 0.0,
    max_breadcrumbs: int = 50,
    tags: Optional[Dict[str, str]] = None,
) -> ErrorTracker:
    """Create and register the module-level ErrorTracker."""
    global _default_tracker
    _default_tracker = ErrorTracker(
        sentry_dsn=sentry_dsn,
        environment=environment,
        release=release,
        sample_rate=sample_rate,
        traces_sample_rate=traces_sample_rate,
        max_breadcrumbs=max_breadcrumbs,
        tags=tags,
    )
    return _default_tracker
