"""
Enhanced Email Integration

Provides SMTP/IMAP support, HTML emails, attachments, templates,
bulk sending, bounce handling, and analytics.
"""

import asyncio
import email as email_lib
import imaplib
import json
import logging
import mimetypes
import os
import smtplib
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.mime.application import MIMEApplication
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, parseaddr
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class EmailPriority(Enum):
    """Email priority levels."""
    LOW = "5"
    NORMAL = "3"
    HIGH = "1"


@dataclass
class SMTPConfig:
    """SMTP server configuration."""
    host: str
    port: int = 587
    username: str = ""
    password: str = ""
    use_tls: bool = True
    use_ssl: bool = False
    timeout: int = 30
    from_email: str = ""
    from_name: str = "Omega Agent"
    max_connections: int = 5


@dataclass
class IMAPConfig:
    """IMAP server configuration."""
    host: str
    port: int = 993
    username: str = ""
    password: str = ""
    use_ssl: bool = True
    mailbox: str = "INBOX"


@dataclass
class EmailMessage:
    """Represents an outbound email message."""
    to: List[str]
    subject: str
    body: str = ""
    html_body: str = ""
    cc: List[str] = field(default_factory=list)
    bcc: List[str] = field(default_factory=list)
    from_email: Optional[str] = None
    from_name: Optional[str] = None
    reply_to: Optional[str] = None
    attachments: List[Dict[str, Any]] = field(default_factory=list)
    headers: Dict[str, str] = field(default_factory=dict)
    priority: EmailPriority = EmailPriority.NORMAL
    template_id: Optional[str] = None
    template_vars: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ReceivedEmail:
    """Represents an inbound email message."""
    uid: str
    message_id: str
    from_addr: str
    to_addrs: List[str]
    cc_addrs: List[str]
    subject: str
    date: Optional[datetime]
    body_text: str
    body_html: str
    attachments: List[Dict[str, Any]]
    headers: Dict[str, str]
    is_read: bool = False
    is_answered: bool = False
    is_flagged: bool = False
    mailbox: str = "INBOX"


@dataclass
class EmailTemplate:
    """An email template with variable substitution."""
    id: str
    name: str
    subject: str
    html_body: str
    text_body: str = ""
    variables: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SendResult:
    """Result of sending a single email."""
    success: bool
    message_id: str = ""
    error: str = ""
    recipient: str = ""
    timestamp: float = 0.0


@dataclass
class BulkSendResult:
    """Result of a bulk send operation."""
    total: int = 0
    sent: int = 0
    failed: int = 0
    results: List[SendResult] = field(default_factory=list)
    started_at: float = 0.0
    finished_at: float = 0.0

    @property
    def duration(self) -> float:
        return self.finished_at - self.started_at

    @property
    def success_rate(self) -> float:
        return (self.sent / self.total * 100) if self.total > 0 else 0.0


@dataclass
class BounceRecord:
    """Records a bounced email."""
    recipient: str
    error_code: int
    error_message: str
    timestamp: float
    message_id: str = ""
    is_hard: bool = False


@dataclass
class EmailAnalytics:
    """Tracks email sending analytics."""
    total_sent: int = 0
    total_delivered: int = 0
    total_bounced: int = 0
    total_opened: int = 0
    total_clicked: int = 0
    total_complaints: int = 0
    bounce_records: List[BounceRecord] = field(default_factory=list)
    send_history: List[Dict[str, Any]] = field(default_factory=list)
    per_recipient: Dict[str, Dict[str, int]] = field(
        default_factory=lambda: defaultdict(lambda: {
            "sent": 0, "delivered": 0, "bounced": 0, "opened": 0
        })
    )

    def record_send(self, recipient: str, message_id: str = ""):
        self.total_sent += 1
        self.per_recipient[recipient]["sent"] += 1
        self.send_history.append({
            "recipient": recipient,
            "message_id": message_id,
            "timestamp": time.time(),
            "status": "sent"
        })

    def record_bounce(self, bounce: BounceRecord):
        self.total_bounced += 1
        self.bounce_records.append(bounce)
        self.per_recipient[bounce.recipient]["bounced"] += 1

    def record_open(self, recipient: str):
        self.total_opened += 1
        self.per_recipient[recipient]["opened"] += 1

    def record_click(self, recipient: str):
        self.total_clicked += 1

    def get_summary(self) -> Dict[str, Any]:
        return {
            "total_sent": self.total_sent,
            "total_delivered": self.total_delivered,
            "total_bounced": self.total_bounced,
            "total_opened": self.total_opened,
            "total_clicked": self.total_clicked,
            "total_complaints": self.total_complaints,
            "bounce_rate": (
                self.total_bounced / self.total_sent * 100
                if self.total_sent > 0 else 0.0
            ),
            "open_rate": (
                self.total_opened / self.total_delivered * 100
                if self.total_delivered > 0 else 0.0
            ),
        }

    def get_top_recipients(self, limit: int = 10) -> List[Dict[str, Any]]:
        return sorted(
            [
                {"email": email, **stats}
                for email, stats in self.per_recipient.items()
            ],
            key=lambda x: x["sent"],
            reverse=True
        )[:limit]


