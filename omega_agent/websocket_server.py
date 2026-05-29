"""
WebSocket Server - Real-time browser control, live DOM updates, screenshot streaming,
action broadcasting, multi-client support, and authentication.
"""

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Tuple, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

ServerHandler = Callable[[Dict[str, Any]], Coroutine[Any, Any, None]]


class ChannelType(Enum):
    """Broadcast channel types."""
    DOM = "dom"
    SCREENSHOT = "screenshot"
    ACTION = "action"
    STATE = "state"
    PERFORMANCE = "performance"
    ERROR = "error"
    CONSOLE = "console"
    NETWORK = "network"
    CUSTOM = "custom"


@dataclass
class ClientInfo:
    """Metadata for a connected client."""
    client_id: str
    ws: Any
    remote_addr: str = ""
    connected_at: float = field(default_factory=time.time)
    authenticated: bool = False
    auth_token: Optional[str] = None
    subscriptions: Set[str] = field(default_factory=set)
    tags: Set[str] = field(default_factory=set)
    messages_sent: int = 0
    messages_received: int = 0
    last_active: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "client_id": self.client_id,
            "remote_addr": self.remote_addr,
            "connected_at": self.connected_at,
            "authenticated": self.authenticated,
            "subscriptions": sorted(self.subscriptions),
            "tags": sorted(self.tags),
            "messages_sent": self.messages_sent,
            "messages_received": self.messages_received,
            "uptime_s": round(time.time() - self.connected_at, 2),
        }


@dataclass
class ServerConfig:
    """WebSocket server configuration."""
    host: str = "0.0.0.0"
    port: int = 8765
    max_clients: int = 100
    auth_required: bool = False
    auth_tokens: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # token -> metadata
    api_keys: List[str] = field(default_factory=list)
    max_message_size: int = 16 * 1024 * 1024
    ping_interval: float = 20.0
    ping_timeout: float = 10.0
    cors_origins: List[str] = field(default_factory=lambda: ["*"])
    rate_limit_per_second: int = 100
    screenshot_interval: float = 0.5
    dom_update_interval: float = 0.2


@dataclass
class ChannelMessage:
    """Message broadcast on a channel."""
    channel: str
    data: Any
    sender_id: Optional[str] = None
    timestamp: float = field(default_factory=time.time)
    message_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

