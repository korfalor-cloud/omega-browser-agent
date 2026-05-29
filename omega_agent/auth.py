"""
Authentication and authorisation system for omega-browser-agent.

API key authentication, OAuth2 support, JWT token management,
session management, role-based access control, permission system,
and token refresh.
"""

import os
import time
import hmac
import secrets
import logging
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from functools import wraps
from collections import defaultdict
from threading import Lock

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------

@dataclass
class User:
    """Represents an authenticated user."""
    user_id: str
    username: str
    email: str = ""
    roles: Set[str] = field(default_factory=lambda: {"user"})
    permissions: Set[str] = field(default_factory=set)
    is_active: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    last_login: float = 0.0


@dataclass
class Session:
    """Represents an active user session."""
    session_id: str
    user_id: str
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    ttl: float = 3600.0  # 1 hour
    ip_address: str = ""
    user_agent: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_expired(self) -> bool:
        return (time.time() - self.last_activity) > self.ttl

    def touch(self) -> None:
        self.last_activity = time.time()


@dataclass
class APIKey:
    """Represents an API key."""
    key_id: str
    key_hash: str  # SHA-256 hash of the raw key
    user_id: str
    name: str = ""
    scopes: Set[str] = field(default_factory=set)
    is_active: bool = True
    created_at: float = field(default_factory=time.time)
    expires_at: Optional[float] = None
    last_used: float = 0.0

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and time.time() > self.expires_at


@dataclass
class OAuth2Config:
    """OAuth2 provider configuration."""
    client_id: str = ""
    client_secret: str = ""
    authorization_url: str = ""
    token_url: str = ""
    redirect_uri: str = ""
    scopes: List[str] = field(default_factory=list)
    userinfo_url: str = ""


# ---------------------------------------------------------------------------
# Role-Based Access Control (RBAC)
# ---------------------------------------------------------------------------

class RBACManager:
    """Manage roles, permissions, and their hierarchy."""

    def __init__(self):
        self._roles: Dict[str, Set[str]] = {}       # role -> permissions
        self._hierarchy: Dict[str, Set[str]] = {}    # role -> parent roles
        self._lock = Lock()

    def create_role(self, role: str, permissions: Optional[Set[str]] = None, parents: Optional[Set[str]] = None) -> None:
        with self._lock:
            self._roles[role] = permissions or set()
            if parents:
                self._hierarchy[role] = parents

    def add_permission(self, role: str, permission: str) -> None:
        with self._lock:
            if role not in self._roles:
                self._roles[role] = set()
            self._roles[role].add(permission)

    def remove_permission(self, role: str, permission: str) -> None:
        with self._lock:
            if role in self._roles:
                self._roles[role].discard(permission)

    def get_permissions(self, role: str) -> Set[str]:
        """Get all permissions for *role*, including inherited ones."""
        visited: Set[str] = set()
        perms: Set[str] = set()
        stack = [role]
        with self._lock:
            while stack:
                r = stack.pop()
                if r in visited:
                    continue
                visited.add(r)
                perms.update(self._roles.get(r, set()))
                for parent in self._hierarchy.get(r, set()):
                    stack.append(parent)
        return perms

    def has_permission(self, roles: Set[str], permission: str) -> bool:
        """Check if any of *roles* grants *permission*."""
        for role in roles:
            if permission in self.get_permissions(role):
                return True
        return False

    def check_permission(self, roles: Set[str], required: str) -> bool:
        """Alias for :meth:`has_permission`."""
        return self.has_permission(roles, required)

    def list_roles(self) -> List[str]:
        with self._lock:
            return list(self._roles.keys())


# ---------------------------------------------------------------------------
# Permission System
# ---------------------------------------------------------------------------

class PermissionChecker:
    """Evaluate permission requirements against a user's grants."""

    # Built-in permissions
    PERMISSIONS = {
        "read": "Read access to resources",
        "write": "Write access to resources",
        "delete": "Delete resources",
        "admin": "Full administrative access",
        "execute": "Execute actions/commands",
        "manage_users": "Manage user accounts",
        "manage_roles": "Manage roles and permissions",
        "api_access": "Access the API",
        "view_metrics": "View system metrics",
        "manage_config": "Manage system configuration",
    }

    def __init__(self, rbac: RBACManager):
        self._rbac = rbac

    def check(self, user: User, permission: str) -> bool:
        if not user.is_active:
            return False
        # Direct permission
        if permission in user.permissions:
            return True
        # Via roles
        return self._rbac.has_permission(user.roles, permission)

    def check_all(self, user: User, permissions: Set[str]) -> bool:
        return all(self.check(user, p) for p in permissions)

    def check_any(self, user: User, permissions: Set[str]) -> bool:
        return any(self.check(user, p) for p in permissions)


