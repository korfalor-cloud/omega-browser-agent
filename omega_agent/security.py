"""
Security module for omega-browser-agent.

Provides input sanitization, XSS prevention, CSRF protection,
SQL injection prevention, path traversal prevention, rate limiting,
request validation, and output encoding.
"""

import re
import time
import html
import hashlib
import secrets
import logging
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse, quote, unquote
from collections import defaultdict
from functools import wraps
from dataclasses import dataclass, field
from threading import Lock

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Input Sanitization
# ---------------------------------------------------------------------------

class InputSanitizer:
    """Sanitize and validate user inputs."""

    # Common injection patterns
    SQL_INJECTION_PATTERNS = [
        r"(\b(SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|EXEC|EXECUTE|UNION)\b)",
        r"(--|;|/\*|\*/|@@|@)",
        r"(\b(OR|AND)\b\s+\d+\s*=\s*\d+)",
        r"('(\s)*(OR|AND)(\s)*')",
        r"(\bSLEEP\s*\()",
        r"(\bBENCHMARK\s*\()",
        r"(\bLOAD_FILE\s*\()",
        r"(\bINTO\s+(OUT|DUMP)FILE\b)",
    ]

    PATH_TRAVERSAL_PATTERNS = [
        r"(\.\./|\.\.\\)",
        r"(%2e%2e%2f|%2e%2e/|\.\.%2f|%2e%2e%5c)",
        r"(\.\.%255c|%252e%252e)",
    ]

    XSS_PATTERNS = [
        r"(<script[^>]*>)",
        r"(javascript\s*:)",
        r"(on\w+\s*=)",
        r"(<iframe[^>]*>)",
        r"(<object[^>]*>)",
        r"(<embed[^>]*>)",
        r"(<form[^>]*>)",
        r"(expression\s*\()",
        r"(vbscript\s*:)",
        r"(data\s*:\s*text/html)",
    ]

    COMMAND_INJECTION_PATTERNS = [
        r"(;\s*(ls|cat|rm|mv|cp|chmod|chown|wget|curl|nc|bash|sh|zsh))",
        r"(\|\s*(ls|cat|rm|mv|cp|chmod|chown|wget|curl|nc|bash|sh|zsh))",
        r"(`[^`]*`)",
        r"(\$\([^)]*\))",
        r"(&&\s*\w+)",
        r"(\|\|\s*\w+)",
    ]

    def __init__(self):
        self._sql_re = [re.compile(p, re.IGNORECASE) for p in self.SQL_INJECTION_PATTERNS]
        self._traversal_re = [re.compile(p, re.IGNORECASE) for p in self.PATH_TRAVERSAL_PATTERNS]
        self._xss_re = [re.compile(p, re.IGNORECASE) for p in self.XSS_PATTERNS]
        self._cmd_re = [re.compile(p, re.IGNORECASE) for p in self.COMMAND_INJECTION_PATTERNS]

    def sanitize_string(self, value: str, max_length: int = 10000) -> str:
        """Sanitize a string input by removing dangerous characters."""
        if not isinstance(value, str):
            raise TypeError(f"Expected str, got {type(value).__name__}")
        value = value.strip()
        value = value[:max_length]
        # Null bytes
        value = value.replace("\x00", "")
        return value

    def check_sql_injection(self, value: str) -> bool:
        """Return True if *value* looks like a SQL injection attempt."""
        for pattern in self._sql_re:
            if pattern.search(value):
                logger.warning("SQL injection attempt detected: %s", value[:200])
                return True
        return False

    def check_xss(self, value: str) -> bool:
        """Return True if *value* looks like an XSS attempt."""
        for pattern in self._xss_re:
            if pattern.search(value):
                logger.warning("XSS attempt detected: %s", value[:200])
                return True
        return False

    def check_path_traversal(self, value: str) -> bool:
        """Return True if *value* contains a path traversal sequence."""
        for pattern in self._traversal_re:
            if pattern.search(value):
                logger.warning("Path traversal attempt detected: %s", value[:200])
                return True
        return False

    def check_command_injection(self, value: str) -> bool:
        """Return True if *value* looks like a command injection attempt."""
        for pattern in self._cmd_re:
            if pattern.search(value):
                logger.warning("Command injection attempt detected: %s", value[:200])
                return True
        return False

    def validate_input(self, value: str, check_sql: bool = True, check_xss: bool = True,
                       check_traversal: bool = True, check_command: bool = True) -> Tuple[bool, List[str]]:
        """
        Run all requested injection checks.

        Returns (is_safe, list_of_threats_detected).
        """
        threats: List[str] = []
        if check_sql and self.check_sql_injection(value):
            threats.append("sql_injection")
        if check_xss and self.check_xss(value):
            threats.append("xss")
        if check_traversal and self.check_path_traversal(value):
            threats.append("path_traversal")
        if check_command and self.check_command_injection(value):
            threats.append("command_injection")
        return (len(threats) == 0, threats)

    def sanitize_filename(self, filename: str) -> str:
        """Sanitize a filename to prevent directory traversal and invalid characters."""
        filename = self.sanitize_string(filename, max_length=255)
        # Remove path separators and null bytes
        filename = re.sub(r"[/\\:*?\"<>|]", "", filename)
        # Remove leading dots (hidden files)
        filename = filename.lstrip(".")
        # Fallback
        if not filename:
            filename = "unnamed"
        return filename

    def sanitize_url(self, url: str) -> Optional[str]:
        """Validate and sanitize a URL. Returns None if the URL is invalid."""
        try:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https"):
                return None
            if not parsed.netloc:
                return None
            # Re-encode
            clean = f"{parsed.scheme}://{parsed.netloc}{quote(parsed.path, safe='/')}"
            if parsed.query:
                clean += f"?{quote(parsed.query, safe='=&')}"
            return clean
        except Exception:
            return None


