"""
Sandbox execution environment for omega-browser-agent.

Provides code sandboxing, resource limits, network isolation,
filesystem isolation, process isolation, and timeout enforcement.
"""

import os
import sys
import ast
import time
import signal
import shutil
import tempfile
import logging
import resource
import subprocess
import multiprocessing
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from pathlib import Path
from contextlib import contextmanager
from threading import Thread, Event

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class ResourceLimits:
    """Resource limits for sandboxed execution."""
    max_memory_mb: int = 256           # max virtual memory (MB)
    max_cpu_seconds: int = 30          # max CPU time (seconds)
    max_wall_time_seconds: int = 60    # max wall-clock time
    max_file_size_mb: int = 50         # max size of any file written
    max_open_files: int = 128          # max open file descriptors
    max_processes: int = 1             # max child processes


@dataclass
class SandboxConfig:
    """Full sandbox configuration."""
    resource_limits: ResourceLimits = field(default_factory=ResourceLimits)
    allowed_modules: Optional[Set[str]] = None
    blocked_modules: Optional[Set[str]] = None
    allowed_syscalls: Optional[Set[str]] = None
    network_access: bool = False
    filesystem_write: bool = True
    allow_imports: bool = True
    allow_subprocess: bool = False
    temp_dir: Optional[str] = None
    env_vars: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.blocked_modules is None:
            self.blocked_modules = {
                "os", "sys", "subprocess", "shutil", "socket", "http",
                "urllib", "ctypes", "importlib", "code", "codeop",
                "compile", "eval", "exec",
            }


# ---------------------------------------------------------------------------
# Code Sanitiser
# ---------------------------------------------------------------------------

class CodeSanitizer:
    """Static analysis of Python source code for dangerous constructs."""

    DANGEROUS_BUILTINS = {
        "eval", "exec", "compile", "__import__", "globals", "locals",
        "getattr", "setattr", "delattr", "vars", "dir", "type",
        "breakpoint", "exit", "quit",
    }

    DANGEROUS_MODULES = {
        "os", "sys", "subprocess", "shutil", "socket", "http",
        "urllib", "ctypes", "importlib", "code", "codeop",
        "multiprocessing", "threading", "signal", "gc", "inspect",
        "pickle", "shelve", "marshal", "importlib",
    }

    DANGEROUS_ATTRIBUTES = {
        "__subclasses__", "__bases__", "__mro__", "__globals__",
        "__code__", "__func__", "__self__", "__class__",
        "__builtins__", "__import__", "__loader__", "__spec__",
    }

    def __init__(self, config: SandboxConfig):
        self._config = config
        self._allowed_modules = config.allowed_modules or set()
        self._blocked_modules = config.blocked_modules or self.DANGEROUS_MODULES

    def analyze(self, code: str) -> Tuple[bool, List[str]]:
        """
        Analyse *code* for safety.

        Returns ``(is_safe, list_of_issues)``.
        """
        issues: List[str] = []
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return False, [f"Syntax error: {exc}"]

        for node in ast.walk(tree):
            # Import checks
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if not self._config.allow_imports:
                    issues.append(f"Line {node.lineno}: imports are disabled")
                    continue
                module = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        module = alias.name.split(".")[0]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    module = node.module.split(".")[0]
                if module:
                    if module in self._blocked_modules and module not in self._allowed_modules:
                        issues.append(f"Line {node.lineno}: blocked module '{module}'")

            # Function call checks
            if isinstance(node, ast.Call):
                func_name = self._get_func_name(node)
                if func_name in self.DANGEROUS_BUILTINS:
                    if func_name not in self._allowed_modules:
                        issues.append(f"Line {node.lineno}: dangerous builtin '{func_name}'")

            # Attribute access checks
            if isinstance(node, ast.Attribute):
                if node.attr in self.DANGEROUS_ATTRIBUTES:
                    issues.append(f"Line {node.lineno}: dangerous attribute access '{node.attr}'")

            # exec/eval via compile
            if isinstance(node, ast.Call) and self._get_func_name(node) == "compile":
                issues.append(f"Line {node.lineno}: compile() is not allowed")

        # Subprocess checks
        if not self._config.allow_subprocess:
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and self._get_func_name(node) in ("system", "popen", "spawn"):
                    issues.append(f"Line {node.lineno}: subprocess execution not allowed")

        return (len(issues) == 0, issues)

    @staticmethod
    def _get_func_name(node: ast.Call) -> str:
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            return node.func.attr
        return ""


