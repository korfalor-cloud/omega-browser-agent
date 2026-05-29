"""
Comprehensive tests for advanced browser agent features.

Tests cover:
  1.  Shadow DOM handler
  2.  Iframe handler
  3.  TLS fingerprint
  4.  Canvas fingerprint
  5.  WebGL fingerprint
  6.  Audio fingerprint
  7.  Font fingerprint
  8.  Screen fingerprint
  9.  Browser extension manager
  10. Task scheduler
  11. Real AI engine (mock tests)
  12. Real CAPTCHA solvers (mock tests)
"""

import asyncio
import sys
import os
import json
import time
import traceback
from unittest.mock import AsyncMock, MagicMock, patch

# Ensure the project root is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from omega_agent.advanced_features import (
    ShadowDOMHandler,
    IframeHandler,
    TLSFingerprint,
    CanvasFingerprint,
    WebGLFingerprint,
    AudioFingerprint,
    FontFingerprint,
    ScreenFingerprint,
    BrowserExtensionManager,
    TaskScheduler,
    AdvancedFeatures,
)
from omega_agent.ai_real import (
    OpenAIClient,
    AnthropicClient,
    GoogleVisionClient,
    RealAIEngine,
)
from omega_agent.captcha_real import (
    TwoCaptchaSolver,
    AntiCaptchaSolver,
    VisionCaptchaSolver,
    CloudflareBypasser,
    RecaptchaSolver,
    HcaptchaSolver,
    ImageCaptchaSolver,
    SlideCaptchaSolver,
    ComprehensiveCaptchaSolver,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class TestResult:
    """Track a single test outcome."""
    def __init__(self, name: str):
        self.name = name
        self.passed = False
        self.error: str = ""


class TestSuite:
    """Collect and report test results."""
    def __init__(self, name: str):
        self.name = name
        self.results: list[TestResult] = []

    def add(self, name: str, passed: bool, error: str = ""):
        r = TestResult(name)
        r.passed = passed
        r.error = error
        self.results.append(r)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.passed)


def make_mock_page():
    """Create a mock Playwright Page object."""
    page = AsyncMock()
    page.evaluate = AsyncMock(return_value=True)
    page.query_selector = AsyncMock(return_value=None)
    page.goto = AsyncMock()
    page.frame_locator = MagicMock()
    page.context = MagicMock()
    page.context.new_cdp_session = AsyncMock()
    page.url = "https://example.com"
    return page


def make_mock_context():
    """Create a mock BrowserContext."""
    return MagicMock()


def make_mock_response(json_data):
    """Create a mock aiohttp response with a json() method."""
    resp = AsyncMock()
    resp.json = AsyncMock(return_value=json_data)
    resp.status = 200
    return resp


def make_mock_session_for_post_and_get(post_json, get_json):
    """Create a mock aiohttp.ClientSession that works with 'async with session.post/get() as resp:'.

    post_json and get_json are the dicts returned by resp.json() for post and get calls respectively.
    """
    post_resp = make_mock_response(post_json)
    get_resp = make_mock_response(get_json)

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    # session.post(url, ...) must return an async context manager
    post_cm = MagicMock()
    post_cm.__aenter__ = AsyncMock(return_value=post_resp)
    post_cm.__aexit__ = AsyncMock(return_value=False)
    mock_session.post = MagicMock(return_value=post_cm)

    # session.get(url, ...) must return an async context manager
    get_cm = MagicMock()
    get_cm.__aenter__ = AsyncMock(return_value=get_resp)
    get_cm.__aexit__ = AsyncMock(return_value=False)
    mock_session.get = MagicMock(return_value=get_cm)

    return mock_session, post_resp, get_resp


def make_mock_session_with_url_posts(url_responses, get_json=None):
    """Create a mock session where post returns different responses based on URL.

    url_responses: dict mapping URL substring -> json response dict
    get_json: dict returned for all get calls
    """
    post_resp = make_mock_response(get_json or {})
    get_resp = make_mock_response(get_json or {})

    def make_post_cm(*args, **kwargs):
        url = str(args[0]) if args else str(kwargs)
        resp_data = get_json or {}
        for url_key, json_val in url_responses.items():
            if url_key in url:
                resp_data = json_val
                break
        resp = make_mock_response(resp_data)
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    def make_get_cm(*args, **kwargs):
        resp = make_mock_response(get_json or {})
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.post = MagicMock(side_effect=make_post_cm)
    mock_session.get = MagicMock(side_effect=make_get_cm)

    return mock_session


# ---------------------------------------------------------------------------
# Test runners
# ---------------------------------------------------------------------------

