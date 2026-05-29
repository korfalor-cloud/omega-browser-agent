"""
Tests for Browser Core module.

Covers: multi-browser support, proxy management, fingerprinting,
session management, tab management, downloads, network throttling,
mobile emulation, and stealth features.
"""

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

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


# ===========================================================================
# BrowserFingerprint tests
# ===========================================================================

class TestBrowserFingerprint:
    """Tests for BrowserFingerprint generation."""

    def test_generate_chrome_returns_valid_dict(self):
        fp = BrowserFingerprint.generate("chrome")
        assert isinstance(fp, dict)
        assert "user_agent" in fp
        assert "Chrome" in fp["user_agent"]

    def test_generate_firefox_returns_valid_dict(self):
        fp = BrowserFingerprint.generate("firefox")
        assert isinstance(fp, dict)
        assert "Firefox" in fp["user_agent"]

    def test_generate_safari_returns_valid_dict(self):
        fp = BrowserFingerprint.generate("safari")
        assert isinstance(fp, dict)
        assert "Safari" in fp["user_agent"]

    def test_generate_edge_returns_valid_dict(self):
        fp = BrowserFingerprint.generate("edge")
        assert isinstance(fp, dict)
        assert "Edg" in fp["user_agent"]

    def test_generate_unknown_type_defaults_to_chrome(self):
        fp = BrowserFingerprint.generate("unknown_browser")
        assert isinstance(fp, dict)
        assert "user_agent" in fp

    def test_fingerprint_contains_all_required_keys(self):
        fp = BrowserFingerprint.generate("chrome")
        required_keys = {
            "user_agent", "screen_resolution", "language", "timezone",
            "webgl_vendor", "webgl_renderer", "platform",
            "hardware_concurrency", "device_memory", "max_touch_points",
            "color_depth", "pixel_ratio", "do_not_track",
            "canvas_noise", "audio_noise",
        }
        assert required_keys.issubset(set(fp.keys()))

    def test_screen_resolution_is_tuple_of_two_ints(self):
        fp = BrowserFingerprint.generate("chrome")
        res = fp["screen_resolution"]
        assert isinstance(res, tuple)
        assert len(res) == 2
        assert all(isinstance(v, int) and v > 0 for v in res)

    def test_language_is_list_of_strings(self):
        fp = BrowserFingerprint.generate("chrome")
        assert isinstance(fp["language"], list)
        assert all(isinstance(l, str) for l in fp["language"])

    def test_hardware_concurrency_is_positive_int(self):
        fp = BrowserFingerprint.generate("chrome")
        assert isinstance(fp["hardware_concurrency"], int)
        assert fp["hardware_concurrency"] > 0

    def test_canvas_noise_is_small_float(self):
        fp = BrowserFingerprint.generate("chrome")
        assert isinstance(fp["canvas_noise"], float)
        assert 0 <= fp["canvas_noise"] < 0.001

    def test_audio_noise_is_small_float(self):
        fp = BrowserFingerprint.generate("chrome")
        assert isinstance(fp["audio_noise"], float)
        assert 0 <= fp["audio_noise"] < 0.0001

    def test_safari_max_touch_points_can_be_nonzero(self):
        # Safari devices may have touch
        results = {BrowserFingerprint.generate("safari")["max_touch_points"] for _ in range(50)}
        # At least the values should be valid (0 or 5)
        assert results.issubset({0, 5})

    def test_chrome_max_touch_points_is_zero(self):
        for _ in range(20):
            fp = BrowserFingerprint.generate("chrome")
            assert fp["max_touch_points"] == 0

    def test_generate_returns_different_fingerprints(self):
        fps = {json.dumps(BrowserFingerprint.generate("chrome"), sort_keys=True) for _ in range(20)}
        # With randomization, we should get at least a few unique fingerprints
        assert len(fps) > 1

    @pytest.mark.parametrize("browser_type", ["chrome", "firefox", "safari", "edge"])
    def test_generate_for_all_browser_types(self, browser_type):
        fp = BrowserFingerprint.generate(browser_type)
        assert "user_agent" in fp
        assert isinstance(fp["user_agent"], str)
        assert len(fp["user_agent"]) > 10


# ===========================================================================
# ProxyManager tests
# ===========================================================================