# ---------------------------------------------------------------------------
# API Key Authentication
# ---------------------------------------------------------------------------

class APIKeyAuth:
    """Manage and verify API keys."""

    def __init__(self):
        self._keys: Dict[str, APIKey] = {}  # key_id -> APIKey
        self._lock = Lock()

    def create_key(self, user_id: str, name: str = "", scopes: Optional[Set[str]] = None,
                   expires_in: Optional[float] = None) -> Tuple[str, APIKey]:
        """
        Create a new API key.

        Returns ``(raw_key, api_key_record)``.  The raw key is shown only once.
        """
        import hashlib
        raw_key = f"omega_{secrets.token_urlsafe(48)}"
        key_id = secrets.token_hex(16)
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        api_key = APIKey(
            key_id=key_id,
            key_hash=key_hash,
            user_id=user_id,
            name=name,
            scopes=scopes or set(),
            expires_at=(time.time() + expires_in) if expires_in else None,
        )
        with self._lock:
            self._keys[key_id] = api_key
        return raw_key, api_key

    def verify_key(self, raw_key: str) -> Optional[APIKey]:
        """Verify a raw API key and return its record, or None."""
        import hashlib
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        with self._lock:
            for api_key in self._keys.values():
                if api_key.key_hash == key_hash and api_key.is_active and not api_key.is_expired:
                    api_key.last_used = time.time()
                    return api_key
        return None

    def revoke_key(self, key_id: str) -> bool:
        with self._lock:
            if key_id in self._keys:
                self._keys[key_id].is_active = False
                return True
        return False

    def list_keys(self, user_id: str) -> List[APIKey]:
        with self._lock:
            return [k for k in self._keys.values() if k.user_id == user_id]


# ---------------------------------------------------------------------------
# OAuth2 Support
# ---------------------------------------------------------------------------