class TemplateEngine:
    """Simple template engine for emails using {{variable}} syntax."""

    @staticmethod
    def render(template: str, variables: Dict[str, Any]) -> str:
        """Render a template string with variable substitution."""
        result = template
        for key, value in variables.items():
            result = result.replace("{{" + key + "}}", str(value))
        return result

    @staticmethod
    def extract_variables(template: str) -> List[str]:
        """Extract variable names from a template string."""
        import re
        return list(set(re.findall(r"\{\{(\w+)\}\}", template)))


class EmailIntegration:
    """
    Enhanced email integration with SMTP and IMAP support.

    Features:
    - SMTP sending with TLS/SSL
    - IMAP receiving with folder support
    - HTML emails with plain-text fallback
    - File attachments (local files and in-memory bytes)
    - Template system with variable substitution
    - Bulk sending with configurable concurrency
    - Bounce tracking and handling
    - Sending analytics and per-recipient stats
    """

    def __init__(self, smtp_config: SMTPConfig,
                 imap_config: Optional[IMAPConfig] = None):
        self.smtp_config = smtp_config
        self.imap_config = imap_config
        self._templates: Dict[str, EmailTemplate] = {}
        self._analytics = EmailAnalytics()
        self._bounce_handlers: List[Callable] = []
        self._tracking_domain: Optional[str] = None

    # ------------------------------------------------------------------
    # Templates
    # ------------------------------------------------------------------

    def register_template(self, template: EmailTemplate):
        """Register an email template for later use."""
        self._templates[template.id] = template

    def register_templates(self, templates: List[EmailTemplate]):
        """Register multiple templates at once."""
        for t in templates:
            self._templates[t.id] = t

    def get_template(self, template_id: str) -> Optional[EmailTemplate]:
        """Retrieve a registered template."""
        return self._templates.get(template_id)

    def list_templates(self) -> List[EmailTemplate]:
        """List all registered templates."""
        return list(self._templates.values())

    def _resolve_template(self, message: EmailMessage) -> EmailMessage:
        """If a template_id is set, resolve it and merge into the message."""
        if not message.template_id:
            return message

        template = self._templates.get(message.template_id)
        if template is None:
            raise ValueError(f"Template not found: {message.template_id}")

        merged_vars = {**template.variables and {}, **message.template_vars}
        msg = EmailMessage(
            to=message.to,
            subject=TemplateEngine.render(template.subject, merged_vars),
            body=TemplateEngine.render(template.text_body, merged_vars),
            html_body=TemplateEngine.render(template.html_body, merged_vars),
            cc=message.cc,
            bcc=message.bcc,
            from_email=message.from_email,
            from_name=message.from_name,
            reply_to=message.reply_to,
            attachments=message.attachments,
            headers=message.headers,
            priority=message.priority,
            tags=message.tags,
            metadata=message.metadata,
        )
        return msg

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------

    def _build_mime(self, message: EmailMessage) -> MIMEMultipart:
        """Build a MIME message from an EmailMessage."""
        msg: MIMEMultipart

        if message.html_body and message.body:
            msg = MIMEMultipart("alternative")
            msg.attach(MIMEText(message.body, "plain", "utf-8"))
            msg.attach(MIMEText(message.html_body, "html", "utf-8"))
        elif message.html_body:
            msg = MIMEMultipart("alternative")
            msg.attach(MIMEText(message.html_body, "html", "utf-8"))
        else:
            msg = MIMEMultipart("alternative")
            msg.attach(MIMEText(message.body, "plain", "utf-8"))

        # Wrap in mixed if we have attachments
        if message.attachments:
            mixed = MIMEMultipart("mixed")
            mixed.attach(msg)
            for att in message.attachments:
                mixed.attach(self._build_attachment(att))
            msg = mixed

        from_addr = formataddr((
            message.from_name or self.smtp_config.from_name,
            message.from_email or self.smtp_config.from_email
        ))
        msg["From"] = from_addr
        msg["To"] = ", ".join(message.to)
        if message.cc:
            msg["Cc"] = ", ".join(message.cc)
        msg["Subject"] = message.subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = email_lib.utils.make_msgid()
        msg["X-Mailer"] = "OmegaAgent-Email/1.0"

        if message.reply_to:
            msg["Reply-To"] = message.reply_to
        if message.priority != EmailPriority.NORMAL:
            msg["X-Priority"] = message.priority.value

        for key, value in message.headers.items():
            msg[key] = value

        if message.tags:
            msg["X-Tags"] = ",".join(message.tags)

        return msg

    @staticmethod
    def _build_attachment(att: Dict[str, Any]) -> MIMEBase:
        """Build a MIME attachment from a descriptor dict.

        Supports:
            {"path": "/path/to/file"}
            {"data": bytes, "filename": "name.ext", "mime_type": "application/pdf"}
        """
        if "path" in att:
            path = att["path"]
            filename = att.get("filename", os.path.basename(path))
            mime_type, _ = mimetypes.guess_type(filename)
            maintype, subtype = (mime_type or "application/octet-stream").split("/", 1)

            with open(path, "rb") as f:
                part = MIMEBase(maintype, subtype)
                part.set_payload(f.read())
        elif "data" in att:
            data = att["data"]
            filename = att.get("filename", "attachment")
            mime_type = att.get("mime_type", "application/octet-stream")
            maintype, subtype = mime_type.split("/", 1)
            part = MIMEBase(maintype, subtype)
            if isinstance(data, str):
                data = data.encode("utf-8")
            part.set_payload(data)
        else:
            raise ValueError("Attachment must have 'path' or 'data'")

        email_lib.encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition", "attachment",
            filename=filename
        )
        return part

    def _send_via_smtp(self, mime_msg: MIMEMultipart):
        """Send a MIME message via SMTP (blocking)."""
        cfg = self.smtp_config
        if cfg.use_ssl:
            server = smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=cfg.timeout)
        else:
            server = smtplib.SMTP(cfg.host, cfg.port, timeout=cfg.timeout)

        try:
            server.ehlo()
            if cfg.use_tls and not cfg.use_ssl:
                server.starttls()
                server.ehlo()
            if cfg.username:
                server.login(cfg.username, cfg.password)
            server.send_message(mime_msg)
        finally:
            server.quit()

    async def send(self, message: EmailMessage) -> SendResult:
        """Send a single email asynchronously."""
        try:
            message = self._resolve_template(message)
        except ValueError as exc:
            return SendResult(success=False, error=str(exc))

        mime_msg = self._build_mime(message)
        message_id = mime_msg["Message-ID"]
        recipient = ", ".join(message.to)

        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._send_via_smtp, mime_msg)
            self._analytics.record_send(recipient, message_id)
            self._analytics.total_delivered += 1
            return SendResult(
                success=True, message_id=message_id,
                recipient=recipient, timestamp=time.time()
            )
        except smtplib.SMTPRecipientsRefused as exc:
            for addr, (code, msg) in exc.recipients.items():
                self._analytics.record_bounce(BounceRecord(
                    recipient=addr, error_code=code,
                    error_message=msg.decode() if isinstance(msg, bytes) else msg,
                    timestamp=time.time(), message_id=message_id,
                    is_hard=code >= 500
                ))
            return SendResult(success=False, error=str(exc), recipient=recipient)
        except Exception as exc:
            logger.error("Failed to send email: %s", exc)
            return SendResult(success=False, error=str(exc), recipient=recipient)

    async def send_bulk(self, messages: List[EmailMessage],
                        concurrency: int = 5,
                        delay_between: float = 0.1) -> BulkSendResult:
        """Send multiple emails with controlled concurrency."""
        result = BulkSendResult(total=len(messages), started_at=time.time())
        semaphore = asyncio.Semaphore(concurrency)

        async def _send_one(msg: EmailMessage):
            async with semaphore:
                res = await self.send(msg)
                result.results.append(res)
                if res.success:
                    result.sent += 1
                else:
                    result.failed += 1
                if delay_between > 0:
                    await asyncio.sleep(delay_between)

        tasks = [_send_one(m) for m in messages]
        await asyncio.gather(*tasks, return_exceptions=True)
        result.finished_at = time.time()
        return result

    # ------------------------------------------------------------------
    # Receiving (IMAP)
    # ------------------------------------------------------------------

    async def fetch_emails(self, mailbox: Optional[str] = None,
                           folder: str = "INBOX",
                           search: str = "ALL",
                           limit: int = 50,
                           mark_read: bool = False) -> List[ReceivedEmail]:
        """Fetch emails from an IMAP mailbox."""
        if self.imap_config is None:
            raise RuntimeError("IMAP not configured")

        cfg = self.imap_config
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self._fetch_blocking, cfg, folder, search, limit, mark_read
        )

    def _fetch_blocking(self, cfg: IMAPConfig, folder: str,
                        search: str, limit: int,
                        mark_read: bool) -> List[ReceivedEmail]:
        """Blocking IMAP fetch (runs in executor)."""
        if cfg.use_ssl:
            imap = imaplib.IMAP4_SSL(cfg.host, cfg.port)
        else:
            imap = imaplib.IMAP4(cfg.host, cfg.port)

        imap.login(cfg.username, cfg.password)
        imap.select(folder, readonly=not mark_read)

        status, data = imap.search(None, search)
        if status != "OK":
            imap.logout()
            return []

        uids = data[0].split()
        if not uids:
            imap.logout()
            return []

        uids = uids[-limit:]

        emails: List[ReceivedEmail] = []
        for uid in reversed(uids):
            status, msg_data = imap.fetch(uid, "(RFC822)")
            if status != "OK":
                continue
            raw = msg_data[0][1]
            parsed = email_lib.message_from_bytes(raw)
            received = self._parse_email(parsed, uid.decode())
            emails.append(received)

            if mark_read:
                imap.store(uid, "+FLAGS", "\\Seen")

        imap.logout()
        return emails

    def _parse_email(self, msg: email_lib.message.Message, uid: str) -> ReceivedEmail:
        """Parse an email.message.Message into a ReceivedEmail."""
        body_text = ""
        body_html = ""
        attachments: List[Dict[str, Any]] = []
        headers: Dict[str, str] = {}

        for key in ("From", "To", "Cc", "Subject", "Date", "Message-ID",
                     "In-Reply-To", "References"):
            val = msg.get(key, "")
            if val:
                headers[key] = val

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))

                if "attachment" in disposition:
                    filename = part.get_filename() or "attachment"
                    attachments.append({
                        "filename": filename,
                        "mime_type": content_type,
                        "data": part.get_payload(decode=True),
                        "size": len(part.get_payload(decode=True) or b""),
                    })
                elif content_type == "text/plain":
                    body_text = part.get_payload(decode=True).decode(
                        part.get_content_charset() or "utf-8", errors="replace"
                    )
                elif content_type == "text/html":
                    body_html = part.get_payload(decode=True).decode(
                        part.get_content_charset() or "utf-8", errors="replace"
                    )
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                text = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
                if msg.get_content_type() == "text/html":
                    body_html = text
                else:
                    body_text = text

        from_addr = parseaddr(msg.get("From", ""))[1]
        to_addrs = [addr.strip() for addr in msg.get("To", "").split(",") if addr.strip()]
        cc_addrs = [addr.strip() for addr in msg.get("Cc", "").split(",") if addr.strip()]

        date_str = msg.get("Date", "")
        try:
            parsed_date = email_lib.utils.parsedate_to_datetime(date_str)
        except Exception:
            parsed_date = None

        flags_raw = ""
        return ReceivedEmail(
            uid=uid,
            message_id=msg.get("Message-ID", ""),
            from_addr=from_addr,
            to_addrs=to_addrs,
            cc_addrs=cc_addrs,
            subject=msg.get("Subject", ""),
            date=parsed_date,
            body_text=body_text,
            body_html=body_html,
            attachments=attachments,
            headers=headers,
            is_read="\\Seen" in flags_raw,
            is_answered="\\Answered" in flags_raw,
            is_flagged="\\Flagged" in flags_raw,
        )

    async def mark_as_read(self, uid: str, folder: str = "INBOX"):
        """Mark an email as read."""
        if self.imap_config is None:
            return
        cfg = self.imap_config
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._mark_read_blocking, cfg, uid, folder)

    def _mark_read_blocking(self, cfg: IMAPConfig, uid: str, folder: str):
        if cfg.use_ssl:
            imap = imaplib.IMAP4_SSL(cfg.host, cfg.port)
        else:
            imap = imaplib.IMAP4(cfg.host, cfg.port)
        imap.login(cfg.username, cfg.password)
        imap.select(folder)
        imap.store(uid.encode(), "+FLAGS", "\\Seen")
        imap.logout()

    async def move_email(self, uid: str, source: str, destination: str):
        """Move an email between folders."""
        if self.imap_config is None:
            return
        cfg = self.imap_config
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, self._move_blocking, cfg, uid, source, destination
        )

    def _move_blocking(self, cfg: IMAPConfig, uid: str, source: str, destination: str):
        if cfg.use_ssl:
            imap = imaplib.IMAP4_SSL(cfg.host, cfg.port)
        else:
            imap = imaplib.IMAP4(cfg.host, cfg.port)
        imap.login(cfg.username, cfg.password)
        imap.select(source)
        imap.copy(uid.encode(), destination)
        imap.store(uid.encode(), "+FLAGS", "\\Deleted")
        imap.expunge()
        imap.logout()

    async def list_folders(self) -> List[str]:
        """List available IMAP folders."""
        if self.imap_config is None:
            return []
        cfg = self.imap_config
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._list_folders_blocking, cfg)

    def _list_folders_blocking(self, cfg: IMAPConfig) -> List[str]:
        if cfg.use_ssl:
            imap = imaplib.IMAP4_SSL(cfg.host, cfg.port)
        else:
            imap = imaplib.IMAP4(cfg.host, cfg.port)
        imap.login(cfg.username, cfg.password)
        status, data = imap.list()
        imap.logout()
        folders = []
        if status == "OK":
            for item in data:
                parts = item.decode().split('"')
                if len(parts) >= 3:
                    folders.append(parts[-2])
        return folders

    # ------------------------------------------------------------------
    # Bounce handling
    # ------------------------------------------------------------------

    def register_bounce_handler(self, handler: Callable[[BounceRecord], None]):
        """Register a callback for bounce events."""
        self._bounce_handlers.append(handler)

    def _notify_bounce_handlers(self, bounce: BounceRecord):
        for handler in self._bounce_handlers:
            try:
                handler(bounce)
            except Exception:
                logger.exception("Bounce handler error")

    async def check_bounce_folder(self, folder: str = "INBOX.Bounces",
                                  limit: int = 100) -> List[ReceivedEmail]:
        """Check a bounce folder for delivery failure notifications."""
        try:
            return await self.fetch_emails(folder=folder, search="UNSEEN", limit=limit)
        except Exception:
            logger.warning("Could not read bounce folder '%s'", folder)
            return []

    # ------------------------------------------------------------------
    # Analytics
    # ------------------------------------------------------------------

    def get_analytics(self) -> Dict[str, Any]:
        """Get sending analytics summary."""
        return self._analytics.get_summary()

    def get_top_recipients(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get the most-messaged recipients."""
        return self._analytics.get_top_recipients(limit)

    def get_send_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent send history."""
        return self._analytics.send_history[-limit:]

    def reset_analytics(self):
        """Reset all analytics counters."""
        self._analytics = EmailAnalytics()

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def close(self):
        """Release resources (no-op for stateless SMTP, but available for symmetry)."""
        pass