# ---------------------------------------------------------------------------
# Sandboxed Executor
# ---------------------------------------------------------------------------

class SandboxExecutor:
    """Execute Python code in a sandboxed subprocess."""

    def __init__(self, config: Optional[SandboxConfig] = None):
        self._config = config or SandboxConfig()
        self._sanitizer = CodeSanitizer(self._config)

    def execute(self, code: str, globals_dict: Optional[Dict[str, Any]] = None,
                timeout: Optional[float] = None) -> Dict[str, Any]:
        """
        Execute *code* in a sandboxed subprocess.

        Returns a dict with keys: ``success``, ``result``, ``error``, ``execution_time``.
        """
        # Static analysis first
        safe, issues = self._sanitizer.analyze(code)
        if not safe:
            return {
                "success": False,
                "result": None,
                "error": f"Code failed safety check: {'; '.join(issues)}",
                "execution_time": 0,
            }

        timeout = timeout or self._config.resource_limits.max_wall_time_seconds
        return self._execute_in_process(code, globals_dict or {}, timeout)

    def _execute_in_process(self, code: str, globals_dict: Dict[str, Any], timeout: float) -> Dict[str, Any]:
        """Run code in a separate process with resource limits."""
        result_queue = multiprocessing.Queue()
        proc = multiprocessing.Process(
            target=self._worker,
            args=(code, globals_dict, self._config, result_queue),
        )
        start = time.monotonic()
        proc.start()
        proc.join(timeout=timeout)
        elapsed = time.monotonic() - start

        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=5)
            if proc.is_alive():
                proc.kill()
            return {
                "success": False,
                "result": None,
                "error": f"Execution timed out after {timeout}s",
                "execution_time": elapsed,
            }

        if not result_queue.empty():
            return result_queue.get()

        return {
            "success": False,
            "result": None,
            "error": "Execution produced no result",
            "execution_time": elapsed,
        }

    @staticmethod
    def _worker(code: str, globals_dict: Dict[str, Any], config: SandboxConfig, result_queue: multiprocessing.Queue):
        """Worker function that runs inside the sandboxed process."""
        start = time.monotonic()
        try:
            # Apply resource limits
            SandboxExecutor._apply_resource_limits(config.resource_limits)

            # Prepare restricted globals
            safe_builtins = SandboxExecutor._build_safe_builtins(config)

            exec_globals = {"__builtins__": safe_builtins}
            exec_globals.update(globals_dict)

            # Execute
            exec_locals: Dict[str, Any] = {}
            exec(code, exec_globals, exec_locals)

            result_queue.put({
                "success": True,
                "result": {k: v for k, v in exec_locals.items() if not k.startswith("_")},
                "error": None,
                "execution_time": time.monotonic() - start,
            })
        except Exception as exc:
            result_queue.put({
                "success": False,
                "result": None,
                "error": f"{type(exc).__name__}: {exc}",
                "execution_time": time.monotonic() - start,
            })

    @staticmethod
    def _apply_resource_limits(limits: ResourceLimits):
        """Set OS-level resource limits on the current process (Unix only)."""
        if sys.platform == "win32":
            return
        try:
            # Memory (virtual)
            mem_bytes = limits.max_memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
            # CPU time
            resource.setrlimit(resource.RLIMIT_CPU, (limits.max_cpu_seconds, limits.max_cpu_seconds))
            # File size
            file_bytes = limits.max_file_size_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (file_bytes, file_bytes))
            # Open files
            resource.setrlimit(resource.RLIMIT_NOFILE, (limits.max_open_files, limits.max_open_files))
            # Processes
            resource.setrlimit(resource.RLIMIT_NPROC, (limits.max_processes, limits.max_processes))
        except (ValueError, OSError) as exc:
            logger.warning("Could not set resource limits: %s", exc)

    @staticmethod
    def _build_safe_builtins(config: SandboxConfig) -> Dict[str, Any]:
        """Build a restricted set of builtins."""
        safe_names = {
            "abs", "all", "any", "bin", "bool", "bytearray", "bytes",
            "chr", "classmethod", "complex", "dict", "divmod", "enumerate",
            "filter", "float", "format", "frozenset", "hash", "hex", "id",
            "int", "isinstance", "issubclass", "iter", "len", "list",
            "map", "max", "min", "next", "object", "oct", "ord", "pow",
            "print", "property", "range", "repr", "reversed", "round",
            "set", "slice", "sorted", "staticmethod", "str", "sum",
            "super", "tuple", "type", "zip",
        }
        import builtins
        safe = {name: getattr(builtins, name) for name in safe_names if hasattr(builtins, name)}
        return safe


