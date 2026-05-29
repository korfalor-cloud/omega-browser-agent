"""
Pytest configuration and shared fixtures for omega-browser-agent tests.

Provides browser, page, mock, async, session, and cleanup fixtures used
across the entire test suite.
"""

import asyncio
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, Generator, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

# ---------------------------------------------------------------------------
# Import project modules
# ---------------------------------------------------------------------------
from omega_agent.browser_core import (
    BrowserCore,
    BrowserFingerprint,
    DownloadManager,
    MobileEmulator,
    NetworkThrottler,
    ProxyManager,
    SessionManager,
    StealthManager,
    TabManager,
)
from omega_agent.ai_engine import (
    AIEngine,
    AIModel,
    AnthropicModel,
    ChainOfThought,
    ConfidenceScorer,
    ContextManager,
    ErrorRecovery,
    FewShotLearner,
    GoalDecomposer,
    ModelManager,
    MultiAgentCoordinator,
    OpenAIModel,
    PageState,
    ProgressTracker,
    RiskAssessor,
    SuccessPredictor,
    Task,
    TaskDelegator,
    TaskStep,
    TaskStatus,
    VisualUnderstanding,
)
from omega_agent.workflow_engine import (
    CallbackManager,
    ConditionalEngine,
    LoopEngine,
    TemplateManager,
    TimeoutHandler,
    VariableManager,
    WebhookManager,
    Workflow,
    WorkflowEngine,
    WorkflowQueue,
    WorkflowRecorder,
    WorkflowStatus,
    WorkflowStep,
)
from omega_agent.config import OmegaConfig, DEFAULT_CONFIG, ValidationError
from omega_agent.session_pool import BrowserSession, DefaultSessionFactory, SessionPool, SessionState
from omega_agent.connection_pool import ConnectionPool, PooledConnection, ConnState
from omega_agent.cache import LRUCache, MultiLevelCache, CacheEntry


# ===========================================================================
# Event loop fixture (module-scoped for performance)
# ===========================================================================