class OAuth2Provider:
    """OAuth2 authorisation code flow helper."""

    def __init__(self, config: OAuth2Config):
        self._config = config
        self._states: Dict[str, float] = {}  # state -> timestamp
        self._lock = Lock()

    def get_authorization_url(self, state: Optional[str] = None) -> Tuple[str, str]:
        """
        Build the authorisation URL.

        Returns ``(url, state)``.
        """
        from urllib.parse import urlencode
        if state is None:
            state = secrets.token_hex(32)
        with self._lock:
            self._states[state] = time.time()
        params = {
            "client_id": self._config.client_id,
            "redirect_uri": self._config.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self._config.scopes),
            "state": state,
        }
        url = f"{self._config.authorization_url}?{urlencode(params)}"
        return url, state

    def validate_state(self, state: str, max_age: float = 600.0) -> bool:
        with self._lock:
            ts = self._states.pop(state, None)
        if ts is None:
            return False
        return (time.time() - ts) <= max_age

    async def exchange_code(self, code: str) -> Optional[Dict[str, Any]]:
        """Exchange an authorisation code for tokens."""
        import aiohttp
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self._config.redirect_uri,
            "client_id": self._config.client_id,
            "client_secret": self._config.client_secret,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self._config.token_url, data=data) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    logger.error("OAuth2 token exchange failed: %s", resp.status)
                    return None
        except Exception as exc:
            logger.error("OAuth2 exchange error: %s", exc)
            return None

    async def get_user_info(self, access_token: str) -> Optional[Dict[str, Any]]:
        """Fetch user information from the provider."""
        import aiohttp
        headers = {"Authorization": f"Bearer {access_token}"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(self._config.userinfo_url, headers=headers) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    return None
        except Exception as exc:
            logger.error("OAuth2 userinfo error: %s", exc)
            return None


# ---------------------------------------------------------------------------
# JWT Token Management
# ---------------------------------------------------------------------------

class JWTTokenManager:
    """Manage JWTs with token blacklisting and refresh."""

    def __init__(self, jwt_manager=None):
        """
        *jwt_manager* should be a :class:`encryption.JWTManager` instance.
        If ``None`` one will be created with a random secret.
        """
        if jwt_manager is None:
            from omega_agent.encryption import JWTManager as _JM, JWTConfig
            jwt_manager = _JM(JWTConfig())
        self._jwt = jwt_manager
        self._blacklist: Set[str] = set()
        self._refresh_tokens: Dict[str, Dict[str, Any]] = {}  # jti -> claims
        self._lock = Lock()

    def create_token_pair(self, user: User) -> Dict[str, str]:
        """Create an access/refresh token pair for *user*."""
        access_payload = {
            "sub": user.user_id,
            "username": user.username,
            "roles": list(user.roles),
        }
        refresh_payload = {
            "sub": user.user_id,
            "jti": secrets.token_hex(16),
        }
        access = self._jwt.create_access_token(access_payload)
        refresh = self._jwt.create_refresh_token(refresh_payload)
        with self._lock:
            self._refresh_tokens[refresh_payload["jti"]] = {
                "user_id": user.user_id,
                "created": time.time(),
            }
        return {"access_token": access, "refresh_token": refresh, "token_type": "bearer"}

    def verify_access_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify an access token.  Returns claims or None."""
        with self._lock:
            if token in self._blacklist:
                return None
        valid, claims = self._jwt.verify_token(token)
        if valid and claims and claims.get("type") == "access":
            return claims
        return None

    def refresh_access_token(self, refresh_token: str, user: User) -> Optional[Dict[str, str]]:
        """Issue a new access token using a refresh token."""
        valid, claims = self._jwt.verify_token(refresh_token)
        if not valid or not claims or claims.get("type") != "refresh":
            return None
        jti = claims.get("jti")
        with self._lock:
            if jti not in self._refresh_tokens:
                return None
        return self.create_token_pair(user)

    def revoke_token(self, token: str) -> None:
        """Blacklist a token."""
        with self._lock:
            self._blacklist.add(token)

    def cleanup(self, max_age: float = 86400 * 7) -> int:
        """Remove expired refresh tokens and old blacklist entries."""
        now = time.time()
        removed = 0
        with self._lock:
            expired = [jti for jti, info in self._refresh_tokens.items() if (now - info["created"]) > max_age]
            for jti in expired:
                del self._refresh_tokens[jti]
                removed += 1
        return removed


# ---------------------------------------------------------------------------
# Session Management
# ---------------------------------------------------------------------------

class SessionManager:
    """Create, validate, and destroy user sessions."""

    def __init__(self, default_ttl: float = 3600.0, max_sessions_per_user: int = 10):
        self._sessions: Dict[str, Session] = {}   # session_id -> Session
        self._user_sessions: Dict[str, Set[str]] = defaultdict(set)  # user_id -> session_ids
        self._default_ttl = default_ttl
        self._max_sessions = max_sessions_per_user
        self._lock = Lock()

    def create_session(self, user_id: str, ip_address: str = "", user_agent: str = "",
                       ttl: Optional[float] = None, metadata: Optional[Dict[str, Any]] = None) -> Session:
        session_id = secrets.token_urlsafe(48)
        session = Session(
            session_id=session_id,
            user_id=user_id,
            ttl=ttl or self._default_ttl,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=metadata or {},
        )
        with self._lock:
            # Enforce max sessions
            user_sids = self._user_sessions[user_id]
            while len(user_sids) >= self._max_sessions:
                oldest = min(user_sids, key=lambda sid: self._sessions[sid].created_at)
                user_sids.discard(oldest)
                self._sessions.pop(oldest, None)
            self._sessions[session_id] = session
            user_sids.add(session_id)
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if session.is_expired:
                self._destroy_session(session)
                return None
            session.touch()
            return session

    def destroy_session(self, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return False
            self._destroy_session(session)
            return True

    def destroy_all_sessions(self, user_id: str) -> int:
        with self._lock:
            sids = list(self._user_sessions.get(user_id, set()))
            for sid in sids:
                session = self._sessions.pop(sid, None)
                if session:
                    self._user_sessions[user_id].discard(sid)
            return len(sids)

    def _destroy_session(self, session: Session) -> None:
        self._sessions.pop(session.session_id, None)
        self._user_sessions[session.user_id].discard(session.session_id)

    def cleanup_expired(self) -> int:
        with self._lock:
            expired = [s for s in self._sessions.values() if s.is_expired]
            for s in expired:
                self._destroy_session(s)
            return len(expired)

    def get_active_sessions(self, user_id: str) -> List[Session]:
        with self._lock:
            return [
                self._sessions[sid]
                for sid in self._user_sessions.get(user_id, set())
                if sid in self._sessions and not self._sessions[sid].is_expired
            ]


# ---------------------------------------------------------------------------
# Authentication Middleware / Decorators
# ---------------------------------------------------------------------------

class AuthManager:
    """
    Central authentication manager.

    Coordinates API key auth, JWTs, sessions, RBAC, and OAuth2.
    """

    def __init__(self):
        self._rbac = RBACManager()
        self._permission_checker = PermissionChecker(self._rbac)
        self._api_key_auth = APIKeyAuth()
        self._session_manager = SessionManager()
        self._jwt_manager = JWTTokenManager()
        self._oauth2_provider: Optional[OAuth2Provider] = None
        self._users: Dict[str, User] = {}
        self._lock = Lock()
        # Set up default roles
        self._setup_default_roles()

    def _setup_default_roles(self):
        self._rbac.create_role("admin", {"read", "write", "delete", "admin", "execute",
                                         "manage_users", "manage_roles", "api_access",
                                         "view_metrics", "manage_config"})
        self._rbac.create_role("user", {"read", "api_access"})
        self._rbac.create_role("viewer", {"read"})
        self._rbac.create_role("operator", {"read", "write", "execute", "api_access"}, parents={"user"})

    # -- User management ---------------------------------------------------

    def register_user(self, username: str, email: str = "", roles: Optional[Set[str]] = None,
                      password: Optional[str] = None) -> User:
        user_id = secrets.token_hex(16)
        user = User(
            user_id=user_id,
            username=username,
            email=email,
            roles=roles or {"user"},
        )
        with self._lock:
            self._users[user_id] = user
        return user

    def get_user(self, user_id: str) -> Optional[User]:
        with self._lock:
            return self._users.get(user_id)

    def update_user(self, user_id: str, **kwargs) -> Optional[User]:
        with self._lock:
            user = self._users.get(user_id)
            if user is None:
                return None
            for key, val in kwargs.items():
                if hasattr(user, key):
                    setattr(user, key, val)
            return user

    # -- API key shortcuts -------------------------------------------------

    def create_api_key(self, user_id: str, **kwargs) -> Tuple[str, APIKey]:
        return self._api_key_auth.create_key(user_id, **kwargs)

    def verify_api_key(self, raw_key: str) -> Optional[User]:
        api_key = self._api_key_auth.verify_key(raw_key)
        if api_key is None:
            return None
        return self.get_user(api_key.user_id)

    # -- Session shortcuts -------------------------------------------------

    def create_session(self, user_id: str, **kwargs) -> Session:
        return self._session_manager.create_session(user_id, **kwargs)

    def get_session(self, session_id: str) -> Optional[Session]:
        return self._session_manager.get_session(session_id)

    # -- JWT shortcuts -----------------------------------------------------

    def create_token_pair(self, user: User) -> Dict[str, str]:
        return self._jwt_manager.create_token_pair(user)

    def verify_access_token(self, token: str) -> Optional[Dict[str, Any]]:
        return self._jwt_manager.verify_access_token(token)

    def refresh_token(self, refresh_token: str, user: User) -> Optional[Dict[str, str]]:
        return self._jwt_manager.refresh_access_token(refresh_token, user)

    # -- OAuth2 ------------------------------------------------------------

    def configure_oauth2(self, config: OAuth2Config) -> None:
        self._oauth2_provider = OAuth2Provider(config)

    @property
    def oauth2(self) -> Optional[OAuth2Provider]:
        return self._oauth2_provider

    # -- Permission check --------------------------------------------------

    def check_permission(self, user: User, permission: str) -> bool:
        return self._permission_checker.check(user, permission)

    # -- Cleanup -----------------------------------------------------------

    def cleanup(self) -> Dict[str, int]:
        return {
            "sessions": self._session_manager.cleanup_expired(),
            "jwt": self._jwt_manager.cleanup(),
        }


def require_auth(auth_manager: AuthManager, permission: Optional[str] = None):
    """
    Decorator that enforces authentication (and optionally a permission) on
    an aiohttp handler.

    Checks ``request["user"]`` which should be set by middleware.
    """
    def decorator(handler):
        @wraps(handler)
        async def wrapper(request, *args, **kwargs):
            from aiohttp import web
            user = request.get("user")
            if user is None:
                return web.json_response({"error": "Authentication required"}, status=401)
            if permission and not auth_manager.check_permission(user, permission):
                return web.json_response({"error": "Insufficient permissions"}, status=403)
            return await handler(request, *args, **kwargs)
        return wrapper
    return decorator


def require_api_key(auth_manager: AuthManager):
    """Decorator that enforces API key authentication on an aiohttp handler."""
    def decorator(handler):
        @wraps(handler)
        async def wrapper(request, *args, **kwargs):
            from aiohttp import web
            api_key = request.headers.get("X-API-Key") or request.query.get("api_key")
            if not api_key:
                return web.json_response({"error": "API key required"}, status=401)
            user = auth_manager.verify_api_key(api_key)
            if user is None:
                return web.json_response({"error": "Invalid API key"}, status=401)
            request["user"] = user
            return await handler(request, *args, **kwargs)
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Default instance
# ---------------------------------------------------------------------------

default_auth_manager = AuthManager()