# ---------------------------------------------------------------------------
# Network Isolation
# ---------------------------------------------------------------------------

class NetworkIsolation:
    """Restrict network access for sandboxed code."""

    BLOCKED_MODULES = {"socket", "http", "urllib", "requests", "aiohttp", "ssl", "ftplib", "smtplib", "poplib", "imaplib", "xmlrpc"}

    @classmethod
    def create_restricted_socket(cls):
        """Return a no-op socket class."""
        class BlockedSocket:
            def __init__(self, *args, **kwargs):
                raise PermissionError("Network access is disabled in sandbox")
        return BlockedSocket

    @classmethod
    def patch_imports(cls) -> Dict[str, Any]:
        """Return overrides that block network modules."""
        overrides = {}
        for mod_name in cls.BLOCKED_MODULES:
            overrides[mod_name] = None  # will cause ImportError
        return overrides

    @classmethod
    @contextmanager
    def block_network(cls):
        """Context manager that temporarily blocks network module imports."""
        original_import = __builtins__.__import__ if hasattr(__builtins__, "__import__") else __import__
        blocked = cls.BLOCKED_MODULES

        def restricted_import(name, *args, **kwargs):
            base = name.split(".")[0]
            if base in blocked:
                raise ImportError(f"Import of '{name}' is blocked in sandbox")
            return original_import(name, *args, **kwargs)

        if hasattr(__builtins__, "__import__"):
            __builtins__.__import__ = restricted_import
        else:
            import builtins
            builtins.__import__ = restricted_import
        try:
            yield
        finally:
            if hasattr(__builtins__, "__import__"):
                __builtins__.__import__ = original_import
            else:
                import builtins
                builtins.__import__ = original_import


# ---------------------------------------------------------------------------
# Filesystem Isolation
# ---------------------------------------------------------------------------

