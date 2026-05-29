"""
Enhanced Slack Integration

Provides rich messaging, Block Kit support, file uploads, channel management,
user management, interactive messages, and slash command handling.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

import aiohttp

logger = logging.getLogger(__name__)


class MessageType(Enum):
    """Slack message types."""
    TEXT = "text"
    ATTACHMENT = "attachment"
    BLOCKS = "blocks"
    INTERACTIVE = "interactive"


@dataclass
class SlackConfig:
    """Configuration for Slack integration."""
    bot_token: str
    signing_secret: str = ""
    app_token: str = ""  # For Socket Mode
    default_channel: str = "#general"
    username: str = "Omega Bot"
    icon_emoji: str = ":robot_face:"
    rate_limit_per_second: float = 1.0
    max_retries: int = 3
    retry_delay: float = 1.0


@dataclass
class SlackMessage:
    """Represents a Slack message."""
    channel: str
    text: str = ""
    blocks: Optional[List[Dict[str, Any]]] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    thread_ts: Optional[str] = None
    reply_broadcast: bool = False
    unfurl_links: bool = True
    unfurl_media: bool = True
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class SlackUser:
    """Represents a Slack user."""
    id: str
    name: str
    real_name: str = ""
    email: str = ""
    is_bot: bool = False
    is_admin: bool = False
    team_id: str = ""
    profile: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SlackChannel:
    """Represents a Slack channel."""
    id: str
    name: str
    is_private: bool = False
    is_archived: bool = False
    member_count: int = 0
    topic: str = ""
    purpose: str = ""
    created: float = 0.0


class BlockKit:
    """Builder for Slack Block Kit messages."""

    @staticmethod
    def section(text: str, accessory: Optional[Dict] = None) -> Dict[str, Any]:
        """Create a section block."""
        block: Dict[str, Any] = {
            "type": "section",
            "text": {"type": "mrkdwn", "text": text}
        }
        if accessory:
            block["accessory"] = accessory
        return block

    @staticmethod
    def header(text: str) -> Dict[str, Any]:
        """Create a header block."""
        return {
            "type": "header",
            "text": {"type": "plain_text", "text": text, "emoji": True}
        }

    @staticmethod
    def divider() -> Dict[str, Any]:
        """Create a divider block."""
        return {"type": "divider"}

    @staticmethod
    def context(elements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Create a context block."""
        return {"type": "context", "elements": elements}

    @staticmethod
    def image(image_url: str, alt_text: str, title: Optional[str] = None) -> Dict[str, Any]:
        """Create an image block."""
        block: Dict[str, Any] = {
            "type": "image",
            "image_url": image_url,
            "alt_text": alt_text
        }
        if title:
            block["title"] = {"type": "plain_text", "text": title}
        return block

    @staticmethod
    def actions(elements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Create an actions block."""
        return {"type": "actions", "elements": elements}

    @staticmethod
    def button(text: str, action_id: str, value: str = "",
               style: Optional[str] = None, url: Optional[str] = None) -> Dict[str, Any]:
        """Create a button element."""
        btn: Dict[str, Any] = {
            "type": "button",
            "text": {"type": "plain_text", "text": text, "emoji": True},
            "action_id": action_id,
            "value": value
        }
        if style in ("primary", "danger"):
            btn["style"] = style
        if url:
            btn["url"] = url
        return btn

    @staticmethod
    def static_select(placeholder: str, options: List[Dict[str, str]],
                      action_id: str) -> Dict[str, Any]:
        """Create a static select menu."""
        return {
            "type": "static_select",
            "placeholder": {"type": "plain_text", "text": placeholder, "emoji": True},
            "options": [
                {"text": {"type": "plain_text", "text": opt["text"], "emoji": True},
                 "value": opt["value"]}
                for opt in options
            ],
            "action_id": action_id
        }

    @staticmethod
    def overflow_menu(options: List[Dict[str, str]], action_id: str) -> Dict[str, Any]:
        """Create an overflow menu."""
        return {
            "type": "overflow",
            "options": [
                {"text": {"type": "plain_text", "text": opt["text"], "emoji": True},
                 "value": opt["value"]}
                for opt in options
            ],
            "action_id": action_id
        }

    @staticmethod
    def input(label: str, action_id: str, element: Dict[str, Any],
              hint: Optional[str] = None, optional: bool = False) -> Dict[str, Any]:
        """Create an input block for modals."""
        block: Dict[str, Any] = {
            "type": "input",
            "label": {"type": "plain_text", "text": label, "emoji": True},
            "element": element,
            "optional": optional
        }
        if hint:
            block["hint"] = {"type": "plain_text", "text": hint}
        return block

    @staticmethod
    def plain_text_input(action_id: str, placeholder: str = "",
                         multiline: bool = False, max_length: Optional[int] = None) -> Dict[str, Any]:
        """Create a plain text input element."""
        element: Dict[str, Any] = {
            "type": "plain_text_input",
            "action_id": action_id,
            "multiline": multiline
        }
        if placeholder:
            element["placeholder"] = {"type": "plain_text", "text": placeholder}
        if max_length:
            element["max_length"] = max_length
        return element


class SlackIntegration:
    """
    Enhanced Slack integration with full API support.

    Features:
    - Rich message formatting with Block Kit
    - File uploads (local and URL)
    - Channel management (create, archive, list, info)
    - User management (list, info, lookupByEmail)
    - Interactive messages (buttons, menus, modals)
    - Slash command registration and handling
    - Rate limiting and retry logic
    """

    API_BASE = "https://slack.com/api"

    def __init__(self, config: SlackConfig):
        self.config = config
        self._session: Optional[aiohttp.ClientSession] = None
        self._rate_limiter = _RateLimiter(config.rate_limit_per_second)
        self._slash_command_handlers: Dict[str, Callable] = {}
        self._action_handlers: Dict[str, Callable] = {}
        self._view_submission_handlers: Dict[str, Callable] = {}
        self._blocks = BlockKit()

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create the HTTP session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "Authorization": f"Bearer {self.config.bot_token}",
                    "Content-Type": "application/json; charset=utf-8"
                }
            )
        return self._session

    async def close(self):
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def _api_call(self, method: str, endpoint: str,
                        data: Optional[Dict] = None,
                        form_data: Optional[aiohttp.FormData] = None) -> Dict[str, Any]:
        """Make a rate-limited, retried API call to Slack."""
        await self._rate_limiter.acquire()
        session = await self._get_session()
        url = f"{self.API_BASE}/{endpoint}"

        for attempt in range(self.config.max_retries):
            try:
                if method == "GET":
                    async with session.get(url, params=data) as resp:
                        result = await resp.json()
                elif form_data:
                    headers = {"Authorization": f"Bearer {self.config.bot_token}"}
                    async with session.post(url, data=form_data, headers=headers) as resp:
                        result = await resp.json()
                else:
                    async with session.post(url, json=data) as resp:
                        result = await resp.json()

                if not result.get("ok"):
                    error = result.get("error", "unknown")
                    if error == "ratelimited":
                        retry_after = float(result.get("retry_after", self.config.retry_delay))
                        await asyncio.sleep(retry_after)
                        continue
                    logger.error("Slack API error: %s", error)
                    return result

                return result

            except aiohttp.ClientError as exc:
                logger.warning("Slack API request failed (attempt %d/%d): %s",
                               attempt + 1, self.config.max_retries, exc)
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_delay * (2 ** attempt))

        return {"ok": False, "error": "max_retries_exceeded"}

    # ------------------------------------------------------------------
    # Messaging
    # ------------------------------------------------------------------

    async def send_message(self, message: SlackMessage) -> Dict[str, Any]:
        """Send a message using the chat.postMessage API."""
        payload: Dict[str, Any] = {
            "channel": message.channel,
            "text": message.text,
            "username": self.config.username,
            "icon_emoji": self.config.icon_emoji,
            "unfurl_links": message.unfurl_links,
            "unfurl_media": message.unfurl_media,
        }
        if message.blocks:
            payload["blocks"] = message.blocks
        if message.attachments:
            payload["attachments"] = message.attachments
        if message.thread_ts:
            payload["thread_ts"] = message.thread_ts
            payload["reply_broadcast"] = message.reply_broadcast
        if message.metadata:
            payload["metadata"] = message.metadata

        return await self._api_call("POST", "chat.postMessage", data=payload)

    async def send_blocks(self, channel: str, blocks: List[Dict[str, Any]],
                          text: str = "", thread_ts: Optional[str] = None) -> Dict[str, Any]:
        """Send a Block Kit message."""
        msg = SlackMessage(
            channel=channel, text=text or " ", blocks=blocks, thread_ts=thread_ts
        )
        return await self.send_message(msg)

    async def send_rich_notification(self, channel: str, title: str, body: str,
                                     color: str = "#36a64f",
                                     fields: Optional[List[Dict[str, str]]] = None,
                                     footer: Optional[str] = None,
                                     footer_icon: Optional[str] = None) -> Dict[str, Any]:
        """Send a rich notification with attachments."""
        attachment: Dict[str, Any] = {
            "color": color,
            "title": title,
            "text": body,
            "mrkdwn_in": ["text", "fields"],
            "ts": int(time.time())
        }
        if fields:
            attachment["fields"] = [{"title": f["title"], "value": f["value"],
                                     "short": f.get("short", False)} for f in fields]
        if footer:
            attachment["footer"] = footer
        if footer_icon:
            attachment["footer_icon"] = footer_icon

        msg = SlackMessage(channel=channel, attachments=[attachment])
        return await self.send_message(msg)

    async def update_message(self, channel: str, ts: str, text: str = "",
                             blocks: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Update an existing message."""
        payload: Dict[str, Any] = {"channel": channel, "ts": ts, "text": text}
        if blocks:
            payload["blocks"] = blocks
        return await self._api_call("POST", "chat.update", data=payload)

    async def delete_message(self, channel: str, ts: str) -> Dict[str, Any]:
        """Delete a message."""
        return await self._api_call("POST", "chat.delete", data={"channel": channel, "ts": ts})

    async def schedule_message(self, channel: str, text: str, post_at: int,
                               blocks: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Schedule a message for future delivery."""
        payload: Dict[str, Any] = {
            "channel": channel,
            "text": text,
            "post_at": post_at
        }
        if blocks:
            payload["blocks"] = blocks
        return await self._api_call("POST", "chat.scheduleMessage", data=payload)

    async def add_reaction(self, channel: str, ts: str, emoji: str) -> Dict[str, Any]:
        """Add an emoji reaction to a message."""
        return await self._api_call("POST", "reactions.add", data={
            "channel": channel, "timestamp": ts, "name": emoji
        })

    async def get_permalink(self, channel: str, ts: str) -> Optional[str]:
        """Get a permalink for a message."""
        result = await self._api_call("GET", "chat.getPermalink",
                                      data={"channel": channel, "message_ts": ts})
        return result.get("permalink") if result.get("ok") else None

    # ------------------------------------------------------------------
    # File uploads
    # ------------------------------------------------------------------

    async def upload_file(self, channel: str, file_path: str,
                          title: Optional[str] = None,
                          initial_comment: Optional[str] = None,
                          thread_ts: Optional[str] = None) -> Dict[str, Any]:
        """Upload a file from disk."""
        form = aiohttp.FormData()
        form.add_field("channels", channel)
        if title:
            form.add_field("title", title)
        if initial_comment:
            form.add_field("initial_comment", initial_comment)
        if thread_ts:
            form.add_field("thread_ts", thread_ts)

        form.add_field(
            "file",
            open(file_path, "rb"),
            filename=file_path.rsplit("/", 1)[-1]
        )
        return await self._api_call("POST", "files.upload", form_data=form)

    async def upload_content(self, channel: str, content: str, filename: str,
                             title: Optional[str] = None,
                             filetype: str = "text",
                             initial_comment: Optional[str] = None) -> Dict[str, Any]:
        """Upload content as a file."""
        payload: Dict[str, Any] = {
            "channels": channel,
            "content": content,
            "filename": filename,
            "filetype": filetype,
            "title": title or filename,
        }
        if initial_comment:
            payload["initial_comment"] = initial_comment
        return await self._api_call("POST", "files.upload", data=payload)

    async def upload_from_url(self, channel: str, url: str, filename: str,
                              title: Optional[str] = None) -> Dict[str, Any]:
        """Upload a file from a URL."""
        payload: Dict[str, Any] = {
            "channels": channel,
            "external_url": url,
            "filename": filename,
            "title": title or filename,
        }
        return await self._api_call("POST", "files.remote.add", data=payload)

    # ------------------------------------------------------------------
    # Channel management
    # ------------------------------------------------------------------

    async def list_channels(self, types: str = "public_channel,private_channel",
                            limit: int = 100, cursor: Optional[str] = None) -> List[SlackChannel]:
        """List channels with pagination."""
        params: Dict[str, Any] = {"types": types, "limit": limit, "exclude_archived": True}
        if cursor:
            params["cursor"] = cursor

        result = await self._api_call("GET", "conversations.list", data=params)
        if not result.get("ok"):
            return []

        channels = []
        for ch in result.get("channels", []):
            channels.append(SlackChannel(
                id=ch["id"],
                name=ch.get("name", ""),
                is_private=ch.get("is_private", False),
                is_archived=ch.get("is_archived", False),
                member_count=ch.get("num_members", 0),
                topic=ch.get("topic", {}).get("value", ""),
                purpose=ch.get("purpose", {}).get("value", ""),
                created=ch.get("created", 0),
            ))
        return channels

    async def create_channel(self, name: str, is_private: bool = False) -> Optional[SlackChannel]:
        """Create a new channel."""
        payload: Dict[str, Any] = {"name": name, "is_private": is_private}
        result = await self._api_call("POST", "conversations.create", data=payload)
        if not result.get("ok"):
            return None
        ch = result["channel"]
        return SlackChannel(
            id=ch["id"], name=ch["name"],
            is_private=ch.get("is_private", False), created=ch.get("created", 0)
        )

    async def archive_channel(self, channel_id: str) -> bool:
        """Archive a channel."""
        result = await self._api_call("POST", "conversations.archive",
                                      data={"channel": channel_id})
        return result.get("ok", False)

    async def get_channel_info(self, channel_id: str) -> Optional[SlackChannel]:
        """Get channel information."""
        result = await self._api_call("GET", "conversations.info",
                                      data={"channel": channel_id})
        if not result.get("ok"):
            return None
        ch = result["channel"]
        return SlackChannel(
            id=ch["id"],
            name=ch.get("name", ""),
            is_private=ch.get("is_private", False),
            is_archived=ch.get("is_archived", False),
            member_count=ch.get("num_members", 0),
            topic=ch.get("topic", {}).get("value", ""),
            purpose=ch.get("purpose", {}).get("value", ""),
            created=ch.get("created", 0),
        )

    async def join_channel(self, channel_id: str) -> bool:
        """Join a channel."""
        result = await self._api_call("POST", "conversations.join",
                                      data={"channel": channel_id})
        return result.get("ok", False)

    async def leave_channel(self, channel_id: str) -> bool:
        """Leave a channel."""
        result = await self._api_call("POST", "conversations.leave",
                                      data={"channel": channel_id})
        return result.get("ok", False)

    async def invite_to_channel(self, channel_id: str, user_ids: List[str]) -> bool:
        """Invite users to a channel."""
        result = await self._api_call("POST", "conversations.invite", data={
            "channel": channel_id, "users": ",".join(user_ids)
        })
        return result.get("ok", False)

    async def set_channel_topic(self, channel_id: str, topic: str) -> bool:
        """Set the channel topic."""
        result = await self._api_call("POST", "conversations.setTopic", data={
            "channel": channel_id, "topic": topic
        })
        return result.get("ok", False)

    async def set_channel_purpose(self, channel_id: str, purpose: str) -> bool:
        """Set the channel purpose."""
        result = await self._api_call("POST", "conversations.setPurpose", data={
            "channel": channel_id, "purpose": purpose
        })
        return result.get("ok", False)

    async def get_channel_history(self, channel_id: str, limit: int = 100,
                                  oldest: Optional[str] = None,
                                  latest: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get channel message history."""
        params: Dict[str, Any] = {"channel": channel_id, "limit": limit}
        if oldest:
            params["oldest"] = oldest
        if latest:
            params["latest"] = latest
        result = await self._api_call("GET", "conversations.history", data=params)
        return result.get("messages", []) if result.get("ok") else []

    # ------------------------------------------------------------------
    # User management
    # ------------------------------------------------------------------

    async def list_users(self, limit: int = 100,
                         cursor: Optional[str] = None) -> List[SlackUser]:
        """List workspace users with pagination."""
        params: Dict[str, Any] = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        result = await self._api_call("GET", "users.list", data=params)
        if not result.get("ok"):
            return []

        users = []
        for u in result.get("members", []):
            profile = u.get("profile", {})
            users.append(SlackUser(
                id=u["id"],
                name=u.get("name", ""),
                real_name=u.get("real_name", ""),
                email=profile.get("email", ""),
                is_bot=u.get("is_bot", False),
                is_admin=u.get("is_admin", False),
                team_id=u.get("team_id", ""),
                profile=profile,
            ))
        return users

    async def get_user_info(self, user_id: str) -> Optional[SlackUser]:
        """Get detailed user information."""
        result = await self._api_call("GET", "users.info", data={"user": user_id})
        if not result.get("ok"):
            return None
        u = result["user"]
        profile = u.get("profile", {})
        return SlackUser(
            id=u["id"],
            name=u.get("name", ""),
            real_name=u.get("real_name", ""),
            email=profile.get("email", ""),
            is_bot=u.get("is_bot", False),
            is_admin=u.get("is_admin", False),
            team_id=u.get("team_id", ""),
            profile=profile,
        )

    async def lookup_user_by_email(self, email: str) -> Optional[SlackUser]:
        """Look up a user by email address."""
        result = await self._api_call("GET", "users.lookupByEmail",
                                      data={"email": email})
        if not result.get("ok"):
            return None
        u = result["user"]
        profile = u.get("profile", {})
        return SlackUser(
            id=u["id"],
            name=u.get("name", ""),
            real_name=u.get("real_name", ""),
            email=profile.get("email", ""),
            is_bot=u.get("is_bot", False),
            is_admin=u.get("is_admin", False),
            team_id=u.get("team_id", ""),
            profile=profile,
        )

    async def get_user_presence(self, user_id: str) -> Optional[str]:
        """Get a user's presence status."""
        result = await self._api_call("GET", "users.getPresence",
                                      data={"user": user_id})
        return result.get("presence") if result.get("ok") else None

    async def set_user_status(self, status_text: str, status_emoji: str = "",
                              status_expiration: int = 0) -> bool:
        """Set the bot user's status."""
        profile: Dict[str, Any] = {"status_text": status_text}
        if status_emoji:
            profile["status_emoji"] = status_emoji
        if status_expiration:
            profile["status_expiration"] = status_expiration

        result = await self._api_call("POST", "users.profile.set",
                                      data={"profile": json.dumps(profile)})
        return result.get("ok", False)

    # ------------------------------------------------------------------
    # Interactive messages
    # ------------------------------------------------------------------

    async def open_modal(self, trigger_id: str, title: str, blocks: List[Dict[str, Any]],
                         callback_id: str = "", submit_text: str = "Submit",
                         close_text: str = "Cancel",
                         private_metadata: str = "") -> Dict[str, Any]:
        """Open a modal dialog."""
        view: Dict[str, Any] = {
            "type": "modal",
            "callback_id": callback_id,
            "title": {"type": "plain_text", "text": title},
            "close": {"type": "plain_text", "text": close_text},
            "blocks": blocks,
        }
        if submit_text:
            view["submit"] = {"type": "plain_text", "text": submit_text}
        if private_metadata:
            view["private_metadata"] = private_metadata

        return await self._api_call("POST", "views.open",
                                    data={"trigger_id": trigger_id, "view": view})

    async def update_modal(self, view_id: str, title: str,
                           blocks: List[Dict[str, Any]],
                           callback_id: str = "",
                           submit_text: str = "Submit",
                           close_text: str = "Cancel") -> Dict[str, Any]:
        """Update an existing modal."""
        view: Dict[str, Any] = {
            "type": "modal",
            "callback_id": callback_id,
            "title": {"type": "plain_text", "text": title},
            "close": {"type": "plain_text", "text": close_text},
            "blocks": blocks,
        }
        if submit_text:
            view["submit"] = {"type": "plain_text", "text": submit_text}

        return await self._api_call("POST", "views.update",
                                    data={"view_id": view_id, "view": view})

    async def push_modal(self, trigger_id: str, title: str,
                         blocks: List[Dict[str, Any]],
                         callback_id: str = "",
                         submit_text: str = "Submit",
                         close_text: str = "Cancel") -> Dict[str, Any]:
        """Push a new modal onto the stack."""
        view: Dict[str, Any] = {
            "type": "modal",
            "callback_id": callback_id,
            "title": {"type": "plain_text", "text": title},
            "close": {"type": "plain_text", "text": close_text},
            "blocks": blocks,
        }
        if submit_text:
            view["submit"] = {"type": "plain_text", "text": submit_text}

        return await self._api_call("POST", "views.push",
                                    data={"trigger_id": trigger_id, "view": view})

    # ------------------------------------------------------------------
    # Slash commands & action handlers
    # ------------------------------------------------------------------

    def register_slash_command(self, command: str, handler: Callable):
        """Register a handler for a slash command.

        The handler signature should be:
            async def handler(command_text: str, payload: dict) -> dict
        The return value is sent back as the command response.
        """
        self._slash_command_handlers[command] = handler

    def register_action_handler(self, action_id: str, handler: Callable):
        """Register a handler for an interactive action.

        The handler signature should be:
            async def handler(payload: dict) -> dict
        """
        self._action_handlers[action_id] = handler

    def register_view_submission_handler(self, callback_id: str, handler: Callable):
        """Register a handler for a modal view submission.

        The handler signature should be:
            async def handler(view: dict) -> Optional[dict]
        Return None for success, or a dict of errors keyed by block_id.
        """
        self._view_submission_handlers[callback_id] = handler

    async def handle_slash_command(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch an incoming slash command to the registered handler."""
        command = payload.get("command", "").lstrip("/")
        handler = self._slash_command_handlers.get(command)
        if handler is None:
            return {"response_type": "ephemeral", "text": f"Unknown command: /{command}"}

        text = payload.get("text", "")
        return await handler(text, payload)

    async def handle_interaction(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch an interactive payload (button click, select, modal submission)."""
        interaction_type = payload.get("type")

        if interaction_type == "view_submission":
            callback_id = payload.get("view", {}).get("callback_id", "")
            handler = self._view_submission_handlers.get(callback_id)
            if handler:
                errors = await handler(payload.get("view", {}))
                if errors:
                    return {"response_action": "errors", "errors": errors}
                return {"response_action": "clear"}
            return {}

        if interaction_type in ("block_actions", "interactive_message"):
            actions = payload.get("actions", [])
            for action in actions:
                action_id = action.get("action_id", "")
                handler = self._action_handlers.get(action_id)
                if handler:
                    return await handler(payload)
            return {}

        return {}

    @staticmethod
    def verify_signature(signing_secret: str, timestamp: str,
                         body: str, signature: str, tolerance: int = 300) -> bool:
        """Verify a Slack request signature."""
        if abs(time.time() - float(timestamp)) > tolerance:
            return False
        base = f"v0:{timestamp}:{body}"
        computed = "v0=" + hmac.new(
            signing_secret.encode(), base.encode(), hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(computed, signature)

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    @property
    def blocks(self) -> BlockKit:
        """Access the Block Kit builder."""
        return self._blocks


class _RateLimiter:
    """Simple token-bucket rate limiter."""

    def __init__(self, rate: float):
        self._rate = rate
        self._tokens = rate
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self):
        """Wait until a token is available."""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_refill
            self._tokens = min(self._rate, self._tokens + elapsed * self._rate)
            self._last_refill = now

            if self._tokens < 1:
                wait = (1 - self._tokens) / self._rate
                await asyncio.sleep(wait)
                self._tokens = 0
            else:
                self._tokens -= 1
