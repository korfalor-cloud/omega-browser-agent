"""
Omega Browser Agent - Configuration System

Supports YAML/JSON config files, environment variable overrides,
default values, config validation, and nested config access.
"""

import json
import logging
import os
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Type, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

DEFAULT_CONFIG: Dict[str, Any] = {
    "agent": {
        "name": "omega-browser-agent",
        "version": "0.2.0",
        "headless": False,
        "timeout": 30,
        "max_retries": 3,
        "retry_delay": 1.0,
        "stealth_mode": True,
        "user_agent_rotation": True,
    },
    "browser": {
        "engine": "chromium",
        "viewport": {"width": 1920, "height": 1080},
        "locale": "en-US",
        "timezone": "America/New_York",
        "geolocation": {"latitude": 40.7128, "longitude": -74.0060},
        "proxy": {
            "enabled": False,
            "server": "",
            "username": "",
            "password": "",
            "rotation_interval": 300,
        },
        "downloads": {
            "directory": ".omega_downloads",
            "max_size_mb": 100,
            "allowed_extensions": [".pdf", ".csv", ".xlsx", ".json", ".txt"],
        },
    },
    "ai": {
        "provider": "openai",
        "model": "gpt-4",
        "api_key": "",
        "max_tokens": 4096,
        "temperature": 0.1,
        "fallback_provider": "anthropic",
        "fallback_model": "claude-3-sonnet-20240229",
        "vision": {
            "enabled": True,
            "screenshot_quality": 80,
            "max_screenshot_width": 1920,
        },
    },
    "captcha": {
        "enabled": True,
        "auto_solve": True,
        "max_attempts": 5,
        "services": {
            "anti_captcha": {"api_key": "", "enabled": False},
            "twocaptcha": {"api_key": "", "enabled": False},
            "capsolver": {"api_key": "", "enabled": False},
        },
    },
    "memory": {
        "enabled": True,
        "backend": "sqlite",
        "path": ".omega_sessions/memory.db",
        "max_entries": 100000,
        "prune_interval": 3600,
        "confidence_threshold": 0.7,
    },
    "monitoring": {
        "enabled": True,
        "log_level": "INFO",
        "log_file": "omega_agent.log",
        "log_max_bytes": 10_485_760,  # 10 MB
        "log_backup_count": 5,
        "metrics_enabled": True,
        "metrics_port": 9090,
        "metrics_export_interval": 60,
        "video_recording": False,
        "screenshots_on_error": True,
    },
    "network": {
        "request_timeout": 30,
        "max_concurrent_requests": 5,
        "rate_limit": {"requests_per_second": 10, "burst": 20},
        "retry": {"max_attempts": 3, "backoff_factor": 1.5, "max_backoff": 60},
    },
    "human_behavior": {
        "enabled": True,
        "typing_speed": {"min_wpm": 40, "max_wpm": 80},
        "mouse_speed": {"min_pixels_per_sec": 200, "max_pixels_per_sec": 600},
        "scroll_speed": {"min_pixels": 100, "max_pixels": 400},
        "idle_detection": {"enabled": True, "timeout": 120},
        "tab_switching": {"enabled": True, "probability": 0.05},
    },
    "security": {
        "encrypt_credentials": True,
        "credential_store": ".omega_sessions/credentials.enc",
        "session_token_ttl": 86400,
        "allowed_domains": [],
        "blocked_domains": [],
    },
    "integrations": {
        "slack": {"webhook_url": "", "enabled": False},
        "email": {
            "smtp_host": "",
            "smtp_port": 587,
            "username": "",
            "password": "",
            "enabled": False,
        },
        "database": {"url": "", "enabled": False},
    },
    "error_tracking": {
        "enabled": False,
        "sentry_dsn": "",
        "environment": "development",
        "sample_rate": 1.0,
        "traces_sample_rate": 0.1,
        "breadcrumbs_enabled": True,
        "max_breadcrumbs": 50,
    },
}

# Environment variable prefix
ENV_PREFIX = "OMEGA_"