class FilesystemIsolation:
    """Provide an isolated temporary filesystem for sandboxed execution."""

    def __init__(self, base_dir: Optional[str] = None, max_size_mb: int = 100):
        self._base_dir = base_dir or tempfile.mkdtemp(prefix="omega_sandbox_")
        self._max_size_mb = max_size_mb
        self._created = False

    @property
    def sandbox_dir(self) -> str:
        return self._base_dir

    def setup(self) -> str:
        """Create the sandbox directory structure."""
        os.makedirs(self._base_dir, exist_ok=True)
        os.makedirs(os.path.join(self._base_dir, "tmp"), exist_ok=True)
        os.makedirs(os.path.join(self._base_dir, "work"), exist_ok=True)
        self._created = True
        return self._base_dir

    def cleanup(self) -> None:
        """Remove the sandbox directory."""
        if self._created and os.path.exists(self._base_dir):
            shutil.rmtree(self._base_dir, ignore_errors=True)
            self._created = False

    def get_temp_path(self, filename: str) -> str:
        """Get a path inside the sandbox tmp directory."""
        return os.path.join(self._base_dir, "tmp", filename)

    def get_work_path(self, filename: str) -> str:
        """Get a path inside the sandbox work directory."""
        return os.path.join(self._base_dir, "work", filename)

    def check_size(self) -> int:
        """Return total size of sandbox directory in bytes."""
        total = 0
        for dirpath, _, filenames in os.walk(self._base_dir):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                try:
                    total += os.path.getsize(fp)
                except OSError:
                    pass
        return total

    def is_within_limits(self) -> bool:
        return self.check_size() < (self._max_size_mb * 1024 * 1024)

    @contextmanager
    def isolation_context(self):
        """Context manager that sets up and tears down the sandbox filesystem."""
        self.setup()
        old_cwd = os.getcwd()
        try:
            os.chdir(os.path.join(self._base_dir, "work"))
            yield self._base_dir
        finally:
            os.chdir(old_cwd)
            self.cleanup()


# ---------------------------------------------------------------------------
# Process Isolation
# ---------------------------------------------------------------------------