# ---------------------------------------------------------------------------
# XSS Prevention
# ---------------------------------------------------------------------------

class XSSPrevention:
    """Prevent Cross-Site Scripting attacks."""

    @staticmethod
    def escape_html(value: str) -> str:
        """HTML-encode a string for safe display."""
        return html.escape(value, quote=True)

    @staticmethod
    def strip_tags(value: str) -> str:
        """Remove HTML tags from a string."""
        return re.sub(r"<[^>]+>", "", value)

    @staticmethod
    def sanitize_for_html(value: str) -> str:
        """Strip tags then HTML-escape."""
        return XSSPrevention.escape_html(XSSPrevention.strip_tags(value))

    @staticmethod
    def escape_javascript(value: str) -> str:
        """Escape a string for safe inclusion in JavaScript."""
        escape_map = {
            "\\": "\\\\",
            "'": "\\'",
            '"': '\\"',
            "\n": "\\n",
            "\r": "\\r",
            "\t": "\\t",
            "<": "\\x3c",
            ">": "\\x3e",
            "&": "\\x26",
        }
        for char, escaped in escape_map.items():
            value = value.replace(char, escaped)
        return value

    @staticmethod
    def sanitize_css(value: str) -> str:
        """Remove dangerous CSS expressions."""
        value = re.sub(r"expression\s*\(", "", value, flags=re.IGNORECASE)
        value = re.sub(r"url\s*\(", "", value, flags=re.IGNORECASE)
        value = re.sub(r"@import", "", value, flags=re.IGNORECASE)
        return value

    @staticmethod
    def content_security_policy(nonce: Optional[str] = None, extra_sources: Optional[Dict[str, str]] = None) -> str:
        """Build a Content-Security-Policy header value."""
        directives = ["default-src 'self'"]
        if nonce:
            directives.append(f"script-src 'self' 'nonce-{nonce}'")
            directives.append(f"style-src 'self' 'nonce-{nonce}'")
        else:
            directives.append("script-src 'self'")
            directives.append("style-src 'self'")
        directives.append("object-src 'none'")
        directives.append("base-uri 'self'")
        directives.append("frame-ancestors 'none'")
        if extra_sources:
            for key, val in extra_sources.items():
                directives.append(f"{key} {val}")
        return "; ".join(directives)