@pytest.fixture(scope="session")
def event_loop():
    """Create a single event loop for the entire test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ===========================================================================
# Temporary directory fixtures
# ===========================================================================

@pytest.fixture
def tmp_dir(tmp_path: Path) -> Path:
    """Provide a temporary directory and clean up after the test."""
    yield tmp_path
    if tmp_path.exists():
        shutil.rmtree(tmp_path, ignore_errors=True)


@pytest.fixture
def session_dir(tmp_path: Path) -> Path:
    """Provide a temporary session directory."""
    d = tmp_path / "sessions"
    d.mkdir()
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def template_dir(tmp_path: Path) -> Path:
    """Provide a temporary template directory."""
    d = tmp_path / "templates"
    d.mkdir()
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def workflow_dir(tmp_path: Path) -> Path:
    """Provide a temporary workflow storage directory."""
    d = tmp_path / "workflows"
    d.mkdir()
    yield d
    shutil.rmtree(d, ignore_errors=True)


# ===========================================================================
# Browser fingerprint fixtures
# ===========================================================================

@pytest.fixture
def chrome_fingerprint() -> Dict[str, Any]:
    """Generate a Chrome browser fingerprint."""
    return BrowserFingerprint.generate("chrome")


@pytest.fixture
def firefox_fingerprint() -> Dict[str, Any]:
    """Generate a Firefox browser fingerprint."""
    return BrowserFingerprint.generate("firefox")


@pytest.fixture
def safari_fingerprint() -> Dict[str, Any]:
    """Generate a Safari browser fingerprint."""
    return BrowserFingerprint.generate("safari")


@pytest.fixture(params=["chrome", "firefox", "safari", "edge"])
def browser_type(request) -> str:
    """Parametrized fixture for all browser types."""
    return request.param


@pytest.fixture
def fingerprint_for_type(browser_type: str) -> Dict[str, Any]:
    """Generate a fingerprint for the parametrized browser type."""
    return BrowserFingerprint.generate(browser_type)


# ===========================================================================
# Proxy fixtures
# ===========================================================================

@pytest.fixture
def proxy_manager() -> ProxyManager:
    """Provide a fresh ProxyManager."""
    return ProxyManager()


@pytest.fixture
def populated_proxy_manager() -> ProxyManager:
    """Provide a ProxyManager pre-loaded with proxies."""
    pm = ProxyManager()
    pm.add_proxy("http://proxy1.example.com:8080", "user1", "pass1")
    pm.add_proxy("http://proxy2.example.com:8080", "user2", "pass2")
    pm.add_proxy("socks5://proxy3.example.com:1080", proxy_type="socks5")
    return pm


# ===========================================================================
# Session manager fixtures
# ===========================================================================

@pytest.fixture
def session_manager(session_dir: Path) -> SessionManager:
    """Provide a SessionManager using a temporary directory."""
    return SessionManager(str(session_dir))


# ===========================================================================
# Mock browser / context / page fixtures
# ===========================================================================

@pytest.fixture
def mock_page() -> MagicMock:
    """Provide a mock Playwright Page."""
    page = MagicMock()
    page.goto = AsyncMock(return_value=None)
    page.close = AsyncMock(return_value=None)
    page.evaluate = AsyncMock(return_value={})
    page.screenshot = AsyncMock(return_value=b"\x89PNG")
    page.url = "https://example.com"
    page.title = AsyncMock(return_value="Example")
    page.bring_to_front = AsyncMock(return_value=None)
    page.add_style_tag = AsyncMock(return_value=None)
    page.add_script_tag = AsyncMock(return_value=None)
    page.route = AsyncMock(return_value=None)
    page.on = MagicMock()
    page.pdf = AsyncMock(return_value=b"%PDF")
    return page


@pytest.fixture
def mock_context(mock_page: MagicMock) -> MagicMock:
    """Provide a mock Playwright BrowserContext."""
    ctx = MagicMock()
    ctx.new_page = AsyncMock(return_value=mock_page)
    ctx.close = AsyncMock(return_value=None)
    ctx.cookies = AsyncMock(return_value=[])
    ctx.add_cookies = AsyncMock(return_value=None)
    ctx.clear_cookies = AsyncMock(return_value=None)
    ctx.storage_state = AsyncMock(return_value={"cookies": [], "origins": []})
    ctx.add_init_script = AsyncMock(return_value=None)
    ctx.set_geolocation = AsyncMock(return_value=None)
    ctx.grant_permissions = AsyncMock(return_value=None)
    ctx.clear_permissions = AsyncMock(return_value=None)
    ctx.pages = [mock_page]
    return ctx


@pytest.fixture
def mock_browser(mock_context: MagicMock) -> MagicMock:
    """Provide a mock Playwright Browser."""
    browser = MagicMock()
    browser.new_context = AsyncMock(return_value=mock_context)
    browser.close = AsyncMock(return_value=None)
    browser.is_connected = MagicMock(return_value=True)
    return browser


@pytest.fixture
def mock_playwright(mock_browser: MagicMock) -> MagicMock:
    """Provide a mock Playwright instance."""
    pw = MagicMock()
    pw.chromium = MagicMock()
    pw.chromium.launch = AsyncMock(return_value=mock_browser)
    pw.firefox = MagicMock()
    pw.firefox.launch = AsyncMock(return_value=mock_browser)
    pw.webkit = MagicMock()
    pw.webkit.launch = AsyncMock(return_value=mock_browser)
    pw.stop = AsyncMock(return_value=None)
    return pw


# ===========================================================================
# BrowserCore fixture (mocked, no real browser)
# ===========================================================================

@pytest_asyncio.fixture
async def browser_core(mock_playwright, mock_browser, mock_context, mock_page, tmp_path):
    """Provide a BrowserCore with mocked Playwright (no real browser)."""
    with patch("omega_agent.browser_core.async_playwright", return_value=mock_playwright):
        core = BrowserCore(config={
            "browser": "chrome",
            "headless": True,
        })
        await core.initialize()
        yield core
        await core.close()


# ===========================================================================
# AI Model fixtures
# ===========================================================================

class FakeModel(AIModel):
    """Deterministic fake AI model for testing."""

    def __init__(self, response: str = '{"action": "click", "params": {}, "description": "test"}'):
        self._response = response
        self.call_log: List[str] = []

    async def generate(self, prompt: str, **kwargs) -> str:
        self.call_log.append(prompt)
        return self._response

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        self.call_log.append(prompt)
        return self._response


@pytest.fixture
def fake_model() -> FakeModel:
    """Provide a deterministic fake AI model."""
    return FakeModel()


@pytest.fixture
def model_manager(fake_model: FakeModel) -> ModelManager:
    """Provide a ModelManager with the fake model registered."""
    mm = ModelManager()
    mm.add_model("fake", fake_model, is_primary=True)
    return mm


# ===========================================================================
# PageState fixture
# ===========================================================================

@pytest.fixture
def sample_page_state() -> PageState:
    """Provide a sample PageState for testing."""
    return PageState(
        url="https://example.com/login",
        title="Example - Login",
        content="<html><body><h1>Login</h1></body></html>",
        interactive_elements=[
            {"selector": "#email", "type": "input", "text": "Email"},
            {"selector": "#password", "type": "input", "text": "Password"},
            {"selector": "#submit", "type": "button", "text": "Submit"},
            {"selector": ".forgot-password", "type": "link", "text": "Forgot password?"},
        ],
        headings=[{"level": "1", "text": "Login"}],
        links=[{"text": "Forgot password?", "href": "/forgot"}],
        forms=[{"id": "login-form", "action": "/auth", "method": "POST"}],
        accessibility_tree={"role": "document", "children": []},
    )


@pytest.fixture
def banking_page_state() -> PageState:
    """Provide a PageState representing a banking site (high risk)."""
    return PageState(
        url="https://bank.example.com/transfer",
        title="Bank - Transfer Funds",
        content="<html><body><h1>Transfer</h1></body></html>",
        interactive_elements=[
            {"selector": "#amount", "type": "input", "text": "Amount"},
            {"selector": "#recipient", "type": "input", "text": "Recipient"},
            {"selector": "#submit", "type": "button", "text": "Submit Transfer"},
        ],
        headings=[{"level": "1", "text": "Transfer Funds"}],
        links=[],
        forms=[{"id": "transfer-form", "action": "/api/transfer", "method": "POST"}],
        accessibility_tree={"role": "document", "children": []},
    )


# ===========================================================================
# Task / TaskStep fixtures
# ===========================================================================

@pytest.fixture
def sample_task_step() -> TaskStep:
    """Provide a sample TaskStep."""
    return TaskStep(
        id="step_1",
        action="click",
        params={"selector": "#submit"},
        description="Click the submit button",
        priority=1,
        confidence=0.8,
        risk=0.2,
    )


@pytest.fixture
def sample_task(sample_task_step: TaskStep) -> Task:
    """Provide a sample Task with one step."""
    return Task(
        id="task_1",
        description="Complete login form",
        steps=[sample_task_step],
        goal="Log in to the application",
    )


# ===========================================================================
# AI Engine fixture
# ===========================================================================

@pytest_asyncio.fixture
async def ai_engine(model_manager: ModelManager) -> AIEngine:
    """Provide an AIEngine with a fake model manager."""
    engine = AIEngine()
    engine.model_manager = model_manager
    engine.goal_decomposer = GoalDecomposer(model_manager)
    engine.error_recovery = ErrorRecovery(model_manager)
    engine.visual_understanding = VisualUnderstanding(model_manager)
    engine.chain_of_thought = ChainOfThought(model_manager)
    engine.few_shot_learner = FewShotLearner(model_manager)
    return engine


# ===========================================================================
# Workflow fixtures
# ===========================================================================

@pytest.fixture
def conditional_engine() -> ConditionalEngine:
    """Provide a fresh ConditionalEngine."""
    return ConditionalEngine()


@pytest.fixture
def variable_manager() -> VariableManager:
    """Provide a fresh VariableManager."""
    return VariableManager()


@pytest.fixture
def template_manager(template_dir: Path) -> TemplateManager:
    """Provide a TemplateManager using a temporary directory."""
    return TemplateManager(str(template_dir))


@pytest.fixture
def workflow_queue() -> WorkflowQueue:
    """Provide a fresh WorkflowQueue."""
    return WorkflowQueue(max_concurrent=3)


@pytest.fixture
def workflow_recorder() -> WorkflowRecorder:
    """Provide a fresh WorkflowRecorder."""
    return WorkflowRecorder()


@pytest_asyncio.fixture
async def workflow_engine(workflow_dir: Path) -> AsyncGenerator[WorkflowEngine, None]:
    """Provide a WorkflowEngine using a temporary directory."""
    engine = WorkflowEngine(str(workflow_dir))
    yield engine


@pytest.fixture
def sample_workflow() -> Workflow:
    """Provide a simple sample Workflow."""
    return Workflow(
        id="wf_test_1",
        name="Test Workflow",
        description="A test workflow",
        steps=[
            WorkflowStep(id="s1", action="navigate", params={"url": "https://example.com"}),
            WorkflowStep(id="s2", action="click", params={"selector": "#button"}),
            WorkflowStep(id="s3", action="extract", params={"selector": ".result"}),
        ],
        variables={"base_url": "https://example.com"},
    )


@pytest.fixture
def conditional_workflow() -> Workflow:
    """Provide a workflow with conditional steps."""
    return Workflow(
        id="wf_cond_1",
        name="Conditional Workflow",
        description="Workflow with conditions",
        steps=[
            WorkflowStep(id="s1", action="check", params={}),
            WorkflowStep(
                id="s2",
                action="branch_a",
                params={},
                condition="status == 'ready'",
            ),
            WorkflowStep(
                id="s3",
                action="branch_b",
                params={},
                condition="status != 'ready'",
            ),
        ],
        variables={"status": "ready"},
    )


# ===========================================================================
# Session pool fixtures
# ===========================================================================

@pytest.fixture
def default_session_factory() -> DefaultSessionFactory:
    """Provide a DefaultSessionFactory."""
    return DefaultSessionFactory()


@pytest_asyncio.fixture
async def session_pool(default_session_factory) -> AsyncGenerator[SessionPool, None]:
    """Provide a started SessionPool with default factory."""
    pool = SessionPool(
        factory=default_session_factory,
        min_size=2,
        max_size=5,
        warm_up=False,
        health_check_interval=600,  # long interval to avoid interference
    )
    await pool.start()
    yield pool
    await pool.stop(close_all=True)


# ===========================================================================
# Cache fixtures
# ===========================================================================

@pytest.fixture
def lru_cache() -> LRUCache:
    """Provide a fresh LRU cache."""
    return LRUCache(max_size=64, default_ttl=60.0)


@pytest.fixture
def multi_cache() -> MultiLevelCache:
    """Provide a MultiLevelCache (L1 only, no Redis)."""
    return MultiLevelCache(
        l1=LRUCache(max_size=64, default_ttl=60.0),
        l2=None,
    )


# ===========================================================================
# Configuration fixtures
# ===========================================================================

@pytest.fixture
def default_config() -> OmegaConfig:
    """Provide a default OmegaConfig (no validation errors expected)."""
    return OmegaConfig(env_overrides=False, validate=True)


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    """Write a minimal JSON config file and return its path."""
    import json
    cfg = {"agent": {"timeout": 45, "max_retries": 5}}
    path = tmp_path / "test_config.json"
    path.write_text(json.dumps(cfg))
    return path


# ===========================================================================
# Async helper fixture
# ===========================================================================

@pytest.fixture
def run_async():
    """Helper to run coroutines in synchronous test functions."""

    def _run(coro):
        loop = asyncio.get_event_loop()
        return loop.run_until_complete(coro)

    return _run


# ===========================================================================
# Cleanup fixture (autouse for test isolation)
# ===========================================================================

@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    """Ensure environment variables from one test don't leak into another."""
    # Remove any OMEGA_ env vars that might be set
    for key in list(os.environ.keys()):
        if key.startswith("OMEGA_"):
            monkeypatch.delenv(key, raising=False)