# ---------------------------------------------------------------------------
# Validation rules
# ---------------------------------------------------------------------------


class ValidationError(Exception):
    """Raised when configuration validation fails."""

    def __init__(self, errors: List[str]):
        self.errors = errors
        super().__init__(f"Configuration validation failed: {'; '.join(errors)}")


class ConfigValidator:
    """Validates configuration values against defined rules."""

    def __init__(self):
        self._rules: Dict[str, List[Callable[[Any], bool]]] = {}
        self._descriptions: Dict[str, str] = {}

    def add_rule(
        self, path: str, check: Callable[[Any], bool], description: str
    ) -> None:
        """Add a validation rule for a config path."""
        if path not in self._rules:
            self._rules[path] = []
            self._descriptions[path] = description
        self._rules[path].append(check)

    def validate(self, config: Dict[str, Any]) -> List[str]:
        """Validate config and return list of error messages."""
        errors: List[str] = []
        for path, checks in self._rules.items():
            value = _get_nested(config, path)
            for check in checks:
                try:
                    if not check(value):
                        errors.append(
                            f"Validation failed for '{path}': {self._descriptions[path]} (got {value!r})"
                        )
                except Exception as e:
                    errors.append(
                        f"Validation error for '{path}': {self._descriptions[path]} ({e})"
                    )
        return errors


def _build_default_validator() -> ConfigValidator:
    """Build the default set of validation rules."""
    v = ConfigValidator()

    # Agent
    v.add_rule(
        "agent.timeout",
        lambda x: isinstance(x, (int, float)) and x > 0,
        "timeout must be a positive number",
    )
    v.add_rule(
        "agent.max_retries",
        lambda x: isinstance(x, int) and 0 <= x <= 100,
        "max_retries must be an integer between 0 and 100",
    )
    v.add_rule(
        "agent.retry_delay",
        lambda x: isinstance(x, (int, float)) and x >= 0,
        "retry_delay must be non-negative",
    )

    # Browser viewport
    v.add_rule(
        "browser.viewport.width",
        lambda x: isinstance(x, int) and x > 0,
        "viewport width must be a positive integer",
    )
    v.add_rule(
        "browser.viewport.height",
        lambda x: isinstance(x, int) and x > 0,
        "viewport height must be a positive integer",
    )

    # AI
    v.add_rule(
        "ai.temperature",
        lambda x: isinstance(x, (int, float)) and 0 <= x <= 2,
        "temperature must be between 0 and 2",
    )
    v.add_rule(
        "ai.max_tokens",
        lambda x: isinstance(x, int) and x > 0,
        "max_tokens must be a positive integer",
    )

    # Captcha
    v.add_rule(
        "captcha.max_attempts",
        lambda x: isinstance(x, int) and x > 0,
        "max_attempts must be a positive integer",
    )

    # Monitoring
    v.add_rule(
        "monitoring.log_level",
        lambda x: isinstance(x, str) and x.upper()
        in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        "log_level must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL",
    )
    v.add_rule(
        "monitoring.metrics_port",
        lambda x: isinstance(x, int) and 1 <= x <= 65535,
        "metrics_port must be a valid port number",
    )

    # Network
    v.add_rule(
        "network.request_timeout",
        lambda x: isinstance(x, (int, float)) and x > 0,
        "request_timeout must be a positive number",
    )
    v.add_rule(
        "network.rate_limit.requests_per_second",
        lambda x: isinstance(x, (int, float)) and x > 0,
        "requests_per_second must be positive",
    )

    return v


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deep_merge(base: Dict, override: Dict) -> Dict:
    """Recursively merge *override* into *base*, returning a new dict."""
    result = deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _get_nested(data: Dict[str, Any], path: str, default: Any = None) -> Any:
    """Retrieve a nested value using dot-notation path."""
    keys = path.split(".")
    current = data
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current


def _set_nested(data: Dict[str, Any], path: str, value: Any) -> None:
    """Set a nested value using dot-notation path."""
    keys = path.split(".")
    current = data
    for key in keys[:-1]:
        if key not in current or not isinstance(current[key], dict):
            current[key] = {}
        current = current[key]
    current[keys[-1]] = value