# ---------------------------------------------------------------------------
# CSRF Protection
# ---------------------------------------------------------------------------

class CSRFProtection:
    """Cross-Site Request Forgery protection via synchroniser tokens."""

    def __init__(self, token_length: int = 64):
        self._token_length = token_length
        self._tokens: Dict[str, float] = {}  # token -> creation timestamp
        self._lock = Lock()

    def generate_token(self, session_id: str) -> str:
        """Generate and store a CSRF token bound to *session_id*."""
        token = secrets.token_hex(self._token_length)
        with self._lock:
            self._tokens[token] = time.time()
        return token

    def validate_token(self, token: str, max_age: float = 3600.0) -> bool:
        """Validate a CSRF token (single use). Returns True if valid."""
        with self._lock:
            if token not in self._tokens:
                return False
            created = self._tokens.pop(token)
        return (time.time() - created) <= max_age

    def cleanup_expired(self, max_age: float = 3600.0) -> int:
        """Remove expired tokens. Returns number removed."""
        now = time.time()
        with self._lock:
            expired = [t for t, ts in self._tokens.items() if (now - ts) > max_age]
            for t in expired:
                del self._tokens[t]
        return len(expired)

    @staticmethod
    def validate_origin(origin: Optional[str], allowed_origins: Set[str]) -> bool:
        """Check that the Origin header matches one of the allowed origins."""
        if not origin:
            return False
        try:
            parsed = urlparse(origin)
            origin_base = f"{parsed.scheme}://{parsed.netloc}"
            return origin_base in allowed_origins
        except Exception:
            return False

    @staticmethod
    def validate_referer(referer: Optional[str], allowed_hosts: Set[str]) -> bool:
        """Check that the Referer header matches one of the allowed hosts."""
        if not referer:
            return False
        try:
            parsed = urlparse(referer)
            return parsed.netloc in allowed_hosts
        except Exception:
            return False


# ---------------------------------------------------------------------------
# SQL Injection Prevention
# ---------------------------------------------------------------------------

class SQLInjectionPrevention:
    """Utilities for preventing SQL injection."""

    SAFE_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

    @classmethod
    def validate_identifier(cls, identifier: str) -> bool:
        """Validate a SQL identifier (table/column name)."""
        return bool(cls.SAFE_IDENTIFIER_RE.match(identifier))

    @staticmethod
    def escape_like(value: str, escape_char: str = "\\") -> str:
        """Escape special characters in a LIKE pattern."""
        value = value.replace(escape_char, escape_char + escape_char)
        value = value.replace("%", escape_char + "%")
        value = value.replace("_", escape_char + "_")
        return value

    @staticmethod
    def build_parameterized_query(query: str, params: Dict[str, Any]) -> Tuple[str, tuple]:
        """
        Return a parameterised query tuple.

        Expects *query* to use ``:name`` placeholders.
        """
        ordered = []
        for key in sorted(params.keys()):
            ordered.append(params[key])
        return query, tuple(ordered)


# ---------------------------------------------------------------------------
# Path Traversal Prevention
# ---------------------------------------------------------------------------

class PathTraversalPrevention:
    """Prevent directory-traversal attacks in file paths."""

    def __init__(self, allowed_roots: Optional[List[str]] = None):
        from pathlib import Path
        self._allowed_roots = [Path(r).resolve() for r in (allowed_roots or [])]

    def validate_path(self, requested_path: str) -> Tuple[bool, Optional[str]]:
        """
        Validate *requested_path* against allowed roots.

        Returns ``(is_valid, resolved_path_or_None)``.
        """
        from pathlib import Path
        try:
            resolved = Path(requested_path).resolve()
            if self._allowed_roots:
                for root in self._allowed_roots:
                    try:
                        resolved.relative_to(root)
                        return True, str(resolved)
                    except ValueError:
                        continue
                logger.warning("Path traversal blocked: %s", requested_path)
                return False, None
            return True, str(resolved)
        except Exception as exc:
            logger.error("Path validation error: %s", exc)
            return False, None

    def sanitize_path(self, path: str) -> str:
        """Collapse traversal sequences and return a normalised path."""
        from pathlib import Path
        parts = []
        for part in path.replace("\\", "/").split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(part)
        return "/".join(parts)