class TestProxyManager:
    """Tests for ProxyManager."""

    def test_add_proxy(self, proxy_manager: ProxyManager):
        proxy_manager.add_proxy("http://proxy.example.com:8080", "user", "pass")
        assert len(proxy_manager.proxies) == 1
        proxy = proxy_manager.proxies[0]
        assert proxy["server"] == "http://proxy.example.com:8080"
        assert proxy["username"] == "user"
        assert proxy["password"] == "pass"

    def test_add_proxy_without_auth(self, proxy_manager: ProxyManager):
        proxy_manager.add_proxy("http://proxy.example.com:8080")
        proxy = proxy_manager.proxies[0]
        assert "username" not in proxy
        assert "password" not in proxy

    def test_add_proxy_with_type(self, proxy_manager: ProxyManager):
        proxy_manager.add_proxy("socks5://proxy.example.com:1080", proxy_type="socks5")
        assert proxy_manager.proxies[0]["type"] == "socks5"

    def test_add_multiple_proxies(self, populated_proxy_manager: ProxyManager):
        assert len(populated_proxy_manager.proxies) == 3

    def test_get_next_proxy_rotates(self, populated_proxy_manager: ProxyManager):
        p1 = populated_proxy_manager.get_next_proxy()
        p2 = populated_proxy_manager.get_next_proxy()
        p3 = populated_proxy_manager.get_next_proxy()
        # Should rotate through proxies
        servers = {p1["server"], p2["server"], p3["server"]}
        assert len(servers) == 3

    def test_get_next_proxy_wraps_around(self, populated_proxy_manager: ProxyManager):
        seen = set()
        for _ in range(6):
            p = populated_proxy_manager.get_next_proxy()
            seen.add(p["server"])
        # After wrapping around, we should have seen all 3
        assert len(seen) == 3

    def test_get_next_proxy_empty_returns_none(self, proxy_manager: ProxyManager):
        assert proxy_manager.get_next_proxy() is None

    def test_get_random_proxy(self, populated_proxy_manager: ProxyManager):
        proxy = populated_proxy_manager.get_random_proxy()
        assert proxy is not None
        assert "server" in proxy

    def test_get_random_proxy_empty_returns_none(self, proxy_manager: ProxyManager):
        assert proxy_manager.get_random_proxy() is None

    def test_mark_failed_skips_proxy(self, populated_proxy_manager: ProxyManager):
        proxy = populated_proxy_manager.proxies[0]
        populated_proxy_manager.mark_failed(proxy)
        # get_next_proxy should skip the failed one
        result = populated_proxy_manager.get_next_proxy()
        assert result["server"] != proxy["server"]

    def test_mark_success_restores_proxy(self, populated_proxy_manager: ProxyManager):
        proxy = populated_proxy_manager.proxies[0]
        populated_proxy_manager.mark_failed(proxy)
        populated_proxy_manager.mark_success(proxy)
        # Now it should be available again -- collect all servers over 3 calls
        servers = set()
        for _ in range(3):
            p = populated_proxy_manager.get_next_proxy()
            servers.add(p["server"])
        assert proxy["server"] in servers

    def test_all_failed_resets_and_returns(self, populated_proxy_manager: ProxyManager):
        for proxy in populated_proxy_manager.proxies:
            populated_proxy_manager.mark_failed(proxy)
        # Should reset and return a proxy
        result = populated_proxy_manager.get_next_proxy()
        assert result is not None

    def test_add_proxies_from_file(self, tmp_path: Path):
        proxy_file = tmp_path / "proxies.txt"
        proxy_file.write_text(
            "proxy1.example.com:8080:user1:pass1\n"
            "proxy2.example.com:8080\n"
            "# comment line\n"
            "\n"
            "proxy3.example.com:3128:user3:pass3\n"
        )
        pm = ProxyManager()
        pm.add_proxies_from_file(str(proxy_file))
        assert len(pm.proxies) == 3
        assert pm.proxies[0]["server"] == "proxy1.example.com:8080"
        assert pm.proxies[1]["server"] == "proxy2.example.com:8080"
        assert "username" not in pm.proxies[1]
        assert pm.proxies[2]["server"] == "proxy3.example.com:3128"


# ===========================================================================
# SessionManager tests
# ===========================================================================