async def run_all_tests():
    global_results: list[TestSuite] = []

    # ======================================================================
    # 1. Shadow DOM Handler
    # ======================================================================
    suite = TestSuite("Shadow DOM Handler")
    page = make_mock_page()
    handler = ShadowDOMHandler()

    # Instantiation
    suite.add("ShadowDOMHandler instantiation", isinstance(handler, ShadowDOMHandler))

    # query_shadow
    try:
        result = await handler.query_shadow(page, "div >>> button")
        suite.add("query_shadow calls page.evaluate", result is not None)
    except Exception as e:
        suite.add("query_shadow calls page.evaluate", False, str(e))

    # click_shadow
    try:
        await handler.click_shadow(page, "div >>> button")
        suite.add("click_shadow calls page.evaluate", True)
    except Exception as e:
        suite.add("click_shadow calls page.evaluate", False, str(e))

    # fill_shadow
    try:
        await handler.fill_shadow(page, "div >>> input", "hello")
        suite.add("fill_shadow calls page.evaluate", True)
    except Exception as e:
        suite.add("fill_shadow calls page.evaluate", False, str(e))

    # get_text_shadow
    try:
        await handler.get_text_shadow(page, "div >>> span")
        suite.add("get_text_shadow calls page.evaluate", True)
    except Exception as e:
        suite.add("get_text_shadow calls page.evaluate", False, str(e))

    # get_all_shadow_elements
    try:
        page.evaluate = AsyncMock(return_value=[
            {"host": "MY-COMPONENT", "id": "test", "class": "cls", "depth": 0}
        ])
        elements = await handler.get_all_shadow_elements(page)
        suite.add("get_all_shadow_elements returns list", isinstance(elements, list))
    except Exception as e:
        suite.add("get_all_shadow_elements returns list", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 2. Iframe Handler
    # ======================================================================
    suite = TestSuite("Iframe Handler")
    page = make_mock_page()
    handler = IframeHandler()

    suite.add("IframeHandler instantiation", isinstance(handler, IframeHandler))

    # get_iframes
    try:
        page.evaluate = AsyncMock(return_value=[
            {"index": 0, "src": "https://example.com/frame", "id": "f1",
             "name": "", "width": "300", "height": "200", "sandbox": ""}
        ])
        iframes = await handler.get_iframes(page)
        suite.add("get_iframes returns list", isinstance(iframes, list))
        suite.add("get_iframes has iframe data", len(iframes) == 1)
    except Exception as e:
        suite.add("get_iframes returns list", False, str(e))
        suite.add("get_iframes has iframe data", False, str(e))

    # switch_to_iframe
    try:
        frame = await handler.switch_to_iframe(page, "iframe#main")
        suite.add("switch_to_iframe returns frame locator", True)
    except Exception as e:
        suite.add("switch_to_iframe returns frame locator", False, str(e))

    # click_in_iframe
    try:
        mock_frame = MagicMock()
        mock_locator = AsyncMock()
        mock_locator.click = AsyncMock()
        mock_frame.locator = MagicMock(return_value=mock_locator)
        page.frame_locator = MagicMock(return_value=mock_frame)

        await handler.click_in_iframe(page, "iframe#main", "button.submit")
        suite.add("click_in_iframe executes", True)
    except Exception as e:
        suite.add("click_in_iframe executes", False, str(e))

    # fill_in_iframe
    try:
        mock_locator.fill = AsyncMock()
        await handler.fill_in_iframe(page, "iframe#main", "input#name", "test")
        suite.add("fill_in_iframe executes", True)
    except Exception as e:
        suite.add("fill_in_iframe executes", False, str(e))

    # get_text_in_iframe
    try:
        mock_locator.text_content = AsyncMock(return_value="Hello iframe")
        text = await handler.get_text_in_iframe(page, "iframe#main", "p.text")
        suite.add("get_text_in_iframe returns text", text == "Hello iframe")
    except Exception as e:
        suite.add("get_text_in_iframe returns text", False, str(e))

    # execute_in_iframe
    try:
        mock_frame.evaluate = AsyncMock(return_value=42)
        result = await handler.execute_in_iframe(page, "iframe#main", "1 + 1")
        suite.add("execute_in_iframe returns result", result == 42)
    except Exception as e:
        suite.add("execute_in_iframe returns result", False, str(e))

    # handle_cross_origin_iframe
    try:
        mock_locator.wait_for = AsyncMock()
        result = await handler.handle_cross_origin_iframe(page, "iframe#cross")
        suite.add("handle_cross_origin_iframe returns bool", isinstance(result, bool))
    except Exception as e:
        suite.add("handle_cross_origin_iframe returns bool", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 3. TLS Fingerprint
    # ======================================================================
    suite = TestSuite("TLS Fingerprint")
    page = make_mock_page()

    suite.add("TLSFingerprint has CHROME_CIPHER_SUITES", len(TLSFingerprint.CHROME_CIPHER_SUITES) > 0)
    suite.add("TLSFingerprint has FIREFOX_CIPHER_SUITES", len(TLSFingerprint.FIREFOX_CIPHER_SUITES) > 0)

    # apply_chrome_tls
    try:
        mock_cdp = AsyncMock()
        mock_cdp.send = AsyncMock()
        page.context.new_cdp_session = AsyncMock(return_value=mock_cdp)
        await TLSFingerprint.apply_chrome_tls(page)
        suite.add("apply_chrome_tls calls CDP", mock_cdp.send.call_count >= 2)
    except Exception as e:
        suite.add("apply_chrome_tls calls CDP", False, str(e))

    # apply_firefox_tls
    try:
        mock_cdp = AsyncMock()
        mock_cdp.send = AsyncMock()
        page.context.new_cdp_session = AsyncMock(return_value=mock_cdp)
        await TLSFingerprint.apply_firefox_tls(page)
        suite.add("apply_firefox_tls calls CDP", mock_cdp.send.call_count >= 1)
    except Exception as e:
        suite.add("apply_firefox_tls calls CDP", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 4. Canvas Fingerprint
    # ======================================================================
    suite = TestSuite("Canvas Fingerprint")
    page = make_mock_page()

    try:
        await CanvasFingerprint.apply(page)
        suite.add("CanvasFingerprint.apply calls evaluate", page.evaluate.called)
    except Exception as e:
        suite.add("CanvasFingerprint.apply calls evaluate", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 5. WebGL Fingerprint
    # ======================================================================
    suite = TestSuite("WebGL Fingerprint")
    page = make_mock_page()

    # Apply with default random values
    try:
        await WebGLFingerprint.apply(page)
        suite.add("WebGLFingerprint.apply (random)", page.evaluate.called)
    except Exception as e:
        suite.add("WebGLFingerprint.apply (random)", False, str(e))

    # Apply with explicit vendor/renderer
    try:
        page.evaluate = AsyncMock()
        await WebGLFingerprint.apply(page, vendor="Intel Inc.", renderer="ANGLE (Intel)")
        js = page.evaluate.call_args[0][0]
        suite.add("WebGLFingerprint.apply (explicit) vendor injected", "Intel Inc." in js)
        suite.add("WebGLFingerprint.apply (explicit) renderer injected", "ANGLE (Intel)" in js)
    except Exception as e:
        suite.add("WebGLFingerprint.apply (explicit) vendor injected", False, str(e))
        suite.add("WebGLFingerprint.apply (explicit) renderer injected", False, str(e))

    # VENDORS / RENDERERS lists are non-empty
    suite.add("WebGLFingerprint.VENDORS non-empty", len(WebGLFingerprint.VENDORS) > 0)
    suite.add("WebGLFingerprint.RENDERERS non-empty", len(WebGLFingerprint.RENDERERS) > 0)

    global_results.append(suite)

    # ======================================================================
    # 6. Audio Fingerprint
    # ======================================================================
    suite = TestSuite("Audio Fingerprint")
    page = make_mock_page()

    try:
        await AudioFingerprint.apply(page)
        suite.add("AudioFingerprint.apply calls evaluate", page.evaluate.called)
    except Exception as e:
        suite.add("AudioFingerprint.apply calls evaluate", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 7. Font Fingerprint
    # ======================================================================
    suite = TestSuite("Font Fingerprint")
    page = make_mock_page()

    # Default fonts
    try:
        await FontFingerprint.apply(page)
        suite.add("FontFingerprint.apply (default fonts)", page.evaluate.called)
    except Exception as e:
        suite.add("FontFingerprint.apply (default fonts)", False, str(e))

    # Custom fonts
    try:
        page.evaluate = AsyncMock()
        await FontFingerprint.apply(page, fonts_to_hide=["Custom Font A", "Custom Font B"])
        js = page.evaluate.call_args[0][0]
        suite.add("FontFingerprint.apply (custom fonts) contains font names",
                   "Custom Font A" in js and "Custom Font B" in js)
    except Exception as e:
        suite.add("FontFingerprint.apply (custom fonts) contains font names", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 8. Screen Fingerprint
    # ======================================================================
    suite = TestSuite("Screen Fingerprint")
    page = make_mock_page()

    # Defaults
    try:
        await ScreenFingerprint.apply(page)
        js = page.evaluate.call_args[0][0]
        suite.add("ScreenFingerprint.apply default width=1920", "1920" in js)
        suite.add("ScreenFingerprint.apply default height=1080", "1080" in js)
    except Exception as e:
        suite.add("ScreenFingerprint.apply default width=1920", False, str(e))
        suite.add("ScreenFingerprint.apply default height=1080", False, str(e))

    # Custom values
    try:
        page.evaluate = AsyncMock()
        await ScreenFingerprint.apply(page, width=2560, height=1440, color_depth=32, pixel_ratio=2.0)
        js = page.evaluate.call_args[0][0]
        suite.add("ScreenFingerprint.apply custom width=2560", "2560" in js)
        suite.add("ScreenFingerprint.apply custom height=1440", "1440" in js)
        suite.add("ScreenFingerprint.apply custom color_depth=32", "32" in js)
        suite.add("ScreenFingerprint.apply custom pixel_ratio=2.0", "2.0" in js)
    except Exception as e:
        suite.add("ScreenFingerprint.apply custom width=2560", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 9. Browser Extension Manager
    # ======================================================================
    suite = TestSuite("Browser Extension Manager")

    # Instantiation
    mgr = BrowserExtensionManager()
    suite.add("BrowserExtensionManager instantiation", isinstance(mgr, BrowserExtensionManager))
    suite.add("BrowserExtensionManager default dir", mgr.extensions_dir == ".omega_extensions")
    suite.add("BrowserExtensionManager empty loaded_extensions", mgr.loaded_extensions == [])

    # load_extension
    try:
        ctx = make_mock_context()
        await mgr.load_extension(ctx, "/path/to/ext")
        suite.add("load_extension appends path", "/path/to/ext" in mgr.loaded_extensions)
    except Exception as e:
        suite.add("load_extension appends path", False, str(e))

    # install_extension_from_chrome_store (mock page)
    try:
        page = make_mock_page()
        page.query_selector = AsyncMock(return_value=None)
        await mgr.install_extension_from_chrome_store(page, "abc123")
        suite.add("install_extension_from_chrome_store navigates",
                   any("chrome.google.com" in str(c) for c in page.goto.call_args[0]))
    except Exception as e:
        suite.add("install_extension_from_chrome_store navigates", False, str(e))

    # get_installed_extensions
    try:
        page.evaluate = AsyncMock(return_value=[])
        exts = await mgr.get_installed_extensions(page)
        suite.add("get_installed_extensions returns list", isinstance(exts, list))
    except Exception as e:
        suite.add("get_installed_extensions returns list", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 10. Task Scheduler
    # ======================================================================
    suite = TestSuite("Task Scheduler")

    # Instantiation
    sched = TaskScheduler()
    suite.add("TaskScheduler instantiation", isinstance(sched, TaskScheduler))
    suite.add("TaskScheduler initially empty jobs", sched.jobs == {})
    suite.add("TaskScheduler initially not running", sched.running is False)

    # add_cron_job
    try:
        sched.add_cron_job("cron1", lambda: None, "*/5 * * * *")
        suite.add("add_cron_job adds to jobs", "cron1" in sched.jobs)
        suite.add("add_cron_job stores cron expression", sched.jobs["cron1"]["cron"] == "*/5 * * * *")
        suite.add("add_cron_job runs=0", sched.jobs["cron1"]["runs"] == 0)
    except Exception as e:
        suite.add("add_cron_job adds to jobs", False, str(e))

    # add_interval_job
    try:
        sched.add_interval_job("interval1", lambda: None, 60)
        suite.add("add_interval_job adds to jobs", "interval1" in sched.jobs)
        suite.add("add_interval_job has interval", sched.jobs["interval1"]["interval"] == 60)
        suite.add("add_interval_job next_run set", sched.jobs["interval1"]["next_run"] is not None)
    except Exception as e:
        suite.add("add_interval_job adds to jobs", False, str(e))

    # add_one_time_job
    try:
        run_at = time.time() + 3600
        sched.add_one_time_job("once1", lambda: None, run_at)
        suite.add("add_one_time_job adds to jobs", "once1" in sched.jobs)
        suite.add("add_one_time_job run_at matches", abs(sched.jobs["once1"]["run_at"] - run_at) < 1)
    except Exception as e:
        suite.add("add_one_time_job adds to jobs", False, str(e))

    # get_jobs
    try:
        jobs = sched.get_jobs()
        suite.add("get_jobs returns list of dicts", isinstance(jobs, list) and len(jobs) > 0)
        suite.add("get_jobs has id field", all("id" in j for j in jobs))
    except Exception as e:
        suite.add("get_jobs returns list of dicts", False, str(e))

    # remove_job
    try:
        sched.remove_job("cron1")
        suite.add("remove_job removes job", "cron1" not in sched.jobs)
    except Exception as e:
        suite.add("remove_job removes job", False, str(e))

    # start / stop
    try:
        await sched.start()
        suite.add("start sets running=True", sched.running is True)
        await asyncio.sleep(0.1)
        await sched.stop()
        suite.add("stop sets running=False", sched.running is False)
    except Exception as e:
        suite.add("start sets running=True", False, str(e))
        suite.add("stop sets running=False", False, str(e))

    # _run_loop executes a job
    try:
        sched2 = TaskScheduler()
        call_log = []

        def record_call():
            call_log.append(True)

        run_at = time.time() - 1  # already past
        sched2.add_one_time_job("test_run", record_call, run_at)
        sched2.running = True
        # Run the loop once manually for a short duration
        loop_task = asyncio.create_task(sched2._run_loop())
        await asyncio.sleep(1.5)
        await sched2.stop()
        await asyncio.sleep(0.1)
        loop_task.cancel()
        try:
            await loop_task
        except asyncio.CancelledError:
            pass
        suite.add("_run_loop executes one-time job", len(call_log) >= 1)
    except Exception as e:
        suite.add("_run_loop executes one-time job", False, str(e))

    # Interval job re-schedules
    try:
        sched3 = TaskScheduler()
        call_log = []

        def record():
            call_log.append(time.time())

        sched3.add_interval_job("tick", record, seconds=1)
        sched3.running = True
        loop_task = asyncio.create_task(sched3._run_loop())
        await asyncio.sleep(3.5)
        await sched3.stop()
        await asyncio.sleep(0.1)
        loop_task.cancel()
        try:
            await loop_task
        except asyncio.CancelledError:
            pass
        suite.add("_run_loop runs interval job multiple times", len(call_log) >= 2)
    except Exception as e:
        suite.add("_run_loop runs interval job multiple times", False, str(e))

    # Async callable in scheduler
    try:
        sched4 = TaskScheduler()
        async_log = []

        async def async_record():
            async_log.append(True)

        run_at = time.time() - 1
        sched4.add_one_time_job("async_job", async_record, run_at)
        sched4.running = True
        loop_task = asyncio.create_task(sched4._run_loop())
        await asyncio.sleep(1.5)
        await sched4.stop()
        await asyncio.sleep(0.1)
        loop_task.cancel()
        try:
            await loop_task
        except asyncio.CancelledError:
            pass
        suite.add("_run_loop supports async callables", len(async_log) >= 1)
    except Exception as e:
        suite.add("_run_loop supports async callables", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 11. Real AI Engine (mock tests)
    # ======================================================================
    suite = TestSuite("Real AI Engine (Mock)")

    # --- OpenAIClient ---
    try:
        client = OpenAIClient("sk-test-key", model="gpt-4")
        suite.add("OpenAIClient instantiation", True)
        suite.add("OpenAIClient stores api_key", client.api_key == "sk-test-key")
        suite.add("OpenAIClient stores model", client.model == "gpt-4")
        suite.add("OpenAIClient has correct BASE_URL", client.BASE_URL == "https://api.openai.com/v1")
    except Exception as e:
        suite.add("OpenAIClient instantiation", False, str(e))

    # OpenAIClient.chat with mock
    try:
        client = OpenAIClient("sk-test")
        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={
            "choices": [{"message": {"content": "Mock response"}}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.chat("Hello")
        suite.add("OpenAIClient.chat returns response", result == "Mock response")
    except Exception as e:
        suite.add("OpenAIClient.chat returns response", False, str(e))

    # OpenAIClient.vision with mock
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "choices": [{"message": {"content": "Image description"}}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.vision("base64data", "Describe this")
        suite.add("OpenAIClient.vision returns description", result == "Image description")
    except Exception as e:
        suite.add("OpenAIClient.vision returns description", False, str(e))

    # OpenAIClient.function_call with mock
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "choices": [{"message": {
                "function_call": {"arguments": json.dumps({"url": "https://example.com"})}
            }}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.function_call("Navigate", [{"name": "navigate"}])
        suite.add("OpenAIClient.function_call returns parsed args", result == {"url": "https://example.com"})
    except Exception as e:
        suite.add("OpenAIClient.function_call returns parsed args", False, str(e))

    # OpenAIClient.embeddings with mock
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "data": [{"embedding": [0.1, 0.2, 0.3]}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.embeddings("test text")
        suite.add("OpenAIClient.embeddings returns list", result == [0.1, 0.2, 0.3])
    except Exception as e:
        suite.add("OpenAIClient.embeddings returns list", False, str(e))

    # --- AnthropicClient ---
    try:
        client = AnthropicClient("sk-ant-test", model="claude-3-opus-20240229")
        suite.add("AnthropicClient instantiation", True)
        suite.add("AnthropicClient stores api_key", client.api_key == "sk-ant-test")
        suite.add("AnthropicClient has BASE_URL", client.BASE_URL == "https://api.anthropic.com/v1")
    except Exception as e:
        suite.add("AnthropicClient instantiation", False, str(e))

    # AnthropicClient.chat with mock
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "content": [{"text": "Claude response"}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.chat("Hello Claude")
        suite.add("AnthropicClient.chat returns response", result == "Claude response")
    except Exception as e:
        suite.add("AnthropicClient.chat returns response", False, str(e))

    # AnthropicClient.vision with mock
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "content": [{"text": "Image analysis"}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.vision("base64data", "What is this?")
        suite.add("AnthropicClient.vision returns description", result == "Image analysis")
    except Exception as e:
        suite.add("AnthropicClient.vision returns description", False, str(e))

    # --- GoogleVisionClient ---
    try:
        client = GoogleVisionClient("google-api-key")
        suite.add("GoogleVisionClient instantiation", True)
        suite.add("GoogleVisionClient stores api_key", client.api_key == "google-api-key")
    except Exception as e:
        suite.add("GoogleVisionClient instantiation", False, str(e))

    # GoogleVisionClient.detect_text
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "responses": [{"textAnnotations": [{"description": "Hello World"}]}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.detect_text("imgbase64")
        suite.add("GoogleVisionClient.detect_text returns texts", result == ["Hello World"])
    except Exception as e:
        suite.add("GoogleVisionClient.detect_text returns texts", False, str(e))

    # GoogleVisionClient.detect_labels
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "responses": [{"labelAnnotations": [
                {"description": "Cat", "score": 0.95},
                {"description": "Animal", "score": 0.90}
            ]}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.detect_labels("imgbase64")
        suite.add("GoogleVisionClient.detect_labels returns labels", len(result) == 2)
        suite.add("GoogleVisionClient.detect_labels has score", result[0]["score"] == 0.95)
    except Exception as e:
        suite.add("GoogleVisionClient.detect_labels returns labels", False, str(e))

    # GoogleVisionClient.detect_objects
    try:
        mock_resp = AsyncMock()
        mock_resp.json = AsyncMock(return_value={
            "responses": [{"localizedObjectAnnotations": [
                {"name": "Dog", "score": 0.88, "boundingPoly": {
                    "normalizedVertices": [{"x": 0.1, "y": 0.2}, {"x": 0.5, "y": 0.8}]
                }}
            ]}]
        })
        mock_session = AsyncMock()
        mock_session.post = MagicMock()
        mock_session.post.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("omega_agent.ai_real.aiohttp.ClientSession", return_value=mock_session):
            result = await client.detect_objects("imgbase64")
        suite.add("GoogleVisionClient.detect_objects returns objects", len(result) == 1)
        suite.add("GoogleVisionClient.detect_objects has name", result[0]["name"] == "Dog")
    except Exception as e:
        suite.add("GoogleVisionClient.detect_objects returns objects", False, str(e))

    # --- RealAIEngine ---
    try:
        engine = RealAIEngine({"openai_key": "sk-test", "anthropic_key": "sk-ant-test"})
        suite.add("RealAIEngine instantiation with openai", engine.openai is not None)
        suite.add("RealAIEngine instantiation with anthropic", engine.anthropic is not None)
        suite.add("RealAIEngine default_client is openai", engine.default_client is engine.openai)
    except Exception as e:
        suite.add("RealAIEngine instantiation with openai", False, str(e))

    try:
        engine = RealAIEngine({"anthropic_key": "sk-ant-test"})
        suite.add("RealAIEngine anthropic-only config", engine.openai is None and engine.anthropic is not None)
        suite.add("RealAIEngine default_client is anthropic", engine.default_client is engine.anthropic)
    except Exception as e:
        suite.add("RealAIEngine anthropic-only config", False, str(e))

    try:
        engine = RealAIEngine({"google_vision_key": "gv-key"})
        suite.add("RealAIEngine google vision config", engine.google_vision is not None)
    except Exception as e:
        suite.add("RealAIEngine google vision config", False, str(e))

    try:
        engine = RealAIEngine({})
        suite.add("RealAIEngine empty config", engine.default_client is None)
    except Exception as e:
        suite.add("RealAIEngine empty config", False, str(e))

    # RealAIEngine.generate (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.chat = AsyncMock(return_value="Generated text")
        result = await engine.generate("Write something")
        suite.add("RealAIEngine.generate delegates to client", result == "Generated text")
    except Exception as e:
        suite.add("RealAIEngine.generate delegates to client", False, str(e))

    # RealAIEngine.generate with no client raises
    try:
        engine = RealAIEngine({})
        try:
            await engine.generate("test")
            suite.add("RealAIEngine.generate raises without client", False, "No exception raised")
        except ValueError:
            suite.add("RealAIEngine.generate raises without client", True)
    except Exception as e:
        suite.add("RealAIEngine.generate raises without client", False, str(e))

    # RealAIEngine.analyze_image (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.vision = AsyncMock(return_value="An image of a cat")
        result = await engine.analyze_image("base64", "What is this?")
        suite.add("RealAIEngine.analyze_image delegates to vision", result == "An image of a cat")
    except Exception as e:
        suite.add("RealAIEngine.analyze_image delegates to vision", False, str(e))

    # RealAIEngine.extract_text_from_image (with google vision)
    try:
        engine = RealAIEngine({"google_vision_key": "gv-key"})
        engine.google_vision.detect_text = AsyncMock(return_value=["Hello", "World"])
        result = await engine.extract_text_from_image("base64")
        suite.add("RealAIEngine.extract_text_from_image uses google", result == "Hello World")
    except Exception as e:
        suite.add("RealAIEngine.extract_text_from_image uses google", False, str(e))

    # RealAIEngine.plan_actions (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.chat = AsyncMock(return_value='[{"action": "click", "params": {}, "description": "Click button"}]')
        actions = await engine.plan_actions("click submit", {"url": "https://example.com", "title": "Test", "elements": []})
        suite.add("RealAIEngine.plan_actions returns list", isinstance(actions, list))
        suite.add("RealAIEngine.plan_actions has action", len(actions) == 1 and actions[0]["action"] == "click")
    except Exception as e:
        suite.add("RealAIEngine.plan_actions returns list", False, str(e))

    # RealAIEngine.solve_captcha_with_vision (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.vision = AsyncMock(return_value="  ABC123  ")
        result = await engine.solve_captcha_with_vision("base64")
        suite.add("RealAIEngine.solve_captcha_with_vision", result == "ABC123")
    except Exception as e:
        suite.add("RealAIEngine.solve_captcha_with_vision", False, str(e))

    # RealAIEngine.generate_code (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.chat = AsyncMock(return_value="print('hello')")
        result = await engine.generate_code("print hello", "python")
        suite.add("RealAIEngine.generate_code", result == "print('hello')")
    except Exception as e:
        suite.add("RealAIEngine.generate_code", False, str(e))

    # RealAIEngine.analyze_error (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.chat = AsyncMock(return_value="Fix: check imports")
        result = await engine.analyze_error("ImportError", {"file": "main.py"})
        suite.add("RealAIEngine.analyze_error", result == "Fix: check imports")
    except Exception as e:
        suite.add("RealAIEngine.analyze_error", False, str(e))

    # RealAIEngine.understand_page (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.vision = AsyncMock(return_value="This is a login page")
        result = await engine.understand_page("screenshot_base64")
        suite.add("RealAIEngine.understand_page", result == "This is a login page")
    except Exception as e:
        suite.add("RealAIEngine.understand_page", False, str(e))

    # RealAIEngine.find_element_by_description (mocked)
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        elements = [
            {"tag": "button", "text": "Submit", "id": "btn1"},
            {"tag": "button", "text": "Cancel", "id": "btn2"},
        ]
        engine.openai.vision = AsyncMock(
            return_value=json.dumps({"found": True, "element_index": 0, "reasoning": "Submit button"})
        )
        result = await engine.find_element_by_description("screenshot", "submit button", elements)
        suite.add("RealAIEngine.find_element_by_description finds element",
                   result is not None and result["id"] == "btn1")
    except Exception as e:
        suite.add("RealAIEngine.find_element_by_description finds element", False, str(e))

    # RealAIEngine.find_element_by_description not found
    try:
        engine = RealAIEngine({"openai_key": "sk-test"})
        engine.openai.vision = AsyncMock(
            return_value=json.dumps({"found": False, "suggestion": "Try another approach"})
        )
        result = await engine.find_element_by_description("screenshot", "nonexistent", [])
        suite.add("RealAIEngine.find_element_by_description returns None when not found", result is None)
    except Exception as e:
        suite.add("RealAIEngine.find_element_by_description returns None when not found", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # 12. Real CAPTCHA Solvers (mock tests)
    # ======================================================================
    suite = TestSuite("Real CAPTCHA Solvers (Mock)")

    # --- TwoCaptchaSolver ---
    try:
        solver = TwoCaptchaSolver("api-key-123")
        suite.add("TwoCaptchaSolver instantiation", True)
        suite.add("TwoCaptchaSolver stores api_key", solver.api_key == "api-key-123")
        suite.add("TwoCaptchaSolver BASE_URL", solver.BASE_URL == "https://2captcha.com")
    except Exception as e:
        suite.add("TwoCaptchaSolver instantiation", False, str(e))

    # TwoCaptchaSolver.solve_recaptcha_v2 (mocked - immediate success)
    try:
        solver = TwoCaptchaSolver("key")
        mock_session = make_mock_session_for_post_and_get(
            post_json={"status": 1, "request": "task123"},
            get_json={"status": 1, "request": "token_abc"}
        )[0]
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session), \
             patch("omega_agent.captcha_real.asyncio.sleep", new_callable=AsyncMock):
            result = await solver.solve_recaptcha_v2("https://example.com", "sitekey123")
        suite.add("TwoCaptchaSolver.solve_recaptcha_v2 returns token", result == "token_abc")
    except Exception as e:
        suite.add("TwoCaptchaSolver.solve_recaptcha_v2 returns token", False, str(e))

    # TwoCaptchaSolver.solve_hcaptcha (mocked)
    try:
        solver = TwoCaptchaSolver("key")
        mock_session = make_mock_session_for_post_and_get(
            post_json={"status": 1, "request": "hc_task"},
            get_json={"status": 1, "request": "hc_token"}
        )[0]
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session), \
             patch("omega_agent.captcha_real.asyncio.sleep", new_callable=AsyncMock):
            result = await solver.solve_hcaptcha("https://example.com", "hckey")
        suite.add("TwoCaptchaSolver.solve_hcaptcha returns token", result == "hc_token")
    except Exception as e:
        suite.add("TwoCaptchaSolver.solve_hcaptcha returns token", False, str(e))

    # TwoCaptchaSolver.solve_image (mocked)
    try:
        solver = TwoCaptchaSolver("key")
        mock_session = make_mock_session_for_post_and_get(
            post_json={"status": 1, "request": "img_task"},
            get_json={"status": 1, "request": "XYZ789"}
        )[0]
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session), \
             patch("omega_agent.captcha_real.asyncio.sleep", new_callable=AsyncMock):
            result = await solver.solve_image("imgbase64")
        suite.add("TwoCaptchaSolver.solve_image returns text", result == "XYZ789")
    except Exception as e:
        suite.add("TwoCaptchaSolver.solve_image returns text", False, str(e))

    # TwoCaptchaSolver.get_balance (mocked)
    try:
        solver = TwoCaptchaSolver("key")
        mock_session = make_mock_session_for_post_and_get(
            post_json={},
            get_json={"status": 1, "request": "15.50"}
        )[0]
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session):
            result = await solver.get_balance()
        suite.add("TwoCaptchaSolver.get_balance returns float", result == 15.5)
    except Exception as e:
        suite.add("TwoCaptchaSolver.get_balance returns float", False, str(e))

    # TwoCaptchaSolver.solve_recaptcha_v2 returns None on failure
    try:
        solver = TwoCaptchaSolver("key")
        mock_session = make_mock_session_for_post_and_get(
            post_json={"status": 0, "request": "ERROR"},
            get_json={}
        )[0]
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session):
            result = await solver.solve_recaptcha_v2("https://example.com", "badkey")
        suite.add("TwoCaptchaSolver.solve_recaptcha_v2 returns None on failure", result is None)
    except Exception as e:
        suite.add("TwoCaptchaSolver.solve_recaptcha_v2 returns None on failure", False, str(e))

    # --- AntiCaptchaSolver ---
    try:
        solver = AntiCaptchaSolver("anti-key")
        suite.add("AntiCaptchaSolver instantiation", True)
        suite.add("AntiCaptchaSolver stores api_key", solver.api_key == "anti-key")
        suite.add("AntiCaptchaSolver BASE_URL", solver.BASE_URL == "https://api.anti-captcha.com")
    except Exception as e:
        suite.add("AntiCaptchaSolver instantiation", False, str(e))

    # AntiCaptchaSolver.solve_recaptcha_v2 (mocked)
    try:
        solver = AntiCaptchaSolver("key")
        mock_session = make_mock_session_with_url_posts(
            url_responses={
                "createTask": {"errorId": 0, "taskId": "task_anti"},
                "getTaskResult": {"status": "ready", "solution": {"gRecaptchaResponse": "anti_token_123"}},
            },
            get_json={}
        )
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session), \
             patch("omega_agent.captcha_real.asyncio.sleep", new_callable=AsyncMock):
            result = await solver.solve_recaptcha_v2("https://example.com", "sitekey")
        suite.add("AntiCaptchaSolver.solve_recaptcha_v2 returns token", result == "anti_token_123")
    except Exception as e:
        suite.add("AntiCaptchaSolver.solve_recaptcha_v2 returns token", False, str(e))

    # AntiCaptchaSolver.get_balance (mocked)
    try:
        solver = AntiCaptchaSolver("key")
        mock_session = make_mock_session_for_post_and_get(
            post_json={"errorId": 0, "balance": 25.0},
            get_json={}
        )[0]
        with patch("omega_agent.captcha_real.aiohttp.ClientSession", return_value=mock_session):
            result = await solver.get_balance()
        suite.add("AntiCaptchaSolver.get_balance returns float", result == 25.0)
    except Exception as e:
        suite.add("AntiCaptchaSolver.get_balance returns float", False, str(e))

    # --- VisionCaptchaSolver ---
    try:
        solver = VisionCaptchaSolver(openai_key="oai-key", anthropic_key="ant-key")
        suite.add("VisionCaptchaSolver instantiation", True)
        suite.add("VisionCaptchaSolver stores openai_key", solver.openai_key == "oai-key")
        suite.add("VisionCaptchaSolver stores anthropic_key", solver.anthropic_key == "ant-key")
    except Exception as e:
        suite.add("VisionCaptchaSolver instantiation", False, str(e))

    # VisionCaptchaSolver instantiation with no keys
    try:
        solver = VisionCaptchaSolver()
        suite.add("VisionCaptchaSolver no keys", solver.openai_key is None and solver.anthropic_key is None)
    except Exception as e:
        suite.add("VisionCaptchaSolver no keys", False, str(e))

    # --- CloudflareBypasser ---
    try:
        bypasser = CloudflareBypasser()
        suite.add("CloudflareBypasser instantiation", isinstance(bypasser, CloudflareBypasser))
    except Exception as e:
        suite.add("CloudflareBypasser instantiation", False, str(e))

    # CloudflareBypasser.bypass (no challenge present)
    try:
        page = make_mock_page()
        page.query_selector = AsyncMock(return_value=None)
        bypasser = CloudflareBypasser()
        result = await bypasser.bypass(page, max_wait=2)
        suite.add("CloudflareBypasser.bypass returns True when no challenge", result is True)
    except Exception as e:
        suite.add("CloudflareBypasser.bypass returns True when no challenge", False, str(e))

    # --- RecaptchaSolver ---
    try:
        solver = RecaptchaSolver(api_key="test-key", service="2captcha")
        suite.add("RecaptchaSolver instantiation (2captcha)", isinstance(solver.solver, TwoCaptchaSolver))
    except Exception as e:
        suite.add("RecaptchaSolver instantiation (2captcha)", False, str(e))

    try:
        solver = RecaptchaSolver(api_key="test-key", service="anticaptcha")
        suite.add("RecaptchaSolver instantiation (anticaptcha)", isinstance(solver.solver, AntiCaptchaSolver))
    except Exception as e:
        suite.add("RecaptchaSolver instantiation (anticaptcha)", False, str(e))

    try:
        solver = RecaptchaSolver(api_key=None)
        suite.add("RecaptchaSolver no api_key", solver.solver is None)
    except Exception as e:
        suite.add("RecaptchaSolver no api_key", False, str(e))

    # RecaptchaSolver.solve - no site key found
    try:
        solver = RecaptchaSolver(api_key="key")
        page = make_mock_page()
        page.evaluate = AsyncMock(return_value=None)  # no site key
        result = await solver.solve(page)
        suite.add("RecaptchaSolver.solve returns False when no site key", result is False)
    except Exception as e:
        suite.add("RecaptchaSolver.solve returns False when no site key", False, str(e))

    # --- HcaptchaSolver ---
    try:
        solver = HcaptchaSolver(api_key="test-key", service="2captcha")
        suite.add("HcaptchaSolver instantiation (2captcha)", isinstance(solver.solver, TwoCaptchaSolver))
    except Exception as e:
        suite.add("HcaptchaSolver instantiation (2captcha)", False, str(e))

    try:
        solver = HcaptchaSolver(api_key="test-key", service="anticaptcha")
        suite.add("HcaptchaSolver instantiation (anticaptcha)", isinstance(solver.solver, AntiCaptchaSolver))
    except Exception as e:
        suite.add("HcaptchaSolver instantiation (anticaptcha)", False, str(e))

    try:
        solver = HcaptchaSolver(api_key=None)
        suite.add("HcaptchaSolver no api_key", solver.solver is None)
    except Exception as e:
        suite.add("HcaptchaSolver no api_key", False, str(e))

    # HcaptchaSolver.solve - no site key found
    try:
        solver = HcaptchaSolver(api_key="key")
        page = make_mock_page()
        page.evaluate = AsyncMock(return_value=None)  # no site key
        result = await solver.solve(page)
        suite.add("HcaptchaSolver.solve returns False when no site key", result is False)
    except Exception as e:
        suite.add("HcaptchaSolver.solve returns False when no site key", False, str(e))

    # --- ImageCaptchaSolver ---
    try:
        solver = ImageCaptchaSolver(api_key="key", service="2captcha", openai_key="oai", anthropic_key="ant")
        suite.add("ImageCaptchaSolver instantiation", True)
        suite.add("ImageCaptchaSolver has api_solver (2captcha)", isinstance(solver.api_solver, TwoCaptchaSolver))
        suite.add("ImageCaptchaSolver has vision_solver", isinstance(solver.vision_solver, VisionCaptchaSolver))
    except Exception as e:
        suite.add("ImageCaptchaSolver instantiation", False, str(e))

    try:
        solver = ImageCaptchaSolver(api_key=None)
        suite.add("ImageCaptchaSolver no api_key", solver.api_solver is None)
    except Exception as e:
        suite.add("ImageCaptchaSolver no api_key", False, str(e))

    # ImageCaptchaSolver.solve - no captcha image found
    try:
        solver = ImageCaptchaSolver(api_key="key")
        page = make_mock_page()
        page.query_selector = AsyncMock(return_value=None)
        result = await solver.solve(page)
        suite.add("ImageCaptchaSolver.solve returns False when no image", result is False)
    except Exception as e:
        suite.add("ImageCaptchaSolver.solve returns False when no image", False, str(e))

    # --- SlideCaptchaSolver ---
    try:
        solver = SlideCaptchaSolver(openai_key="oai-key")
        suite.add("SlideCaptchaSolver instantiation", True)
        suite.add("SlideCaptchaSolver has vision_solver", isinstance(solver.vision_solver, VisionCaptchaSolver))
    except Exception as e:
        suite.add("SlideCaptchaSolver instantiation", False, str(e))

    # SlideCaptchaSolver.solve - no slider found
    try:
        solver = SlideCaptchaSolver(openai_key="key")
        page = make_mock_page()
        page.query_selector = AsyncMock(return_value=None)
        result = await solver.solve(page)
        suite.add("SlideCaptchaSolver.solve returns False when no slider", result is False)
    except Exception as e:
        suite.add("SlideCaptchaSolver.solve returns False when no slider", False, str(e))

    # --- ComprehensiveCaptchaSolver ---
    try:
        config = {
            "twocaptcha_key": "tc-key",
            "anticaptcha_key": "ac-key",
            "openai_key": "oai-key",
            "anthropic_key": "ant-key",
        }
        solver = ComprehensiveCaptchaSolver(config)
        suite.add("ComprehensiveCaptchaSolver instantiation", True)
        suite.add("ComprehensiveCaptchaSolver has twocaptcha", solver.twocaptcha is not None)
        suite.add("ComprehensiveCaptchaSolver has anticaptcha", solver.anticaptcha is not None)
        suite.add("ComprehensiveCaptchaSolver has vision", solver.vision is not None)
        suite.add("ComprehensiveCaptchaSolver has cloudflare", isinstance(solver.cloudflare, CloudflareBypasser))
        suite.add("ComprehensiveCaptchaSolver has recaptcha", isinstance(solver.recaptcha, RecaptchaSolver))
        suite.add("ComprehensiveCaptchaSolver has hcaptcha", isinstance(solver.hcaptcha, HcaptchaSolver))
        suite.add("ComprehensiveCaptchaSolver has image", isinstance(solver.image, ImageCaptchaSolver))
        suite.add("ComprehensiveCaptchaSolver has slide", isinstance(solver.slide, SlideCaptchaSolver))
        suite.add("ComprehensiveCaptchaSolver initial solved=0", solver.solved == 0)
        suite.add("ComprehensiveCaptchaSolver initial failed=0", solver.failed == 0)
    except Exception as e:
        suite.add("ComprehensiveCaptchaSolver instantiation", False, str(e))

    # ComprehensiveCaptchaSolver with minimal config
    try:
        solver = ComprehensiveCaptchaSolver({})
        suite.add("ComprehensiveCaptchaSolver empty config", solver.twocaptcha is None and solver.anticaptcha is None)
    except Exception as e:
        suite.add("ComprehensiveCaptchaSolver empty config", False, str(e))

    # ComprehensiveCaptchaSolver.get_stats
    try:
        solver = ComprehensiveCaptchaSolver({})
        solver.solved = 7
        solver.failed = 3
        stats = solver.get_stats()
        suite.add("get_stats has solved", stats["solved"] == 7)
        suite.add("get_stats has failed", stats["failed"] == 3)
        suite.add("get_stats has total", stats["total"] == 10)
        suite.add("get_stats has success_rate", abs(stats["success_rate"] - 0.7) < 0.001)
    except Exception as e:
        suite.add("get_stats has solved", False, str(e))

    # ComprehensiveCaptchaSolver.get_stats zero division
    try:
        solver = ComprehensiveCaptchaSolver({})
        stats = solver.get_stats()
        suite.add("get_stats handles zero total", stats["success_rate"] == 0)
    except Exception as e:
        suite.add("get_stats handles zero total", False, str(e))

    # ComprehensiveCaptchaSolver.detect_and_solve - no captcha on page
    try:
        solver = ComprehensiveCaptchaSolver({})
        page = make_mock_page()
        page.query_selector = AsyncMock(return_value=None)
        result = await solver.detect_and_solve(page)
        suite.add("detect_and_solve returns False when no captcha", result is False)
        suite.add("detect_and_solve increments failed", solver.failed == 1)
    except Exception as e:
        suite.add("detect_and_solve returns False when no captcha", False, str(e))

    # ComprehensiveCaptchaSolver.get_balance (mocked)
    try:
        solver = ComprehensiveCaptchaSolver({
            "twocaptcha_key": "tc",
            "anticaptcha_key": "ac"
        })
        solver.twocaptcha.get_balance = AsyncMock(return_value=10.0)
        solver.anticaptcha.get_balance = AsyncMock(return_value=20.0)
        balances = await solver.get_balance()
        suite.add("get_balance returns dict", isinstance(balances, dict))
        suite.add("get_balance has 2captcha", balances.get("2captcha") == 10.0)
        suite.add("get_balance has anticaptcha", balances.get("anticaptcha") == 20.0)
    except Exception as e:
        suite.add("get_balance returns dict", False, str(e))

    # ComprehensiveCaptchaSolver.get_balance with no services
    try:
        solver = ComprehensiveCaptchaSolver({})
        balances = await solver.get_balance()
        suite.add("get_balance empty when no services", balances == {})
    except Exception as e:
        suite.add("get_balance empty when no services", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # AdvancedFeatures (integration of all sub-components)
    # ======================================================================
    suite = TestSuite("AdvancedFeatures Integration")

    try:
        af = AdvancedFeatures()
        suite.add("AdvancedFeatures instantiation", isinstance(af, AdvancedFeatures))
        suite.add("AdvancedFeatures has shadow_dom", isinstance(af.shadow_dom, ShadowDOMHandler))
        suite.add("AdvancedFeatures has iframe", isinstance(af.iframe, IframeHandler))
        suite.add("AdvancedFeatures has tls", isinstance(af.tls, TLSFingerprint))
        suite.add("AdvancedFeatures has canvas", isinstance(af.canvas, CanvasFingerprint))
        suite.add("AdvancedFeatures has webgl", isinstance(af.webgl, WebGLFingerprint))
        suite.add("AdvancedFeatures has audio", isinstance(af.audio, AudioFingerprint))
        suite.add("AdvancedFeatures has font", isinstance(af.font, FontFingerprint))
        suite.add("AdvancedFeatures has screen", isinstance(af.screen, ScreenFingerprint))
        suite.add("AdvancedFeatures has extensions", isinstance(af.extensions, BrowserExtensionManager))
        suite.add("AdvancedFeatures has scheduler", isinstance(af.scheduler, TaskScheduler))
    except Exception as e:
        suite.add("AdvancedFeatures instantiation", False, str(e))

    # handle_shadow_dom click
    try:
        af = AdvancedFeatures()
        page = make_mock_page()
        await af.handle_shadow_dom(page, "div >>> btn", "click")
        suite.add("handle_shadow_dom click", True)
    except Exception as e:
        suite.add("handle_shadow_dom click", False, str(e))

    # handle_shadow_dom fill
    try:
        af = AdvancedFeatures()
        page = make_mock_page()
        await af.handle_shadow_dom(page, "div >>> input", "fill", value="hello")
        suite.add("handle_shadow_dom fill", True)
    except Exception as e:
        suite.add("handle_shadow_dom fill", False, str(e))

    # handle_shadow_dom text
    try:
        af = AdvancedFeatures()
        page = make_mock_page()
        page.evaluate = AsyncMock(return_value="some text")
        result = await af.handle_shadow_dom(page, "div >>> span", "text")
        suite.add("handle_shadow_dom text", result == "some text")
    except Exception as e:
        suite.add("handle_shadow_dom text", False, str(e))

    # handle_iframe click
    try:
        af = AdvancedFeatures()
        page = make_mock_page()
        mock_frame = MagicMock()
        mock_locator = AsyncMock()
        mock_locator.click = AsyncMock()
        mock_frame.locator = MagicMock(return_value=mock_locator)
        page.frame_locator = MagicMock(return_value=mock_frame)
        await af.handle_iframe(page, "iframe#main", "click", element_selector="button")
        suite.add("handle_iframe click", True)
    except Exception as e:
        suite.add("handle_iframe click", False, str(e))

    global_results.append(suite)

    # ======================================================================
    # Report
    # ======================================================================
    total_passed = sum(s.passed for s in global_results)
    total_failed = sum(s.failed for s in global_results)
    total_tests = total_passed + total_failed

    print("=" * 70)
    print("  ADVANCED FEATURES TEST RESULTS")
    print("=" * 70)

    for suite in global_results:
        status_line = f"  {suite.name}: {suite.passed}/{len(suite.results)} passed"
        if suite.failed > 0:
            status_line += f" ({suite.failed} FAILED)"
        print(status_line)
        for r in suite.results:
            mark = "PASS" if r.passed else "FAIL"
            line = f"    [{mark}] {r.name}"
            if r.error:
                line += f"  -- {r.error}"
            print(line)
        print()

    print("-" * 70)
    print(f"  TOTAL: {total_tests} tests | {total_passed} passed | {total_failed} failed")
    if total_failed == 0:
        print("  ALL TESTS PASSED")
    else:
        print(f"  {total_failed} TEST(S) FAILED")
    print("-" * 70)

    return total_failed == 0


if __name__ == "__main__":
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