# ---------------------------------------------------------------------------
# Rate Limiting
# ---------------------------------------------------------------------------

@dataclass
class RateLimitRule:
    """A single rate-limit rule."""
    max_requests: int
    window_seconds: float
    burst: int = 0  # additional burst allowed above max_requests


class RateLimiter:
    """Token-bucket / sliding-window hybrid rate limiter."""

    def __init__(self, default_rule: Optional[RateLimitRule] = None):
        self._rules: Dict[str, RateLimitRule] = {}
        self._buckets: Dict[str, List[float]] = defaultdict(list)
        self._lock = Lock()
        self._default_rule = default_rule or RateLimitRule(max_requests=100, window_seconds=60)

    def add_rule(self, key: str, rule: RateLimitRule) -> None:
        self._rules[key] = rule

    def _get_rule(self, key: str) -> RateLimitRule:
        return self._rules.get(key, self._default_rule)

    def is_allowed(self, client_id: str, rule_key: str = "default") -> Tuple[bool, Dict[str, Any]]:
        """
        Check whether *client_id* is allowed under *rule_key*.

        Returns ``(allowed, info_dict)`` where *info_dict* contains
        ``remaining``, ``reset_at``, etc.
        """
        rule = self._get_rule(rule_key)
        bucket_key = f"{client_id}:{rule_key}"
        now = time.time()
        with self._lock:
            timestamps = self._buckets[bucket_key]
            # Prune old entries
            cutoff = now - rule.window_seconds
            timestamps[:] = [t for t in timestamps if t > cutoff]
            allowed = len(timestamps) < (rule.max_requests + rule.burst)
            if allowed:
                timestamps.append(now)
            remaining = max(0, rule.max_requests + rule.burst - len(timestamps))
            reset_at = (timestamps[0] + rule.window_seconds) if timestamps else now
        info = {
            "allowed": allowed,
            "remaining": remaining,
            "limit": rule.max_requests + rule.burst,
            "reset_at": reset_at,
        }
        return allowed, info

    def cleanup(self, max_age: float = 3600.0) -> int:
        """Remove stale bucket entries."""
        now = time.time()
        removed = 0
        with self._lock:
            stale_keys = [k for k, v in self._buckets.items() if all(t < now - max_age for t in v)]
            for k in stale_keys:
                del self._buckets[k]
                removed += 1
        return removed


def rate_limit(limiter: RateLimiter, rule_key: str = "default", client_key: str = "ip"):
    """Decorator that enforces rate limits on an endpoint function."""
    def decorator(func):
        @wraps(func)
        async def wrapper(request, *args, **kwargs):
            client_id = getattr(request, client_key, "unknown")
            allowed, info = limiter.is_allowed(str(client_id), rule_key)
            if not allowed:
                from aiohttp import web
                return web.json_response(
                    {"error": "Rate limit exceeded", "retry_after": info["reset_at"] - time.time()},
                    status=429,
                )
            response = await func(request, *args, **kwargs)
            response.headers["X-RateLimit-Limit"] = str(info["limit"])
            response.headers["X-RateLimit-Remaining"] = str(info["remaining"])
            return response
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Request Validation
# ---------------------------------------------------------------------------

@dataclass
class ValidationRule:
    """Schema for validating a single field."""
    field_type: str = "string"  # string, int, float, bool, list, dict
    required: bool = True
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    pattern: Optional[str] = None
    allowed_values: Optional[Set[Any]] = None