class ProcessIsolation:
    """Run commands in an isolated subprocess."""

    def __init__(self, resource_limits: Optional[ResourceLimits] = None):
        self._limits = resource_limits or ResourceLimits()

    def run(self, cmd: List[str], cwd: Optional[str] = None, env: Optional[Dict[str, str]] = None,
            timeout: Optional[float] = None) -> Dict[str, Any]:
        """
        Run *cmd* in an isolated subprocess.

        Returns a dict with ``returncode``, ``stdout``, ``stderr``, ``timed_out``.
        """
        timeout = timeout or self._limits.max_wall_time_seconds
        clean_env = self._build_env(env)
        timed_out = False

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
                env=clean_env,
                preexec_fn=self._set_limits if sys.platform != "win32" else None,
            )
            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
                timed_out = True

            return {
                "returncode": proc.returncode,
                "stdout": stdout.decode("utf-8", errors="replace"),
                "stderr": stderr.decode("utf-8", errors="replace"),
                "timed_out": timed_out,
            }
        except Exception as exc:
            return {
                "returncode": -1,
                "stdout": "",
                "stderr": str(exc),
                "timed_out": False,
            }

    def _set_limits(self):
        """Set resource limits in the child process (Unix only)."""
        try:
            mem = self._limits.max_memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_CPU, (self._limits.max_cpu_seconds, self._limits.max_cpu_seconds))
            fsize = self._limits.max_file_size_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
            resource.setrlimit(resource.RLIMIT_NOFILE, (self._limits.max_open_files, self._limits.max_open_files))
            resource.setrlimit(resource.RLIMIT_NPROC, (self._limits.max_processes, self._limits.max_processes))
        except (ValueError, OSError):
            pass

    def _build_env(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Build a minimal environment."""
        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "LANG": "en_US.UTF-8",
            "HOME": tempfile.gettempdir(),
        }
        if extra:
            env.update(extra)
        return env


# ---------------------------------------------------------------------------
# Timeout Enforcement
# ---------------------------------------------------------------------------

class TimeoutEnforcer:
    """Enforce execution timeouts using threads or signals."""

    def __init__(self, timeout: float):
        self._timeout = timeout
        self._timer: Optional[Thread] = None
        self._expired = Event()

    @property
    def expired(self) -> bool:
        return self._expired.is_set()

    def start(self) -> None:
        self._timer = Thread(target=self._wait, daemon=True)
        self._timer.start()

    def _wait(self) -> None:
        self._expired.wait(timeout=self._timeout)
        if not self._expired.is_set():
            self._expired.set()
            logger.warning("Execution timed out after %.1fs", self._timeout)

    def cancel(self) -> None:
        self._expired.set()

    @contextmanager
    def enforce(self):
        """Context manager that enforces a timeout."""
        self.start()
        try:
            yield self
        finally:
            self.cancel()

    @staticmethod
    @contextmanager
    def signal_timeout(seconds: float):
        """Unix-only signal-based timeout context manager."""
        def handler(signum, frame):
            raise TimeoutError(f"Execution timed out after {seconds}s")

        old_handler = signal.signal(signal.SIGALRM, handler)
        signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)


# ---------------------------------------------------------------------------
# Full Sandbox Environment
# ---------------------------------------------------------------------------

class SandboxEnvironment:
    """
    High-level sandbox that composes all isolation mechanisms.

    Usage::

        sandbox = SandboxEnvironment(config)
        result = sandbox.run(code_string)
    """

    def __init__(self, config: Optional[SandboxConfig] = None):
        self._config = config or SandboxConfig()
        self._executor = SandboxExecutor(self._config)
        self._fs = FilesystemIsolation(max_size_mb=self._config.resource_limits.max_file_size_mb)
        self._process_isolation = ProcessIsolation(self._config.resource_limits)
        self._timeout = TimeoutEnforcer(self._config.resource_limits.max_wall_time_seconds)

    @property
    def config(self) -> SandboxConfig:
        return self._config

    @property
    def filesystem(self) -> FilesystemIsolation:
        return self._fs

    def run(self, code: str, **kwargs) -> Dict[str, Any]:
        """Execute *code* inside the sandbox and return the result dict."""
        with self._fs.isolation_context() as sandbox_dir:
            with self._timeout.enforce():
                result = self._executor.execute(code, globals_dict=kwargs, timeout=None)
        result["sandbox_dir"] = sandbox_dir
        return result

    def run_command(self, cmd: List[str], **kwargs) -> Dict[str, Any]:
        """Run a shell command inside the sandbox."""
        with self._fs.isolation_context() as sandbox_dir:
            result = self._process_isolation.run(cmd, cwd=sandbox_dir, **kwargs)
        result["sandbox_dir"] = sandbox_dir
        return result

    def cleanup(self) -> None:
        self._fs.cleanup()


# ---------------------------------------------------------------------------
# Predefined Sandbox Profiles
# ---------------------------------------------------------------------------

class SandboxProfiles:
    """Predefined sandbox configuration profiles."""

    @staticmethod
    def minimal() -> SandboxConfig:
        """Minimal sandbox -- no imports, no network, strict limits."""
        return SandboxConfig(
            resource_limits=ResourceLimits(max_memory_mb=64, max_cpu_seconds=5, max_wall_time_seconds=10),
            allow_imports=False,
            network_access=False,
            allow_subprocess=False,
        )

    @staticmethod
    def standard() -> SandboxConfig:
        """Standard sandbox -- limited imports, no network."""
        return SandboxConfig(
            resource_limits=ResourceLimits(max_memory_mb=256, max_cpu_seconds=30, max_wall_time_seconds=60),
            allowed_modules={"math", "json", "datetime", "collections", "itertools", "functools", "re", "string"},
            network_access=False,
            allow_subprocess=False,
        )

    @staticmethod
    def permissive() -> SandboxConfig:
        """Permissive sandbox -- most imports allowed, network blocked."""
        return SandboxConfig(
            resource_limits=ResourceLimits(max_memory_mb=512, max_cpu_seconds=60, max_wall_time_seconds=120),
            blocked_modules={"os", "sys", "subprocess", "shutil", "socket"},
            network_access=False,
            allow_subprocess=False,
        )

    @staticmethod
    def testing() -> SandboxConfig:
        """Testing sandbox -- relaxed limits for test execution."""
        return SandboxConfig(
            resource_limits=ResourceLimits(max_memory_mb=1024, max_cpu_seconds=120, max_wall_time_seconds=300),
            blocked_modules={"subprocess"},
            network_access=True,
            allow_subprocess=False,
        )


# ---------------------------------------------------------------------------
# Default instance
# ---------------------------------------------------------------------------

default_sandbox = SandboxEnvironment()