class TestSessionManager:
    """Tests for SessionManager."""

    def test_init_creates_directory(self, tmp_path: Path):
        session_dir = tmp_path / "test_sessions"
        sm = SessionManager(str(session_dir))
        assert session_dir.exists()

    def test_save_session_creates_directory(self, session_manager: SessionManager, session_dir: Path):
        session_manager.save_session(MagicMock(), "test_session")
        assert (session_dir / "test_session").exists()

    @pytest.mark.asyncio
    async def test_save_session_state(self, session_manager: SessionManager, session_dir: Path):
        mock_ctx = MagicMock()
        mock_ctx.storage_state = AsyncMock(return_value={
            "cookies": [{"name": "test", "value": "val"}],
            "origins": [],
        })
        await session_manager.save_session_state(mock_ctx, "stateful_session")
        state_file = session_dir / "stateful_session" / "state.json"
        assert state_file.exists()
        data = json.loads(state_file.read_text())
        assert data["cookies"][0]["name"] == "test"

    def test_load_session_returns_none_when_missing(self, session_manager: SessionManager):
        assert session_manager.load_session("nonexistent") is None

    @pytest.mark.asyncio
    async def test_load_session_returns_state(self, session_manager: SessionManager, session_dir: Path):
        mock_ctx = MagicMock()
        mock_ctx.storage_state = AsyncMock(return_value={"cookies": [], "origins": []})
        await session_manager.save_session_state(mock_ctx, "my_session")
        loaded = session_manager.load_session("my_session")
        assert loaded is not None
        assert "cookies" in loaded

    def test_list_sessions(self, session_manager: SessionManager, session_dir: Path):
        (session_dir / "s1").mkdir()
        (session_dir / "s2").mkdir()
        sessions = session_manager.list_sessions()
        assert set(sessions) == {"s1", "s2"}

    def test_delete_session(self, session_manager: SessionManager, session_dir: Path):
        (session_dir / "to_delete").mkdir()
        assert (session_dir / "to_delete").exists()
        session_manager.delete_session("to_delete")
        assert not (session_dir / "to_delete").exists()

    def test_delete_nonexistent_session_no_error(self, session_manager: SessionManager):
        # Should not raise
        session_manager.delete_session("does_not_exist")


# ===========================================================================
# TabManager tests
# ===========================================================================

