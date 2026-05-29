"""
Service Worker - Registration, lifecycle management, Cache API interaction,
background sync, push notifications, and debugging for the Omega Browser Agent.
"""

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Union

from playwright.async_api import Page

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

SWEventHandler = Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]


class ServiceWorkerState(Enum):
    """Lifecycle states of a service worker."""
    INSTALLING = "installing"
    INSTALLED = "installed"
    ACTIVATING = "activating"
    ACTIVATED = "activated"
    REDUNDANT = "redundant"
    UNKNOWN = "unknown"


class SyncStatus(Enum):
    """Status of a background sync operation."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SUCCESS = "success"
    FAILED = "failed"
    RETRYING = "retrying"


class NotificationPermission(Enum):
    """Browser notification permission states."""
    GRANTED = "granted"
    DENIED = "denied"
    DEFAULT = "default"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ServiceWorkerRegistration:
    """Represents a registered service worker."""
    scope: str
    script_url: str
    state: ServiceWorkerState = ServiceWorkerState.UNKNOWN
    registration_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    active: bool = False
    installing_worker: Optional[str] = None
    waiting_worker: Optional[str] = None
    update_via_cache: str = "imports"
    registered_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "registration_id": self.registration_id,
            "scope": self.scope,
            "script_url": self.script_url,
            "state": self.state.value,
            "active": self.active,
            "installing_worker": self.installing_worker,
            "waiting_worker": self.waiting_worker,
            "update_via_cache": self.update_via_cache,
            "registered_at": self.registered_at,
            "last_updated": self.last_updated,
            "metadata": self.metadata,
        }


@dataclass
class CacheEntry:
    """An entry in the Cache API."""
    request_url: str
    response_body: Optional[str] = None
    response_status: int = 200
    response_headers: Dict[str, str] = field(default_factory=dict)
    cached_at: float = field(default_factory=time.time)
    ttl: Optional[float] = None
    entry_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def is_expired(self) -> bool:
        if self.ttl is None:
            return False
        return (time.time() - self.cached_at) > self.ttl


@dataclass
class SyncTag:
    """A background sync tag."""
    tag: str
    status: SyncStatus = SyncStatus.PENDING
    created_at: float = field(default_factory=time.time)
    attempts: int = 0
    max_retries: int = 3
    last_error: Optional[str] = None
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag": self.tag,
            "status": self.status.value,
            "created_at": self.created_at,
            "attempts": self.attempts,
            "max_retries": self.max_retries,
            "last_error": self.last_error,
            "payload": self.payload,
        }


@dataclass
class PushSubscription:
    """A push notification subscription."""
    endpoint: str
    keys_p256dh: str
    keys_auth: str
    expiration_time: Optional[float] = None
    subscription_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    active: bool = True

    def is_expired(self) -> bool:
        if self.expiration_time is None:
            return False
        return time.time() > self.expiration_time

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subscription_id": self.subscription_id,
            "endpoint": self.endpoint,
            "keys": {"p256dh": self.keys_p256dh, "auth": self.keys_auth},
            "expiration_time": self.expiration_time,
            "created_at": self.created_at,
            "active": self.active,
        }


@dataclass
class PushNotification:
    """A push notification payload."""
    title: str
    body: str = ""
    icon: Optional[str] = None
    badge: Optional[str] = None
    image: Optional[str] = None
    tag: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)
    actions: List[Dict[str, str]] = field(default_factory=list)
    require_interaction: bool = False
    silent: bool = False
    vibrate: Optional[List[int]] = None
    notification_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    sent_at: Optional[float] = None

    def to_show_options(self) -> Dict[str, Any]:
        options: Dict[str, Any] = {"body": self.body}
        if self.icon:
            options["icon"] = self.icon
        if self.badge:
            options["badge"] = self.badge
        if self.image:
            options["image"] = self.image
        if self.tag:
            options["tag"] = self.tag
        if self.data:
            options["data"] = self.data
        if self.actions:
            options["actions"] = self.actions
        if self.require_interaction:
            options["requireInteraction"] = True
        if self.silent:
            options["silent"] = True
        if self.vibrate:
            options["vibrate"] = self.vibrate
        return options


@dataclass
class CacheInfo:
    """Summary information about a Cache API cache."""
    name: str
    entry_count: int = 0
    urls: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Service Worker Manager
# ---------------------------------------------------------------------------

class ServiceWorkerManager:
    """
    Manages service worker registration, lifecycle, Cache API interaction,
    background sync, push notifications, and debugging on a Playwright page.
    """

    def __init__(self, page: Page):
        self._page = page
        self._registrations: Dict[str, ServiceWorkerRegistration] = {}
        self._sync_tags: Dict[str, SyncTag] = {}
        self._push_subscriptions: Dict[str, PushSubscription] = {}
        self._event_listeners: Dict[str, List[SWEventHandler]] = {}
        self._debug_enabled: bool = False
        self._intercepted_events: List[Dict[str, Any]] = []
        self._console_logs: List[Dict[str, Any]] = []

    # -- Registration -------------------------------------------------------

    async def register(
        self,
        script_url: str,
        scope: str = "/",
        update_via_cache: str = "imports",
        options: Optional[Dict[str, Any]] = None,
    ) -> ServiceWorkerRegistration:
        """Register a service worker via the browser Navigator API."""
        reg_opts = options or {}
        reg_opts["scope"] = scope
        reg_opts["updateViaCache"] = update_via_cache

        result = await self._page.evaluate(
            """(scriptUrl, options) => {
                return navigator.serviceWorker.register(scriptUrl, options)
                    .then(reg => ({
                        scope: reg.scope,
                        active: reg.active ? reg.active.scriptURL : null,
                        installing: reg.installing ? reg.installing.scriptURL : null,
                        waiting: reg.waiting ? reg.waiting.scriptURL : null,
                    }))
                    .catch(err => ({ error: err.message }));
            }""",
            [script_url, reg_opts],
        )

        if "error" in result:
            raise RuntimeError(f"Service worker registration failed: {result['error']}")

        state = ServiceWorkerState.UNKNOWN
        if result.get("active"):
            state = ServiceWorkerState.ACTIVATED
        elif result.get("installing"):
            state = ServiceWorkerState.INSTALLING
        elif result.get("waiting"):
            state = ServiceWorkerState.INSTALLED

        registration = ServiceWorkerRegistration(
            scope=result.get("scope", scope),
            script_url=script_url,
            state=state,
            active=result.get("active") is not None,
            installing_worker=result.get("installing"),
            waiting_worker=result.get("waiting"),
            update_via_cache=update_via_cache,
            metadata=reg_opts,
        )
        self._registrations[registration.registration_id] = registration
        logger.info("Registered service worker: %s (scope=%s)", script_url, scope)
        return registration

    async def unregister(self, scope: str = "/") -> bool:
        """Unregister a service worker for the given scope."""
        result = await self._page.evaluate(
            """(scope) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg) return { unregistered: false };
                        return reg.unregister().then(ok => ({ unregistered: ok }));
                    })
                    .catch(err => ({ error: err.message }));
            }""",
            [scope],
        )
        if "error" in result:
            raise RuntimeError(f"Unregister failed: {result['error']}")

        # Remove from local tracking
        to_remove = [
            rid for rid, r in self._registrations.items() if r.scope == scope
        ]
        for rid in to_remove:
            del self._registrations[rid]

        ok = result.get("unregistered", False)
        if ok:
            logger.info("Unregistered service worker (scope=%s)", scope)
        return ok

    async def get_registration(self, scope: str = "/") -> Optional[Dict[str, Any]]:
        """Get the active service worker registration info from the browser."""
        result = await self._page.evaluate(
            """(scope) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg) return null;
                        const a = reg.active;
                        const i = reg.installing;
                        const w = reg.waiting;
                        return {
                            scope: reg.scope,
                            active: a ? { state: a.state, scriptURL: a.scriptURL } : null,
                            installing: i ? { state: i.state, scriptURL: i.scriptURL } : null,
                            waiting: w ? { state: w.state, scriptURL: w.scriptURL } : null,
                            updateViaCache: reg.updateViaCache,
                        };
                    });
            }""",
            [scope],
        )
        return result

    async def update(self, scope: str = "/") -> Optional[Dict[str, Any]]:
        """Trigger a service worker update check."""
        result = await self._page.evaluate(
            """(scope) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg) return { error: 'No registration found' };
                        return reg.update().then(() => ({ updated: true }));
                    })
                    .catch(err => ({ error: err.message }));
            }""",
            [scope],
        )
        if result and result.get("updated"):
            # Refresh local state
            for reg in self._registrations.values():
                if reg.scope == scope:
                    reg.last_updated = time.time()
            logger.info("Service worker update triggered (scope=%s)", scope)
        return result

    async def get_registrations(self) -> List[ServiceWorkerRegistration]:
        """Return all locally tracked registrations."""
        return list(self._registrations.values())

    # -- Lifecycle Management -----------------------------------------------

    async def wait_for_state(
        self, state: str, scope: str = "/", timeout: float = 30.0
    ) -> bool:
        """Wait until the active service worker reaches the desired state."""
        js_state = state.lower()
        result = await self._page.evaluate(
            """([scope, desiredState, timeoutMs]) => {
                return new Promise((resolve, reject) => {
                    const timer = setTimeout(() => reject(new Error('Timeout')), timeoutMs);
                    navigator.serviceWorker.getRegistration(scope).then(reg => {
                        if (!reg) { clearTimeout(timer); reject(new Error('No registration')); return; }
                        const worker = reg.active || reg.installing || reg.waiting;
                        if (!worker) { clearTimeout(timer); reject(new Error('No worker')); return; }
                        if (worker.state === desiredState) { clearTimeout(timer); resolve(true); return; }
                        worker.addEventListener('statechange', () => {
                            if (worker.state === desiredState) { clearTimeout(timer); resolve(true); }
                        });
                    });
                }).catch(err => ({ error: err.message }));
            }""",
            [scope, js_state, int(timeout * 1000)],
        )
        if isinstance(result, dict) and "error" in result:
            logger.warning("wait_for_state failed: %s", result["error"])
            return False
        return result is True

    async def skip_waiting(self, scope: str = "/") -> bool:
        """Tell the waiting service worker to skipWaiting."""
        result = await self._page.evaluate(
            """(scope) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg || !reg.waiting) return { skipped: false };
                        reg.waiting.postMessage({ type: 'SKIP_WAITING' });
                        return { skipped: true };
                    });
            }""",
            [scope],
        )
        return result.get("skipped", False) if isinstance(result, dict) else False

    async def claim_clients(self, scope: str = "/") -> bool:
        """Tell the active service worker to claim all clients."""
        result = await self._page.evaluate(
            """(scope) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg || !reg.active) return { claimed: false };
                        reg.active.postMessage({ type: 'CLAIM_CLIENTS' });
                        return { claimed: true };
                    });
            }""",
            [scope],
        )
        return result.get("claimed", False) if isinstance(result, dict) else False

    async def post_message(self, message: Dict[str, Any], scope: str = "/") -> bool:
        """Send a message to the active service worker."""
        result = await self._page.evaluate(
            """([scope, message]) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg || !reg.active) return { sent: false };
                        reg.active.postMessage(message);
                        return { sent: true };
                    });
            }""",
            [scope, message],
        )
        return result.get("sent", False) if isinstance(result, dict) else False

    # -- Cache API ----------------------------------------------------------

    async def cache_open(self, cache_name: str) -> bool:
        """Open (or create) a named cache."""
        result = await self._page.evaluate(
            """(name) => {
                return caches.open(name).then(() => true).catch(e => ({ error: e.message }));
            }""",
            [cache_name],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_open failed: {result['error']}")
        return result is True

    async def cache_put(
        self,
        cache_name: str,
        url: str,
        body: str,
        status: int = 200,
        headers: Optional[Dict[str, str]] = None,
    ) -> bool:
        """Store a response in the given cache."""
        hdrs = headers or {"Content-Type": "text/html"}
        result = await self._page.evaluate(
            """([cacheName, url, body, status, headers]) => {
                return caches.open(cacheName)
                    .then(cache => {
                        const resp = new Response(body, { status, headers });
                        return cache.put(url, resp).then(() => true);
                    })
                    .catch(e => ({ error: e.message }));
            }""",
            [cache_name, url, body, status, hdrs],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_put failed: {result['error']}")
        return result is True

    async def cache_match(
        self, cache_name: str, url: str
    ) -> Optional[Dict[str, Any]]:
        """Retrieve a cached response for *url*, or None."""
        result = await self._page.evaluate(
            """([cacheName, url]) => {
                return caches.open(cacheName)
                    .then(cache => cache.match(url))
                    .then(resp => {
                        if (!resp) return null;
                        return resp.text().then(body => ({
                            status: resp.status,
                            headers: Object.fromEntries(resp.headers.entries()),
                            body,
                        }));
                    })
                    .catch(e => ({ error: e.message }));
            }""",
            [cache_name, url],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_match failed: {result['error']}")
        return result

    async def cache_delete(self, cache_name: str, url: str) -> bool:
        """Delete a single entry from a cache."""
        result = await self._page.evaluate(
            """([cacheName, url]) => {
                return caches.open(cacheName)
                    .then(cache => cache.delete(url))
                    .catch(e => ({ error: e.message }));
            }""",
            [cache_name, url],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_delete failed: {result['error']}")
        return result is True

    async def cache_keys(self, cache_name: Optional[str] = None) -> List[Any]:
        """List cache names (if *cache_name* is None) or request URLs in a cache."""
        if cache_name is None:
            result = await self._page.evaluate(
                "() => caches.keys().catch(e => ({ error: e.message }))"
            )
        else:
            result = await self._page.evaluate(
                """(name) => {
                    return caches.open(name)
                        .then(cache => cache.keys())
                        .then(reqs => reqs.map(r => r.url))
                        .catch(e => ({ error: e.message }));
                }""",
                [cache_name],
            )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_keys failed: {result['error']}")
        return result if isinstance(result, list) else []

    async def cache_delete_storage(self, cache_name: str) -> bool:
        """Delete an entire named cache."""
        result = await self._page.evaluate(
            """(name) => caches.delete(name).catch(e => ({ error: e.message }))""",
            [cache_name],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_delete_storage failed: {result['error']}")
        return result is True

    async def cache_add(self, cache_name: str, urls: List[str]) -> bool:
        """Fetch and cache one or more URLs."""
        result = await self._page.evaluate(
            """([cacheName, urls]) => {
                return caches.open(cacheName)
                    .then(cache => cache.addAll(urls))
                    .then(() => true)
                    .catch(e => ({ error: e.message }));
            }""",
            [cache_name, urls],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"cache_add failed: {result['error']}")
        return result is True

    async def get_cache_info(self) -> List[CacheInfo]:
        """Return summary info for every cache."""
        names = await self.cache_keys()
        infos: List[CacheInfo] = []
        for name in names:
            urls = await self.cache_keys(name)
            infos.append(CacheInfo(name=name, entry_count=len(urls), urls=urls))
        return infos

    # -- Background Sync ----------------------------------------------------

    async def register_sync(self, tag: str, payload: Optional[Dict[str, Any]] = None) -> SyncTag:
        """Register a background sync tag via the service worker registration."""
        sync_tag = SyncTag(tag=tag, payload=payload or {})
        self._sync_tags[tag] = sync_tag

        result = await self._page.evaluate(
            """(tag) => {
                return navigator.serviceWorker.ready
                    .then(reg => {
                        if (!reg.sync) return { error: 'Sync API not supported' };
                        return reg.sync.register(tag).then(() => ({ registered: true }));
                    })
                    .catch(e => ({ error: e.message }));
            }""",
            [tag],
        )
        if isinstance(result, dict) and result.get("error"):
            sync_tag.status = SyncStatus.FAILED
            sync_tag.last_error = result["error"]
            logger.warning("register_sync failed for tag '%s': %s", tag, result["error"])
        else:
            sync_tag.status = SyncStatus.PENDING
            logger.info("Registered background sync tag: %s", tag)
        return sync_tag

    async def get_sync_status(self, tag: str) -> Optional[SyncTag]:
        """Get the status of a sync tag."""
        return self._sync_tags.get(tag)

    async def list_sync_tags(self) -> List[SyncTag]:
        """List all tracked sync tags."""
        return list(self._sync_tags.values())

    async def complete_sync(self, tag: str, success: bool = True) -> None:
        """Mark a sync tag as completed (called from event handlers)."""
        st = self._sync_tags.get(tag)
        if st is None:
            return
        st.status = SyncStatus.SUCCESS if success else SyncStatus.FAILED

    async def retry_sync(self, tag: str) -> Optional[SyncTag]:
        """Re-register a failed sync tag."""
        st = self._sync_tags.get(tag)
        if st is None:
            return None
        if st.attempts >= st.max_retries:
            logger.warning("Sync tag '%s' exceeded max retries", tag)
            return st
        st.attempts += 1
        st.status = SyncStatus.RETRYING
        return await self.register_sync(tag, st.payload)

    # -- Push Notifications -------------------------------------------------

    async def request_notification_permission(self) -> NotificationPermission:
        """Request notification permission from the browser."""
        result = await self._page.evaluate(
            "() => Notification.requestPermission()"
        )
        perm = NotificationPermission(result)
        logger.info("Notification permission: %s", perm.value)
        return perm

    async def get_notification_permission(self) -> NotificationPermission:
        """Get the current notification permission state."""
        result = await self._page.evaluate("() => Notification.permission")
        return NotificationPermission(result)

    async def subscribe_push(
        self,
        vapid_public_key: str,
        application_server_key: Optional[str] = None,
        user_visible_only: bool = True,
    ) -> PushSubscription:
        """Subscribe to push notifications."""
        result = await self._page.evaluate(
            """([vapidKey, appServerKey, userVisible]) => {
                return navigator.serviceWorker.ready
                    .then(reg => {
                        const sub = reg.pushManager.subscribe({
                            userVisibleOnly: userVisible,
                            applicationServerKey: vapidKey,
                        });
                        return sub.then(s => s.toJSON());
                    })
                    .catch(e => ({ error: e.message }));
            }""",
            [vapid_public_key, application_server_key, user_visible_only],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"Push subscribe failed: {result['error']}")

        keys = result.get("keys", {})
        sub = PushSubscription(
            endpoint=result["endpoint"],
            keys_p256dh=keys.get("p256dh", ""),
            keys_auth=keys.get("auth", ""),
            expiration_time=result.get("expirationTime"),
        )
        self._push_subscriptions[sub.subscription_id] = sub
        logger.info("Subscribed to push: %s", sub.endpoint[:80])
        return sub

    async def get_push_subscription(self) -> Optional[Dict[str, Any]]:
        """Get the current push subscription from the browser."""
        result = await self._page.evaluate(
            """() => {
                return navigator.serviceWorker.ready
                    .then(reg => reg.pushManager.getSubscription())
                    .then(sub => sub ? sub.toJSON() : null)
                    .catch(e => ({ error: e.message }));
            }"""
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"get_push_subscription failed: {result['error']}")
        return result

    async def unsubscribe_push(self) -> bool:
        """Unsubscribe from push notifications."""
        result = await self._page.evaluate(
            """() => {
                return navigator.serviceWorker.ready
                    .then(reg => reg.pushManager.getSubscription())
                    .then(sub => {
                        if (!sub) return { unsubscribed: false };
                        return sub.unsubscribe().then(ok => ({ unsubscribed: ok }));
                    })
                    .catch(e => ({ error: e.message }));
            }"""
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"unsubscribe_push failed: {result['error']}")
        return result.get("unsubscribed", False)

    async def show_notification(
        self, notification: PushNotification
    ) -> bool:
        """Show a local notification via the service worker registration."""
        result = await self._page.evaluate(
            """([title, options]) => {
                return navigator.serviceWorker.ready
                    .then(reg => reg.showNotification(title, options).then(() => true))
                    .catch(e => ({ error: e.message }));
            }""",
            [notification.title, notification.to_show_options()],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"show_notification failed: {result['error']}")
        notification.sent_at = time.time()
        return result is True

    async def get_notifications(self, tag: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get currently displayed notifications."""
        result = await self._page.evaluate(
            """(tag) => {
                return navigator.serviceWorker.ready
                    .then(reg => reg.getNotifications({ tag }))
                    .then(notifs => notifs.map(n => ({
                        title: n.title,
                        body: n.body,
                        tag: n.tag,
                        icon: n.icon,
                        data: n.data ? JSON.parse(JSON.stringify(n.data)) : null,
                    })))
                    .catch(e => ({ error: e.message }));
            }""",
            [tag],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"get_notifications failed: {result['error']}")
        return result if isinstance(result, list) else []

    async def close_notification(self, tag: str) -> bool:
        """Close a displayed notification by tag."""
        result = await self._page.evaluate(
            """(tag) => {
                return navigator.serviceWorker.ready
                    .then(reg => reg.getNotifications({ tag }))
                    .then(notifs => { notifs.forEach(n => n.close()); return true; })
                    .catch(e => ({ error: e.message }));
            }""",
            [tag],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"close_notification failed: {result['error']}")
        return result is True

    # -- Debugging ----------------------------------------------------------

    def enable_debug(self) -> None:
        """Enable service worker debugging, capturing console and events."""
        self._debug_enabled = True

        async def _on_console(msg):
            entry = {
                "type": msg.type,
                "text": msg.text,
                "timestamp": time.time(),
            }
            self._console_logs.append(entry)
            if self._event_listeners.get("console"):
                for handler in self._event_listeners["console"]:
                    await handler(entry)

        self._page.on("console", _on_console)

        async def _on_sw_message(msg):
            entry = {
                "source": "service_worker",
                "data": msg if isinstance(msg, dict) else {"raw": str(msg)},
                "timestamp": time.time(),
            }
            self._intercepted_events.append(entry)
            if self._event_listeners.get("message"):
                for handler in self._event_listeners["message"]:
                    await handler(entry)

        # Listen for messages from service workers via evaluate
        self._page.on("worker", lambda w: logger.debug("Worker detected: %s", w.url))
        logger.info("Service worker debugging enabled")

    def disable_debug(self) -> None:
        """Disable debugging."""
        self._debug_enabled = False
        logger.info("Service worker debugging disabled")

    async def get_console_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Return recent console log entries captured while debugging."""
        return self._console_logs[-limit:]

    async def get_intercepted_events(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Return recent intercepted service worker events."""
        return self._intercepted_events[-limit:]

    def clear_debug_logs(self) -> None:
        """Clear captured debug data."""
        self._console_logs.clear()
        self._intercepted_events.clear()

    def on(self, event_name: str, handler: SWEventHandler) -> None:
        """Register a debug event handler."""
        self._event_listeners.setdefault(event_name, []).append(handler)

    def off(self, event_name: str, handler: SWEventHandler) -> None:
        """Remove a debug event handler."""
        handlers = self._event_listeners.get(event_name, [])
        if handler in handlers:
            handlers.remove(handler)

    async def get_worker_state(self, scope: str = "/") -> Optional[str]:
        """Get the current state of the active service worker."""
        result = await self._page.evaluate(
            """(scope) => {
                return navigator.serviceWorker.getRegistration(scope)
                    .then(reg => {
                        if (!reg) return null;
                        const w = reg.active || reg.installing || reg.waiting;
                        return w ? w.state : null;
                    });
            }""",
            [scope],
        )
        return result

    async def check_controller(self) -> bool:
        """Check whether a service worker is controlling this page."""
        result = await self._page.evaluate(
            "() => !!navigator.serviceWorker.controller"
        )
        return result is True

    async def get_controller_info(self) -> Optional[Dict[str, Any]]:
        """Get info about the controlling service worker."""
        result = await self._page.evaluate(
            """() => {
                const c = navigator.serviceWorker.controller;
                if (!c) return null;
                return { scriptURL: c.scriptURL, state: c.state };
            }"""
        )
        return result

    # -- Service Worker Injection -------------------------------------------

    async def inject_sw_code(self, sw_code: str) -> bool:
        """Create a service worker from inline JavaScript code via a Blob URL."""
        result = await self._page.evaluate(
            """(code) => {
                const blob = new Blob([code], { type: 'application/javascript' });
                const url = URL.createObjectURL(blob);
                return navigator.serviceWorker.register(url, { scope: '/' })
                    .then(() => true)
                    .catch(e => ({ error: e.message }));
            }""",
            [sw_code],
        )
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(f"inject_sw_code failed: {result['error']}")
        return result is True

    async def intercept_network(self, patterns: List[Dict[str, Any]]) -> bool:
        """Inject a service worker that intercepts fetch requests matching patterns."""
        pattern_js = json.dumps(patterns)
        sw_code = f"""
        const PATTERNS = {pattern_js};
        self.addEventListener('fetch', event => {{
            const url = event.request.url;
            for (const p of PATTERNS) {{
                if (url.includes(p.match)) {{
                    const body = p.body || '';
                    const status = p.status || 200;
                    const headers = p.headers || {{}};
                    event.respondWith(new Response(body, {{ status, headers }}));
                    return;
                }}
            }}
        }});
        self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
        """
        return await self.inject_sw_code(sw_code)

    # -- Summary ------------------------------------------------------------

    def summary(self) -> Dict[str, Any]:
        """Return a summary of the service worker manager state."""
        return {
            "registrations": len(self._registrations),
            "sync_tags": len(self._sync_tags),
            "push_subscriptions": len(self._push_subscriptions),
            "debug_enabled": self._debug_enabled,
            "console_logs": len(self._console_logs),
            "intercepted_events": len(self._intercepted_events),
            "registered_handlers": {
                k: len(v) for k, v in self._event_listeners.items()
            },
        }