_ENV_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")


def _env_key_to_path(env_key: str) -> Optional[str]:
    """Convert an environment variable key to a config path.

    ``OMEGA_AGENT_TIMEOUT`` -> ``agent.timeout``
    ``OMEGA_BROWSER__VIEWPORT__WIDTH`` -> ``browser.viewport.width``
    """
    if not env_key.startswith(ENV_PREFIX):
        return None
    rest = env_key[len(ENV_PREFIX) :]

    # Double-underscore separates nested levels; single underscore is part of
    # the key name within a level.
    parts = rest.split("__")
    path = ".".join(p.lower() for p in parts)
    return path


def _load_env_overrides() -> Dict[str, Any]:
    """Build a nested dict of overrides from environment variables."""
    overrides: Dict[str, Any] = {}
    for key, value in os.environ.items():
        path = _env_key_to_path(key)
        if path is None:
            continue
        # Try to interpret as JSON first (handles booleans, numbers, lists)
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            parsed = value
        _set_nested(overrides, path, parsed)
    return overrides


def _load_file(path: Union[str, Path]) -> Dict[str, Any]:
    """Load a YAML or JSON config file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()

    if suffix in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore

            data = yaml.safe_load(text)
        except ImportError:
            raise ImportError(
                "PyYAML is required to load YAML config files. "
                "Install it with: pip install pyyaml"
            )
    elif suffix == ".json":
        data = json.loads(text)
    else:
        # Try JSON first, then YAML
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            try:
                import yaml  # type: ignore

                data = yaml.safe_load(text)
            except ImportError:
                raise ValueError(
                    f"Cannot determine format of {path}. "
                    "Install PyYAML for YAML support or use a .json extension."
                )

    if not isinstance(data, dict):
        raise ValueError(f"Config file must contain a mapping, got {type(data).__name__}")
    return data


# ---------------------------------------------------------------------------
# Main configuration class
# ---------------------------------------------------------------------------


class OmegaConfig:
    """Central configuration object for the Omega Browser Agent.

    Resolution order (last wins):
    1. Built-in defaults
    2. Config file (YAML / JSON)
    3. Environment variables (prefix ``OMEGA_``)
    4. Programmatic overrides
    """

    def __init__(
        self,
        config_file: Optional[Union[str, Path]] = None,
        overrides: Optional[Dict[str, Any]] = None,
        env_overrides: bool = True,
        validate: bool = True,
        defaults: Optional[Dict[str, Any]] = None,
    ):
        self._defaults = deepcopy(defaults if defaults is not None else DEFAULT_CONFIG)
        self._file_data: Dict[str, Any] = {}
        self._env_data: Dict[str, Any] = {}
        self._overrides: Dict[str, Any] = {}
        self._watchers: List[Callable[["OmegaConfig"], None]] = []

        # 1. Load config file
        if config_file is not None:
            logger.info("Loading config from %s", config_file)
            self._file_data = _load_file(config_file)

        # 2. Environment overrides
        if env_overrides:
            self._env_data = _load_env_overrides()
            if self._env_data:
                logger.debug("Loaded env overrides: %s", list(self._env_data.keys()))

        # 3. Programmatic overrides
        if overrides:
            self._overrides = deepcopy(overrides)

        # Merge layers
        self._data = deepcopy(self._defaults)
        self._data = _deep_merge(self._data, self._file_data)
        self._data = _deep_merge(self._data, self._env_data)
        self._data = _deep_merge(self._data, self._overrides)

        # Validate
        if validate:
            errors = self.validate()
            if errors:
                raise ValidationError(errors)

    # ---- Access ----

    def get(self, path: str, default: Any = None) -> Any:
        """Get a config value by dot-notation path."""
        return _get_nested(self._data, path, default)

    def set(self, path: str, value: Any) -> None:
        """Set a config value (programmatic override) and notify watchers."""
        _set_nested(self._overrides, path, value)
        _set_nested(self._data, path, value)
        self._notify_watchers()

    def __getitem__(self, path: str) -> Any:
        """Allow dict-style access: config['agent.timeout']."""
        value = self.get(path)
        if value is None:
            raise KeyError(path)
        return value

    def __contains__(self, path: str) -> bool:
        return self.get(path) is not None

    def to_dict(self) -> Dict[str, Any]:
        """Return a deep copy of the entire configuration."""
        return deepcopy(self._data)

    def get_section(self, section: str) -> Dict[str, Any]:
        """Return an entire top-level section as a dict."""
        value = self.get(section)
        if not isinstance(value, dict):
            raise KeyError(f"Section '{section}' not found or not a mapping")
        return deepcopy(value)

    # ---- Validation ----

    def validate(self, validator: Optional[ConfigValidator] = None) -> List[str]:
        """Run validation rules.  Returns list of error messages (empty = OK)."""
        v = validator or _build_default_validator()
        return v.validate(self._data)

    # ---- Watchers ----

    def watch(self, callback: Callable[["OmegaConfig"], None]) -> Callable[[], None]:
        """Register a callback invoked when config changes. Returns an unsubscribe fn."""
        self._watchers.append(callback)

        def _unsubscribe():
            self._watchers.remove(callback)

        return _unsubscribe

    def _notify_watchers(self) -> None:
        for cb in self._watchers:
            try:
                cb(self)
            except Exception:
                logger.exception("Config watcher raised an exception")

    # ---- Serialization ----

    def save(self, path: Union[str, Path], fmt: str = "json") -> None:
        """Persist the current merged config to disk."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if fmt == "json":
            path.write_text(json.dumps(self._data, indent=2, default=str), encoding="utf-8")
        elif fmt in ("yaml", "yml"):
            try:
                import yaml  # type: ignore

                path.write_text(yaml.dump(self._data, default_flow_style=False), encoding="utf-8")
            except ImportError:
                raise ImportError("PyYAML is required to save YAML config.")
        else:
            raise ValueError(f"Unsupported format: {fmt}")

        logger.info("Config saved to %s", path)

    # ---- Reload ----

    def reload(self, config_file: Optional[Union[str, Path]] = None) -> None:
        """Reload configuration from file and environment."""
        if config_file is not None:
            self._file_data = _load_file(config_file)
        self._env_data = _load_env_overrides()

        self._data = deepcopy(self._defaults)
        self._data = _deep_merge(self._data, self._file_data)
        self._data = _deep_merge(self._data, self._env_data)
        self._data = _deep_merge(self._data, self._overrides)

        errors = self.validate()
        if errors:
            logger.warning("Reloaded config has validation errors: %s", errors)

        self._notify_watchers()
        logger.info("Configuration reloaded")

    # ---- Repr ----

    def __repr__(self) -> str:
        sources = ["defaults"]
        if self._file_data:
            sources.append("file")
        if self._env_data:
            sources.append("env")
        if self._overrides:
            sources.append("overrides")
        return f"<OmegaConfig sources={'+'.join(sources)}>"


# ---------------------------------------------------------------------------
# Convenience factory
# ---------------------------------------------------------------------------


def load_config(
    config_file: Optional[Union[str, Path]] = None,
    search_paths: Optional[List[Union[str, Path]]] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> OmegaConfig:
    """Load configuration, auto-discovering config files if *config_file* is ``None``.

    Search order (first match wins):
    1. ``OMEGA_CONFIG_FILE`` environment variable
    2. Explicit *config_file* argument
    3. Paths in *search_paths* (defaults to CWD, then home directory)
    """
    if config_file is None:
        config_file = os.environ.get("OMEGA_CONFIG_FILE")

    if config_file is None:
        search = search_paths or [Path.cwd(), Path.home()]
        candidates = ["omega_agent.yaml", "omega_agent.yml", "omega_agent.json"]
        for directory in search:
            for name in candidates:
                p = Path(directory) / name
                if p.exists():
                    config_file = str(p)
                    logger.info("Auto-discovered config at %s", p)
                    break
            if config_file:
                break

    return OmegaConfig(config_file=config_file, overrides=overrides)