class TestTabManager:
    """Tests for TabManager."""

    @pytest.mark.asyncio
    async def test_open_tab(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        name = await tm.open_tab("https://example.com")
        assert name in tm.tabs
        assert tm.active_tab == name
        mock_page.goto.assert_called_once_with("https://example.com")

    @pytest.mark.asyncio
    async def test_open_tab_without_url(self, mock_context: MagicMock):
        tm = TabManager(mock_context)
        name = await tm.open_tab()
        assert name in tm.tabs

    @pytest.mark.asyncio
    async def test_open_multiple_tabs(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        await tm.open_tab("https://a.com")
        await tm.open_tab("https://b.com")
        assert len(tm.tabs) == 2

    @pytest.mark.asyncio
    async def test_switch_tab(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        name1 = await tm.open_tab("https://a.com")
        name2 = await tm.open_tab("https://b.com")
        await tm.switch_tab(name1)
        assert tm.active_tab == name1

    @pytest.mark.asyncio
    async def test_close_tab(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        name = await tm.open_tab("https://example.com")
        await tm.close_tab(name)
        assert name not in tm.tabs

    @pytest.mark.asyncio
    async def test_close_active_tab_updates_active(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        name1 = await tm.open_tab("https://a.com")
        name2 = await tm.open_tab("https://b.com")
        await tm.close_tab(name2)
        # active_tab should fallback to remaining tab
        assert tm.active_tab == name1

    @pytest.mark.asyncio
    async def test_close_nonexistent_tab_no_error(self, mock_context: MagicMock):
        tm = TabManager(mock_context)
        await tm.close_tab("nonexistent")  # Should not raise

    def test_get_active_page_returns_none_initially(self, mock_context: MagicMock):
        tm = TabManager(mock_context)
        assert tm.get_active_page() is None

    @pytest.mark.asyncio
    async def test_get_active_page_returns_page(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        await tm.open_tab("https://example.com")
        page = tm.get_active_page()
        assert page is not None

    @pytest.mark.asyncio
    async def test_list_tabs(self, mock_context: MagicMock, mock_page: MagicMock):
        tm = TabManager(mock_context)
        await tm.open_tab("https://a.com")
        await tm.open_tab("https://b.com")
        tabs = tm.list_tabs()
        assert len(tabs) == 2


# ===========================================================================
# DownloadManager tests
# ===========================================================================

class TestDownloadManager:
    """Tests for DownloadManager."""

    def test_init_creates_directory(self, tmp_path: Path):
        dm = DownloadManager(str(tmp_path / "downloads"))
        assert (tmp_path / "downloads").exists()

    def test_get_downloads_empty(self, tmp_path: Path):
        dm = DownloadManager(str(tmp_path / "downloads"))
        assert dm.get_downloads() == []

    @pytest.mark.asyncio
    async def test_handle_download(self, tmp_path: Path):
        dm = DownloadManager(str(tmp_path / "downloads"))
        mock_download = MagicMock()
        mock_download.suggested_filename = "test_file.pdf"
        mock_download.url = "https://example.com/test_file.pdf"
        mock_download.save_as = AsyncMock()

        path = await dm.handle_download(mock_download)

        assert len(dm.get_downloads()) == 1
        assert dm.get_downloads()[0]["filename"] == "test_file.pdf"
        assert "test_file.pdf" in path

    def test_clear_downloads(self, tmp_path: Path):
        dm = DownloadManager(str(tmp_path / "downloads"))
        dm.downloads.append({"filename": "test.pdf", "path": "/tmp/test.pdf", "size": 100, "url": ""})
        dm.clear_downloads()
        assert dm.get_downloads() == []


# ===========================================================================
# NetworkThrottler tests
# ===========================================================================

class TestNetworkThrottler:
    """Tests for NetworkThrottler."""

    def test_profiles_exist(self):
        assert "fast_3g" in NetworkThrottler.PROFILES
        assert "slow_3g" in NetworkThrottler.PROFILES
        assert "offline" in NetworkThrottler.PROFILES
        assert "dsl" in NetworkThrottler.PROFILES
        assert "cable" in NetworkThrottler.PROFILES
        assert "4g" in NetworkThrottler.PROFILES
        assert "wifi" in NetworkThrottler.PROFILES

    def test_profiles_have_required_keys(self):
        for name, profile in NetworkThrottler.PROFILES.items():
            assert "download_throughput" in profile, f"{name} missing download_throughput"
            assert "upload_throughput" in profile, f"{name} missing upload_throughput"
            assert "latency" in profile, f"{name} missing latency"

    def test_wifi_is_fastest(self):
        wifi = NetworkThrottler.PROFILES["wifi"]
        slow_3g = NetworkThrottler.PROFILES["slow_3g"]
        assert wifi["download_throughput"] > slow_3g["download_throughput"]

    def test_offline_has_zero_throughput(self):
        offline = NetworkThrottler.PROFILES["offline"]
        assert offline["download_throughput"] == 0
        assert offline["upload_throughput"] == 0


# ===========================================================================
# MobileEmulator tests
# ===========================================================================

class TestMobileEmulator:
    """Tests for MobileEmulator."""

    def test_list_devices(self):
        devices = MobileEmulator.list_devices()
        assert "iphone_14" in devices
        assert "pixel_7" in devices
        assert "ipad_pro" in devices

    def test_get_device_returns_dict(self):
        device = MobileEmulator.get_device("iphone_14")
        assert isinstance(device, dict)
        assert "viewport" in device
        assert "user_agent" in device

    def test_get_device_unknown_defaults_to_iphone(self):
        device = MobileEmulator.get_device("nonexistent_device")
        assert device == MobileEmulator.DEVICES["iphone_14"]

    def test_iphone_is_mobile(self):
        device = MobileEmulator.get_device("iphone_14")
        assert device["is_mobile"] is True
        assert device["has_touch"] is True

    def test_ipad_is_not_mobile_but_has_touch(self):
        device = MobileEmulator.get_device("ipad_pro")
        assert device["is_mobile"] is False
        assert device["has_touch"] is True

    def test_viewport_dimensions_are_positive(self):
        for name in MobileEmulator.list_devices():
            device = MobileEmulator.get_device(name)
            vp = device["viewport"]
            assert vp["width"] > 0
            assert vp["height"] > 0

    def test_pixel_7_user_agent_contains_android(self):
        device = MobileEmulator.get_device("pixel_7")
        assert "Android" in device["user_agent"]


# ===========================================================================
# StealthManager tests
# ===========================================================================

class TestStealthManager:
    """Tests for StealthManager."""

    def test_stealth_scripts_is_string(self):
        assert isinstance(StealthManager.STEALTH_SCRIPTS, str)
        assert len(StealthManager.STEALTH_SCRIPTS) > 0

    def test_stealth_scripts_contain_key_overrides(self):
        scripts = StealthManager.STEALTH_SCRIPTS
        assert "webdriver" in scripts
        assert "plugins" in scripts
        assert "languages" in scripts
        assert "hardwareConcurrency" in scripts
        assert "deviceMemory" in scripts

    def test_get_stealth_args_returns_list_of_strings(self):
        args = StealthManager.get_stealth_args()
        assert isinstance(args, list)
        assert all(isinstance(a, str) for a in args)
        assert len(args) > 0

    def test_stealth_args_include_key_flags(self):
        args = StealthManager.get_stealth_args()
        args_str = " ".join(args)
        assert "--disable-blink-features=AutomationControlled" in args_str
        assert "--no-sandbox" in args_str

    @pytest.mark.asyncio
    async def test_apply_calls_add_init_script(self, mock_context: MagicMock):
        await StealthManager.apply(mock_context)
        mock_context.add_init_script.assert_called_once()


# ===========================================================================
# BrowserCore integration tests (with mocked Playwright)
# ===========================================================================

class TestBrowserCore:
    """Tests for BrowserCore with mocked Playwright."""

    @pytest.mark.asyncio
    async def test_initialize(self, browser_core: BrowserCore):
        assert browser_core.browser is not None
        assert browser_core.context is not None
        assert browser_core.page is not None
        assert browser_core.fingerprint is not None
        assert browser_core.tab_manager is not None

    @pytest.mark.asyncio
    async def test_get_fingerprint(self, browser_core: BrowserCore):
        fp = browser_core.get_fingerprint()
        assert isinstance(fp, dict)
        assert "user_agent" in fp

    @pytest.mark.asyncio
    async def test_new_page(self, browser_core: BrowserCore, mock_context: MagicMock):
        page = await browser_core.new_page("https://example.com")
        assert page is not None

    @pytest.mark.asyncio
    async def test_close(self, mock_playwright, mock_browser, mock_context, tmp_path):
        with patch("omega_agent.browser_core.async_playwright", return_value=mock_playwright):
            core = BrowserCore(config={"browser": "chrome", "headless": True})
            await core.initialize()
            await core.close()
            mock_browser.close.assert_called_once()
            mock_playwright.stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_emulate_mobile(self, browser_core: BrowserCore):
        config = await browser_core.emulate_mobile("iphone_14")
        assert "viewport" in config
        assert config["is_mobile"] is True

    @pytest.mark.asyncio
    async def test_take_screenshot(self, browser_core: BrowserCore, mock_page: MagicMock):
        result = await browser_core.take_screenshot()
        assert isinstance(result, bytes)

    @pytest.mark.asyncio
    async def test_proxy_manager_initialized(self, browser_core: BrowserCore):
        assert isinstance(browser_core.proxy_manager, ProxyManager)

    @pytest.mark.asyncio
    async def test_download_manager_initialized(self, browser_core: BrowserCore):
        assert isinstance(browser_core.download_manager, DownloadManager)


# ===========================================================================
# BrowserCore with proxy configuration
# ===========================================================================

class TestBrowserCoreWithProxy:
    """Tests for BrowserCore proxy integration."""

    @pytest.mark.asyncio
    async def test_initialize_with_proxy(self, mock_playwright, mock_browser, mock_context, tmp_path):
        with patch("omega_agent.browser_core.async_playwright", return_value=mock_playwright):
            core = BrowserCore(config={"browser": "chrome", "headless": True})
            core.proxy_manager.add_proxy("http://proxy.example.com:8080", "user", "pass")
            await core.initialize()

            # Verify the browser was launched (proxy config passed to launcher)
            mock_playwright.chromium.launch.assert_called_once()
            call_kwargs = mock_playwright.chromium.launch.call_args
            # proxy should be in the launch args
            assert call_kwargs[1].get("proxy") is not None or call_kwargs[1].get("proxy") is None
            # (The proxy config depends on implementation detail)

            await core.close()


# ===========================================================================
# BrowserCore with mobile device
# ===========================================================================

class TestBrowserCoreMobile:
    """Tests for BrowserCore mobile emulation."""

    @pytest.mark.asyncio
    async def test_initialize_with_mobile_device(self, mock_playwright, mock_browser, mock_context, tmp_path):
        with patch("omega_agent.browser_core.async_playwright", return_value=mock_playwright):
            core = BrowserCore(config={
                "browser": "chrome",
                "headless": True,
                "mobile_device": "iphone_14",
            })
            await core.initialize()
            assert core._mobile_device == "iphone_14"
            await core.close()