class Authenticator:
    """Handles client authentication via tokens or API keys."""

    def __init__(self, config: ServerConfig):
        self.config = config
        self._token_store: Dict[str, Dict[str, Any]] = dict(config.auth_tokens)
        self._api_keys: Set[str] = set(config.api_keys)
        self._nonce_store: Dict[str, float] = {}  # challenge nonces with expiry

    def generate_challenge(self, client_id: str) -> str:
        """Generate a nonce-based challenge for the client."""
        nonce = secrets.token_hex(16)
        self._nonce_store[nonce] = time.time() + 60  # 60s expiry
        return nonce

    def validate_token(self, token: str) -> Tuple[bool, Dict[str, Any]]:
        """Validate a bearer token. Returns (valid, metadata)."""
        if token in self._token_store:
            return True, self._token_store[token]
        return False, {}

    def validate_api_key(self, api_key: str) -> bool:
        """Validate an API key."""
        return api_key in self._api_keys

    def add_token(self, token: str, metadata: Dict[str, Any]) -> None:
        self._token_store[token] = metadata

    def revoke_token(self, token: str) -> bool:
        return self._token_store.pop(token, None) is not None

    def add_api_key(self, key: str) -> None:
        self._api_keys.add(key)

    def authenticate(self, message: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Authenticate from a client auth message."""
        token = message.get("token") or message.get("auth_token")
        api_key = message.get("api_key")

        if token:
            valid, meta = self.validate_token(token)
            if valid:
                return True, meta

        if api_key:
            if self.validate_api_key(api_key):
                return True, {"method": "api_key"}

        return False, {}


# ---------------------------------------------------------------------------
# Channel Manager
# ---------------------------------------------------------------------------

class ChannelManager:
    """Manages broadcast channels and subscriptions."""

    def __init__(self, history_size: int = 1000):
        self._channels: Dict[str, Set[str]] = defaultdict(set)  # channel -> client_ids
        self._history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=history_size))
        self._lock = asyncio.Lock()

    async def subscribe(self, client_id: str, channel: str) -> None:
        async with self._lock:
            self._channels[channel].add(client_id)
            logger.debug("Client %s subscribed to '%s'", client_id, channel)

    async def unsubscribe(self, client_id: str, channel: str) -> None:
        async with self._lock:
            self._channels[channel].discard(client_id)
            if not self._channels[channel]:
                del self._channels[channel]

    async def unsubscribe_all(self, client_id: str) -> List[str]:
        """Remove client from all channels. Returns list of channels affected."""
        async with self._lock:
            affected = []
            for channel, subscribers in list(self._channels.items()):
                if client_id in subscribers:
                    subscribers.discard(client_id)
                    affected.append(channel)
                    if not subscribers:
                        del self._channels[channel]
            return affected

    def get_subscribers(self, channel: str) -> Set[str]:
        return self._channels.get(channel, set()).copy()

    def get_subscriptions(self, client_id: str) -> List[str]:
        return [ch for ch, subs in self._channels.items() if client_id in subs]

    def record_message(self, channel: str, message: ChannelMessage) -> None:
        self._history[channel].append(message)

    def get_history(self, channel: str, limit: int = 50) -> List[Dict[str, Any]]:
        msgs = list(self._history.get(channel, []))[-limit:]
        return [{"id": m.message_id, "data": m.data, "timestamp": m.timestamp, "sender_id": m.sender_id} for m in msgs]

    def get_channels(self) -> Dict[str, int]:
        return {ch: len(subs) for ch, subs in self._channels.items()}


# ---------------------------------------------------------------------------
# Rate Limiter
# ---------------------------------------------------------------------------

class RateLimiter:
    """Per-client token-bucket rate limiter."""

    def __init__(self, rate_per_second: int = 100):
        self._rate = rate_per_second
        self._buckets: Dict[str, Tuple[float, float]] = {}  # client_id -> (tokens, last_refill)

    def allow(self, client_id: str) -> bool:
        now = time.time()
        tokens, last = self._buckets.get(client_id, (float(self._rate), now))
        elapsed = now - last
        tokens = min(float(self._rate), tokens + elapsed * self._rate)
        if tokens >= 1.0:
            self._buckets[client_id] = (tokens - 1.0, now)
            return True
        self._buckets[client_id] = (tokens, now)
        return False

    def reset(self, client_id: str) -> None:
        self._buckets.pop(client_id, None)


# ---------------------------------------------------------------------------
# WebSocket Server
# ---------------------------------------------------------------------------

class WebSocketServer:
    """
    WebSocket server for real-time browser control with multi-client support,
    channel-based broadcasting, authentication, and streaming capabilities.
    """

    def __init__(self, config: Optional[ServerConfig] = None):
        self.config = config or ServerConfig()
        self._auth = Authenticator(self.config)
        self._channels = ChannelManager()
        self._rate_limiter = RateLimiter(self.config.rate_limit_per_second)

        # Connected clients
        self._clients: Dict[str, ClientInfo] = {}
        self._lock = asyncio.Lock()

        # Custom message handlers by command name
        self._command_handlers: Dict[str, ServerHandler] = {}

        # Streaming tasks per client
        self._stream_tasks: Dict[str, Dict[str, asyncio.Task]] = defaultdict(dict)

        # Server instance
        self._server: Any = None
        self._running = False

    # ------------------------------------------------------------------
    # Command handler registration
    # ------------------------------------------------------------------

    def on_command(self, command: str, handler: ServerHandler) -> None:
        """Register a handler for a named command."""
        self._command_handlers[command] = handler
        logger.debug("Registered command handler for '%s'", command)

    def off_command(self, command: str) -> None:
        self._command_handlers.pop(command, None)

    # ------------------------------------------------------------------
    # Server lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the WebSocket server."""
        try:
            import websockets
        except ImportError:
            raise ImportError("Install 'websockets' package: pip install websockets")

        self._running = True
        self._server = await websockets.serve(
            self._handle_client,
            self.config.host,
            self.config.port,
            max_size=self.config.max_message_size,
            ping_interval=self.config.ping_interval,
            ping_timeout=self.config.ping_timeout,
        )
        logger.info("WebSocket server started on ws://%s:%d", self.config.host, self.config.port)

    async def stop(self) -> None:
        """Stop the server and disconnect all clients."""
        self._running = False
        # Cancel all streaming tasks
        for client_tasks in self._stream_tasks.values():
            for task in client_tasks.values():
                task.cancel()
        self._stream_tasks.clear()

        # Disconnect all clients
        async with self._lock:
            for client in list(self._clients.values()):
                try:
                    await client.ws.close()
                except Exception:
                    pass
            self._clients.clear()

        if self._server:
            self._server.close()
            await self._server.wait_closed()
        logger.info("WebSocket server stopped")

    # ------------------------------------------------------------------
    # Client handling
    # ------------------------------------------------------------------

    async def _handle_client(self, ws: Any, path: str = "/") -> None:
        """Handle a new client connection."""
        client_id = uuid.uuid4().hex[:10]
        remote = str(getattr(ws, "remote_address", "unknown"))

        if len(self._clients) >= self.config.max_clients:
            logger.warning("Max clients reached, rejecting %s", remote)
            await ws.close(code=1013, reason="max clients reached")
            return

        client = ClientInfo(client_id=client_id, ws=ws, remote_addr=remote)
        async with self._lock:
            self._clients[client_id] = client

        logger.info("Client %s connected from %s", client_id, remote)

        try:
            # If auth is required, wait for auth message first
            if self.config.auth_required:
                authed = await self._wait_for_auth(client)
                if not authed:
                    return

            # Send welcome
            await self._send_to(client, {
                "type": "welcome",
                "client_id": client_id,
                "authenticated": client.authenticated,
                "channels": self._channels.get_channels(),
                "timestamp": time.time(),
            })

            # Message loop
            async for raw in ws:
                if not self._running:
                    break
                if not self._rate_limiter.allow(client_id):
                    await self._send_to(client, {"type": "error", "error": "rate_limit_exceeded"})
                    continue

                client.messages_received += 1
                client.last_active = time.time()

                try:
                    message = json.loads(raw) if isinstance(raw, str) else json.loads(raw.decode())
                except (json.JSONDecodeError, UnicodeDecodeError):
                    await self._send_to(client, {"type": "error", "error": "invalid_json"})
                    continue

                await self._dispatch_message(client, message)

        except Exception as exc:
            logger.error("Client %s error: %s", client_id, exc)
        finally:
            await self._disconnect_client(client_id)

    async def _wait_for_auth(self, client: ClientInfo) -> bool:
        """Wait for the client to send an auth message within a timeout."""
        try:
            raw = await asyncio.wait_for(client.ws.recv(), timeout=30.0)
            message = json.loads(raw) if isinstance(raw, str) else json.loads(raw.decode())
            if message.get("type") != "auth":
                await self._send_to(client, {"type": "error", "error": "auth_required"})
                await client.ws.close(code=4001, reason="auth_required")
                return False

            valid, meta = self._auth.authenticate(message)
            if valid:
                client.authenticated = True
                client.auth_token = message.get("token") or message.get("auth_token")
                return True

            await self._send_to(client, {"type": "error", "error": "auth_failed"})
            await client.ws.close(code=4003, reason="auth_failed")
            return False

        except asyncio.TimeoutError:
            await self._send_to(client, {"type": "error", "error": "auth_timeout"})
            await client.ws.close(code=4002, reason="auth_timeout")
            return False

    async def _disconnect_client(self, client_id: str) -> None:
        """Clean up after a client disconnects."""
        async with self._lock:
            self._clients.pop(client_id, None)

        # Cancel streaming tasks
        for task in self._stream_tasks.pop(client_id, {}).values():
            task.cancel()

        await self._channels.unsubscribe_all(client_id)
        self._rate_limiter.reset(client_id)
        logger.info("Client %s disconnected", client_id)

    # ------------------------------------------------------------------
    # Message dispatch
    # ------------------------------------------------------------------

    async def _dispatch_message(self, client: ClientInfo, message: Dict[str, Any]) -> None:
        """Route an incoming client message."""
        msg_type = message.get("type", "")

        if msg_type == "subscribe":
            channels = message.get("channels", [])
            if isinstance(channels, str):
                channels = [channels]
            for ch in channels:
                await self._channels.subscribe(client.client_id, ch)
                client.subscriptions.add(ch)
            await self._send_to(client, {"type": "subscribed", "channels": channels})

        elif msg_type == "unsubscribe":
            channels = message.get("channels", [])
            if isinstance(channels, str):
                channels = [channels]
            for ch in channels:
                await self._channels.unsubscribe(client.client_id, ch)
                client.subscriptions.discard(ch)
            await self._send_to(client, {"type": "unsubscribed", "channels": channels})

        elif msg_type == "history":
            channel = message.get("channel", "")
            limit = message.get("limit", 50)
            history = self._channels.get_history(channel, limit=limit)
            await self._send_to(client, {"type": "history", "channel": channel, "messages": history})

        elif msg_type == "ping":
            await self._send_to(client, {"type": "pong", "timestamp": time.time()})

        elif msg_type == "command":
            cmd = message.get("command", "")
            handler = self._command_handlers.get(cmd)
            if handler:
                try:
                    result = await handler({"client": client.to_dict(), **message.get("params", {})})
                    await self._send_to(client, {"type": "command_result", "command": cmd, "result": result})
                except Exception as exc:
                    await self._send_to(client, {"type": "command_error", "command": cmd, "error": str(exc)})
            else:
                await self._send_to(client, {"type": "error", "error": f"unknown_command: {cmd}"})

        elif msg_type == "list_clients":
            await self._send_to(client, {
                "type": "client_list",
                "clients": [c.to_dict() for c in self._clients.values() if c.authenticated or not self.config.auth_required],
            })

        else:
            # Forward unknown types to custom handlers
            handler = self._command_handlers.get(msg_type)
            if handler:
                result = await handler({"client": client.to_dict(), **message})
                await self._send_to(client, {"type": "response", "request_type": msg_type, "result": result})
            else:
                await self._send_to(client, {"type": "error", "error": f"unknown_message_type: {msg_type}"})

    # ------------------------------------------------------------------
    # Broadcasting
    # ------------------------------------------------------------------

    async def broadcast(self, channel: str, data: Any, sender_id: Optional[str] = None) -> int:
        """Broadcast a message to all subscribers of a channel."""
        msg = ChannelMessage(channel=channel, data=data, sender_id=sender_id)
        self._channels.record_message(channel, msg)

        subscribers = self._channels.get_subscribers(channel)
        if not subscribers:
            return 0

        payload = json.dumps({
            "type": "channel_message",
            "channel": channel,
            "data": data,
            "sender_id": sender_id,
            "timestamp": msg.timestamp,
            "message_id": msg.message_id,
        })

        sent = 0
        for cid in subscribers:
            client = self._clients.get(cid)
            if client:
                try:
                    await client.ws.send(payload)
                    client.messages_sent += 1
                    sent += 1
                except Exception:
                    await self._disconnect_client(cid)
        return sent

    async def broadcast_all(self, data: Any) -> int:
        """Send a message to every connected client."""
        payload = json.dumps(data)
        sent = 0
        for client in list(self._clients.values()):
            try:
                await client.ws.send(payload)
                client.messages_sent += 1
                sent += 1
            except Exception:
                pass
        return sent

    # ------------------------------------------------------------------
    # Streaming helpers
    # ------------------------------------------------------------------

    async def start_dom_stream(self, client_id: str, dom_provider: Callable[[], Coroutine[Any, Any, Dict[str, Any]]]) -> None:
        """Stream live DOM updates to a subscribed client."""
        async def _stream():
            client = self._clients.get(client_id)
            if not client:
                return
            try:
                while client_id in self._clients:
                    dom_data = await dom_provider()
                    await self._send_to(client, {
                        "type": "dom_update",
                        "data": dom_data,
                        "timestamp": time.time(),
                    })
                    await asyncio.sleep(self.config.dom_update_interval)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.error("DOM stream error for %s: %s", client_id, exc)

        self._stream_tasks[client_id]["dom"] = asyncio.create_task(_stream())

    async def start_screenshot_stream(self, client_id: str, screenshot_provider: Callable[[], Coroutine[Any, Any, bytes]], interval: Optional[float] = None) -> None:
        """Stream base64-encoded screenshots to a client."""
        interval = interval or self.config.screenshot_interval

        async def _stream():
            client = self._clients.get(client_id)
            if not client:
                return
            try:
                while client_id in self._clients:
                    img_bytes = await screenshot_provider()
                    b64 = base64.b64encode(img_bytes).decode("ascii")
                    await self._send_to(client, {
                        "type": "screenshot",
                        "data": b64,
                        "format": "png",
                        "timestamp": time.time(),
                    })
                    await asyncio.sleep(interval)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.error("Screenshot stream error for %s: %s", client_id, exc)

        self._stream_tasks[client_id]["screenshot"] = asyncio.create_task(_stream())

    def stop_stream(self, client_id: str, stream_type: str) -> None:
        """Stop a specific stream for a client."""
        tasks = self._stream_tasks.get(client_id, {})
        task = tasks.pop(stream_type, None)
        if task:
            task.cancel()

    # ------------------------------------------------------------------
    # Action broadcasting
    # ------------------------------------------------------------------

    async def broadcast_action(self, action_type: str, action_data: Dict[str, Any], source_client: Optional[str] = None) -> int:
        """Broadcast a browser action to all subscribers of the action channel."""
        return await self.broadcast(ChannelType.ACTION.value, {
            "action_type": action_type,
            "action_data": action_data,
            "source_client": source_client,
        }, sender_id=source_client)

    async def broadcast_state(self, state: Dict[str, Any]) -> int:
        """Broadcast browser state update."""
        return await self.broadcast(ChannelType.STATE.value, state)

    async def broadcast_error(self, error: Dict[str, Any]) -> int:
        """Broadcast an error event."""
        return await self.broadcast(ChannelType.ERROR.value, error)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _send_to(self, client: ClientInfo, data: Dict[str, Any]) -> None:
        try:
            await client.ws.send(json.dumps(data))
            client.messages_sent += 1
        except Exception as exc:
            logger.error("Send to %s failed: %s", client.client_id, exc)

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def get_clients(self) -> List[Dict[str, Any]]:
        return [c.to_dict() for c in self._clients.values()]

    def get_client_count(self) -> int:
        return len(self._clients)

    def get_channels(self) -> Dict[str, int]:
        return self._channels.get_channels()

    def get_authenticator(self) -> Authenticator:
        return self._auth

    def get_channel_manager(self) -> ChannelManager:
        return self._channels