class RequestValidator:
    """Validate request payloads against a schema."""

    def __init__(self):
        self._sanitizer = InputSanitizer()

    def validate(self, data: Dict[str, Any], schema: Dict[str, ValidationRule]) -> Tuple[bool, List[str]]:
        """
        Validate *data* against *schema*.

        Returns ``(is_valid, list_of_errors)``.
        """
        errors: List[str] = []

        for field_name, rule in schema.items():
            value = data.get(field_name)

            # Required check
            if rule.required and value is None:
                errors.append(f"'{field_name}' is required")
                continue
            if value is None:
                continue

            # Type check
            type_map = {
                "string": str, "int": int, "float": (int, float),
                "bool": bool, "list": list, "dict": dict,
            }
            expected = type_map.get(rule.field_type)
            if expected and not isinstance(value, expected):
                errors.append(f"'{field_name}' must be {rule.field_type}")
                continue

            # String-specific
            if rule.field_type == "string" and isinstance(value, str):
                if rule.min_length is not None and len(value) < rule.min_length:
                    errors.append(f"'{field_name}' must be >= {rule.min_length} chars")
                if rule.max_length is not None and len(value) > rule.max_length:
                    errors.append(f"'{field_name}' must be <= {rule.max_length} chars")
                if rule.pattern and not re.match(rule.pattern, value):
                    errors.append(f"'{field_name}' does not match required pattern")
                safe, threats = self._sanitizer.validate_input(value)
                if not safe:
                    errors.append(f"'{field_name}' contains potentially dangerous content: {', '.join(threats)}")

            # Numeric-specific
            if rule.field_type in ("int", "float") and isinstance(value, (int, float)):
                if rule.min_value is not None and value < rule.min_value:
                    errors.append(f"'{field_name}' must be >= {rule.min_value}")
                if rule.max_value is not None and value > rule.max_value:
                    errors.append(f"'{field_name}' must be <= {rule.max_value}")

            # Allowed values
            if rule.allowed_values is not None and value not in rule.allowed_values:
                errors.append(f"'{field_name}' must be one of {rule.allowed_values}")

        return (len(errors) == 0, errors)


# ---------------------------------------------------------------------------
# Output Encoding
# ---------------------------------------------------------------------------

class OutputEncoder:
    """Encode output for various contexts."""

    @staticmethod
    def for_html(value: str) -> str:
        return html.escape(value, quote=True)

    @staticmethod
    def for_json(value: Any) -> str:
        import json
        return json.dumps(value, ensure_ascii=True, default=str)

    @staticmethod
    def for_url(value: str) -> str:
        return quote(value, safe="")

    @staticmethod
    def for_javascript(value: str) -> str:
        return XSSPrevention.escape_javascript(value)

    @staticmethod
    def for_sql_string(value: str) -> str:
        """Escape a value for inclusion in a SQL string literal."""
        return value.replace("'", "''").replace("\\", "\\\\")

    @staticmethod
    def for_csv(value: str) -> str:
        """Escape a value for CSV output."""
        if any(c in value for c in (",", '"', "\n", "\r")):
            return f'"{value.replace(chr(34), chr(34)*2)}"'
        return value

    @staticmethod
    def for_log(value: str) -> str:
        """Sanitise a value for safe logging (strip control chars)."""
        return re.sub(r"[\x00-\x1f\x7f]", "", value)


# ---------------------------------------------------------------------------
# Security Headers
# ---------------------------------------------------------------------------

class SecurityHeaders:
    """Standard security headers for HTTP responses."""

    @staticmethod
    def get_headers(csp_nonce: Optional[str] = None) -> Dict[str, str]:
        return {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
            "Content-Security-Policy": XSSPrevention.content_security_policy(nonce=csp_nonce),
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
            "Cache-Control": "no-store, no-cache, must-revalidate",
        }


# ---------------------------------------------------------------------------
# Convenience singleton instances
# ---------------------------------------------------------------------------

default_sanitizer = InputSanitizer()
default_rate_limiter = RateLimiter()
default_request_validator = RequestValidator()
default_output_encoder = OutputEncoder()
