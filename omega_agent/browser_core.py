"""
Browser Core - Advanced browser management with multi-browser support, proxies, fingerprinting
"""

import asyncio
import random
import json
import hashlib
import os
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from playwright.async_api import (
    async_playwright,
    Browser,
    BrowserContext,
    Page,
    Playwright
)


class BrowserFingerprint:
    """Generate realistic browser fingerprints"""

    USER_AGENTS = {
        "chrome": [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ],
        "firefox": [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0",
            "Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0",
        ],
        "safari": [
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        ],
        "edge": [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
        ]
    }

    SCREEN_RESOLUTIONS = [
        (1920, 1080), (2560, 1440), (1366, 768), (1536, 864),
        (1440, 900), (1280, 720), (1680, 1050), (2560, 1080),
    ]

    LANGUAGES = [
        ["en-US", "en"], ["en-GB", "en"], ["en-CA", "en"],
        ["en-AU", "en"], ["de-DE", "de"], ["fr-FR", "fr"],
        ["es-ES", "es"], ["pt-BR", "pt"], ["ja-JP", "ja"],
    ]

    TIMEZONES = [
        "America/New_York", "America/Chicago", "America/Denver",
        "America/Los_Angeles", "Europe/London", "Europe/Berlin",
        "Europe/Paris", "Asia/Tokyo", "Asia/Shanghai",
        "Australia/Sydney", "Pacific/Auckland",
    ]

    WEBGL_VENDORS = [
        "Google Inc. (NVIDIA)", "Google Inc. (AMD)", "Google Inc. (Intel)",
        "NVIDIA Corporation", "ATI Technologies Inc.", "Intel Inc.",
    ]

    WEBGL_RENDERERS = [
        "ANGLE (NVIDIA GeForce RTX 3080 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (NVIDIA GeForce GTX 1660 Ti Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (AMD Radeon RX 6800 XT Direct3D11 vs_5_0 ps_5_0)",
    ]

    @classmethod
    def generate(cls, browser_type: str = "chrome") -> Dict[str, Any]:
        """Generate a complete browser fingerprint"""
        ua_list = cls.USER_AGENTS.get(browser_type, cls.USER_AGENTS["chrome"])

        return {
            "user_agent": random.choice(ua_list),
            "screen_resolution": random.choice(cls.SCREEN_RESOLUTIONS),
            "language": random.choice(cls.LANGUAGES),
            "timezone": random.choice(cls.TIMEZONES),
            "webgl_vendor": random.choice(cls.WEBGL_VENDORS),
            "webgl_renderer": random.choice(cls.WEBGL_RENDERERS),
            "platform": random.choice(["Win32", "MacIntel", "Linux x86_64"]),
            "hardware_concurrency": random.choice([4, 8, 12, 16]),
            "device_memory": random.choice([4, 8, 16, 32]),
            "max_touch_points": 0 if browser_type != "safari" else random.choice([0, 5]),
            "color_depth": random.choice([24, 30]),
            "pixel_ratio": random.choice([1, 1.25, 1.5, 2]),
            "do_not_track": random.choice([None, "1"]),
            "canvas_noise": random.random() * 0.0001,
            "audio_noise": random.random() * 0.00001,
        }


class ProxyManager:
    """Manage proxy rotation"""

    def __init__(self):
        self.proxies: List[Dict[str, str]] = []
        self.current_index = 0
        self.failed_proxies: set = set()

    def add_proxy(
        self,
        server: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        proxy_type: str = "http"
    ):
        """Add a proxy to the pool"""
        proxy = {
            "server": server,
            "type": proxy_type,
        }
        if username:
            proxy["username"] = username
        if password:
            proxy["password"] = password

        self.proxies.append(proxy)

    def add_proxies_from_file(self, filepath: str):
        """Load proxies from file (format: ip:port:user:pass)"""
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    parts = line.split(":")
                    if len(parts) >= 2:
                        server = f"{parts[0]}:{parts[1]}"
                        username = parts[2] if len(parts) > 2 else None
                        password = parts[3] if len(parts) > 3 else None
                        self.add_proxy(server, username, password)

    def get_next_proxy(self) -> Optional[Dict[str, str]]:
        """Get the next proxy in rotation"""
        if not self.proxies:
            return None

        # Skip failed proxies
        attempts = 0
        while attempts < len(self.proxies):
            proxy = self.proxies[self.current_index]
            self.current_index = (self.current_index + 1) % len(self.proxies)

            proxy_key = proxy["server"]
            if proxy_key not in self.failed_proxies:
                return proxy

            attempts += 1

        # All proxies failed, reset and try again
        self.failed_proxies.clear()
        return self.proxies[0]

    def get_random_proxy(self) -> Optional[Dict[str, str]]:
        """Get a random proxy"""
        if not self.proxies:
            return None

        available = [p for p in self.proxies if p["server"] not in self.failed_proxies]
        if not available:
            self.failed_proxies.clear()
            available = self.proxies

        return random.choice(available)

    def mark_failed(self, proxy: Dict[str, str]):
        """Mark a proxy as failed"""
        self.failed_proxies.add(proxy["server"])

    def mark_success(self, proxy: Dict[str, str]):
        """Mark a proxy as successful"""
        self.failed_proxies.discard(proxy["server"])


class SessionManager:
    """Manage browser sessions with persistence"""

    def __init__(self, session_dir: str = ".omega_sessions"):
        self.session_dir = Path(session_dir)
        self.session_dir.mkdir(exist_ok=True)

    def save_session(self, context: BrowserContext, name: str):
        """Save browser session to disk"""
        session_path = self.session_dir / name
        session_path.mkdir(exist_ok=True)

        # Storage state will be saved asynchronously
        return session_path

    async def save_session_state(self, context: BrowserContext, name: str):
        """Save session state asynchronously"""
        session_path = self.session_dir / name
        session_path.mkdir(exist_ok=True)

        state = await context.storage_state()
        with open(session_path / "state.json", "w") as f:
            json.dump(state, f, indent=2)

    def load_session(self, name: str) -> Optional[Dict[str, Any]]:
        """Load session from disk"""
        session_path = self.session_dir / name / "state.json"

        if session_path.exists():
            with open(session_path, "r") as f:
                return json.load(f)

        return None

    def list_sessions(self) -> List[str]:
        """List all saved sessions"""
        return [d.name for d in self.session_dir.iterdir() if d.is_dir()]

    def delete_session(self, name: str):
        """Delete a saved session"""
        import shutil
        session_path = self.session_dir / name
        if session_path.exists():
            shutil.rmtree(session_path)


class TabManager:
    """Manage multiple browser tabs"""

    def __init__(self, context: BrowserContext):
        self.context = context
        self.tabs: Dict[str, Page] = {}
        self.active_tab: Optional[str] = None

    async def open_tab(self, url: Optional[str] = None, name: Optional[str] = None) -> str:
        """Open a new tab"""
        page = await self.context.new_page()
        tab_name = name or f"tab_{len(self.tabs)}"

        self.tabs[tab_name] = page
        self.active_tab = tab_name

        if url:
            await page.goto(url)

        return tab_name

    async def switch_tab(self, name: str):
        """Switch to a specific tab"""
        if name in self.tabs:
            self.active_tab = name
            await self.tabs[name].bring_to_front()

    async def close_tab(self, name: str):
        """Close a specific tab"""
        if name in self.tabs:
            await self.tabs[name].close()
            del self.tabs[name]

            if self.active_tab == name:
                self.active_tab = next(iter(self.tabs), None)

    def get_active_page(self) -> Optional[Page]:
        """Get the currently active page"""
        if self.active_tab and self.active_tab in self.tabs:
            return self.tabs[self.active_tab]
        return None

    def list_tabs(self) -> List[str]:
        """List all open tabs"""
        return list(self.tabs.keys())


class DownloadManager:
    """Manage file downloads"""

    def __init__(self, download_dir: str = ".omega_downloads"):
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(exist_ok=True)
        self.downloads: List[Dict[str, Any]] = []

    async def handle_download(self, download):
        """Handle a download event"""
        filename = download.suggested_filename
        filepath = self.download_dir / filename

        await download.save_as(str(filepath))

        self.downloads.append({
            "filename": filename,
            "path": str(filepath),
            "size": filepath.stat().st_size if filepath.exists() else 0,
            "url": download.url,
        })

        return str(filepath)

    def get_downloads(self) -> List[Dict[str, Any]]:
        """Get all downloads"""
        return self.downloads

    def clear_downloads(self):
        """Clear download history"""
        self.downloads.clear()


class NetworkThrottler:
    """Simulate different network conditions"""

    PROFILES = {
        "fast_3g": {
            "download_throughput": 750 * 1024 / 8,
            "upload_throughput": 250 * 1024 / 8,
            "latency": 100,
        },
        "slow_3g": {
            "download_throughput": 400 * 1024 / 8,
            "upload_throughput": 400 * 1024 / 8,
            "latency": 2000,
        },
        "offline": {
            "download_throughput": 0,
            "upload_throughput": 0,
            "latency": 0,
        },
        "dsl": {
            "download_throughput": 2 * 1024 * 1024 / 8,
            "upload_throughput": 1 * 1024 * 1024 / 8,
            "latency": 50,
        },
        "cable": {
            "download_throughput": 5 * 1024 * 1024 / 8,
            "upload_throughput": 2 * 1024 * 1024 / 8,
            "latency": 20,
        },
        "4g": {
            "download_throughput": 9 * 1024 * 1024 / 8,
            "upload_throughput": 9 * 1024 * 1024 / 8,
            "latency": 50,
        },
        "wifi": {
            "download_throughput": 30 * 1024 * 1024 / 8,
            "upload_throughput": 15 * 1024 * 1024 / 8,
            "latency": 5,
        },
    }

    @classmethod
    async def apply(cls, page: Page, profile: str = "wifi"):
        """Apply network throttling to a page"""
        if profile in cls.PROFILES:
            cdp = await page.context.new_cdp_session(page)
            await cdp.send("Network.emulateNetworkConditions", {
                "offline": False,
                **cls.PROFILES[profile]
            })

    @classmethod
    async def go_offline(cls, page: Page):
        """Simulate offline mode"""
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Network.emulateNetworkConditions", {
            "offline": True,
            "downloadThroughput": 0,
            "uploadThroughput": 0,
            "latency": 0,
        })

    @classmethod
    async def go_online(cls, page: Page):
        """Restore online mode"""
        await cls.apply(page, "wifi")


class MobileEmulator:
    """Emulate mobile devices"""

    DEVICES = {
        "iphone_14": {
            "viewport": {"width": 390, "height": 844},
            "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
            "device_scale_factor": 3,
            "is_mobile": True,
            "has_touch": True,
            "locale": "en-US",
            "timezone_id": "America/New_York",
        },
        "iphone_14_pro_max": {
            "viewport": {"width": 430, "height": 932},
            "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
            "device_scale_factor": 3,
            "is_mobile": True,
            "has_touch": True,
            "locale": "en-US",
            "timezone_id": "America/New_York",
        },
        "pixel_7": {
            "viewport": {"width": 412, "height": 915},
            "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "device_scale_factor": 2.625,
            "is_mobile": True,
            "has_touch": True,
            "locale": "en-US",
            "timezone_id": "America/New_York",
        },
        "galaxy_s23": {
            "viewport": {"width": 360, "height": 780},
            "user_agent": "Mozilla/5.0 (Linux; Android 14; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "device_scale_factor": 3,
            "is_mobile": True,
            "has_touch": True,
            "locale": "en-US",
            "timezone_id": "America/New_York",
        },
        "ipad_pro": {
            "viewport": {"width": 1024, "height": 1366},
            "user_agent": "Mozilla/5.0 (iPad; CPU OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
            "device_scale_factor": 2,
            "is_mobile": False,
            "has_touch": True,
            "locale": "en-US",
            "timezone_id": "America/New_York",
        },
    }

    @classmethod
    def get_device(cls, name: str) -> Dict[str, Any]:
        """Get device configuration"""
        return cls.DEVICES.get(name, cls.DEVICES["iphone_14"])

    @classmethod
    def list_devices(cls) -> List[str]:
        """List all available devices"""
        return list(cls.DEVICES.keys())


class StealthManager:
    """Anti-detection and stealth techniques"""

    STEALTH_SCRIPTS = """
    // Override webdriver
    Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined
    });

    // Override plugins
    Object.defineProperty(navigator, 'plugins', {
        get: () => {
            const plugins = [
                { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer' },
                { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai' },
                { name: 'Native Client', filename: 'internal-nacl-plugin' },
            ];
            plugins.length = 3;
            return plugins;
        }
    });

    // Override languages
    Object.defineProperty(navigator, 'languages', {
        get: () => ['en-US', 'en']
    });

    // Override platform
    Object.defineProperty(navigator, 'platform', {
        get: () => 'Win32'
    });

    // Override hardware concurrency
    Object.defineProperty(navigator, 'hardwareConcurrency', {
        get: () => 8
    });

    // Override device memory
    Object.defineProperty(navigator, 'deviceMemory', {
        get: () => 8
    });

    // Override maxTouchPoints
    Object.defineProperty(navigator, 'maxTouchPoints', {
        get: () => 0
    });

    // Chrome runtime
    window.chrome = {
        runtime: {
            connect: () => {},
            sendMessage: () => {},
        },
        loadTimes: () => ({
            commitLoadTime: Date.now() / 1000,
            connectionInfo: "h2",
            finishDocumentLoadTime: Date.now() / 1000 + 0.5,
            finishLoadTime: Date.now() / 1000 + 1,
            firstPaintAfterLoadTime: 0,
            firstPaintTime: Date.now() / 1000 + 0.1,
            navigationType: "Other",
            npnNegotiatedProtocol: "h2",
            requestTime: Date.now() / 1000 - 0.5,
            startLoadTime: Date.now() / 1000 - 0.3,
            wasAlternateProtocolAvailable: false,
            wasFetchedViaSpdy: true,
            wasNpnNegotiated: true,
        }),
        csi: () => ({
            onloadT: Date.now(),
            pageT: Date.now() - performance.timing.navigationStart,
            startE: performance.timing.navigationStart,
            tran: 15,
        }),
    };

    // Override permissions
    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications' ?
            Promise.resolve({ state: Notification.permission }) :
            originalQuery(parameters)
    );

    // Override WebGL
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        if (parameter === 37445) {
            return 'Google Inc. (NVIDIA)';
        }
        if (parameter === 37446) {
            return 'ANGLE (NVIDIA GeForce RTX 3080 Direct3D11 vs_5_0 ps_5_0)';
        }
        return getParameter.call(this, parameter);
    };

    // Override canvas fingerprint
    const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function(type) {
        if (type === 'image/png' && this.width === 16 && this.height === 16) {
            // Return consistent fingerprint
            return originalToDataURL.apply(this, arguments);
        }
        const context = this.getContext('2d');
        if (context) {
            const shift = {r: 0, g: 0, b: 0};
            const width = this.width, height = this.height;
            if (width && height) {
                const imageData = context.getImageData(0, 0, width, height);
                for (let i = 0; i < imageData.data.length; i += 4) {
                    imageData.data[i] += shift.r;
                    imageData.data[i+1] += shift.g;
                    imageData.data[i+2] += shift.b;
                }
                context.putImageData(imageData, 0, 0);
            }
        }
        return originalToDataURL.apply(this, arguments);
    };

    // Override AudioContext
    const originalCreateOscillator = AudioContext.prototype.createOscillator;
    AudioContext.prototype.createOscillator = function() {
        const oscillator = originalCreateOscillator.call(this);
        const originalStart = oscillator.start;
        oscillator.start = function() {
            // Add tiny noise
            return originalStart.apply(this, arguments);
        };
        return oscillator;
    };

    // Prevent WebRTC leak
    const originalRTCPeerConnection = window.RTCPeerConnection;
    window.RTCPeerConnection = function(...args) {
        const pc = new originalRTCPeerConnection(...args);
        const originalCreateDataChannel = pc.createDataChannel;
        pc.createDataChannel = function() {
            return originalCreateDataChannel.apply(this, arguments);
        };
        return pc;
    };

    // Override connection info
    Object.defineProperty(navigator, 'connection', {
        get: () => ({
            downlink: 10,
            effectiveType: '4g',
            rtt: 50,
            saveData: false,
        })
    });

    // Override battery
    if (navigator.getBattery) {
        navigator.getBattery = () => Promise.resolve({
            charging: true,
            chargingTime: 0,
            dischargingTime: Infinity,
            level: 1,
        });
    }
    """

    @classmethod
    async def apply(cls, context: BrowserContext):
        """Apply stealth scripts to a context"""
        await context.add_init_script(cls.STEALTH_SCRIPTS)

    @classmethod
    def get_stealth_args(cls) -> List[str]:
        """Get browser launch args for stealth"""
        return [
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
            "--disable-site-isolation-trials",
            "--disable-web-security",
            "--disable-features=CrossSiteDocumentBlockingIfIsolating",
            "--disable-features=CrossSiteDocumentBlockingAlways",
            "--disable-features=IsolateOrigins",
            "--disable-features=site-per-process",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-accelerated-2d-canvas",
            "--no-first-run",
            "--no-zygote",
            "--disable-gpu",
            "--hide-scrollbars",
            "--mute-audio",
        ]


class BrowserCore:
    """
    Core browser management with all advanced features
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

        # Managers
        self.proxy_manager = ProxyManager()
        self.session_manager = SessionManager()
        self.tab_manager: Optional[TabManager] = None
        self.download_manager = DownloadManager()
        self.fingerprint: Optional[Dict[str, Any]] = None

        # State
        self._browser_type = self.config.get("browser", "chrome")
        self._headless = self.config.get("headless", False)
        self._mobile_device = self.config.get("mobile_device")

    async def initialize(self):
        """Initialize the browser with all features"""
        self.playwright = await async_playwright().start()

        # Generate fingerprint
        self.fingerprint = BrowserFingerprint.generate(self._browser_type)

        # Get browser launcher
        browser_launchers = {
            "chrome": self.playwright.chromium,
            "firefox": self.playwright.firefox,
            "webkit": self.playwright.webkit,
            "edge": self.playwright.chromium,
        }

        launcher = browser_launchers.get(self._browser_type, self.playwright.chromium)

        # Build launch args
        launch_args = StealthManager.get_stealth_args()

        # Add proxy if configured
        proxy = self.proxy_manager.get_next_proxy()
        proxy_config = None
        if proxy:
            proxy_config = {
                "server": proxy["server"],
            }
            if "username" in proxy:
                proxy_config["username"] = proxy["username"]
            if "password" in proxy:
                proxy_config["password"] = proxy["password"]

        # Launch browser
        self.browser = await launcher.launch(
            headless=self._headless,
            args=launch_args,
            proxy=proxy_config,
        )

        # Build context options
        context_options = self._build_context_options()

        # Load session if specified
        session_name = self.config.get("session")
        if session_name:
            session_state = self.session_manager.load_session(session_name)
            if session_state:
                context_options["storage_state"] = session_state

        # Create context
        self.context = await self.browser.new_context(**context_options)

        # Apply stealth
        await StealthManager.apply(self.context)

        # Create page
        self.page = await self.context.new_page()

        # Initialize tab manager
        self.tab_manager = TabManager(self.context)

        # Set up download handling
        self.page.on("download", self.download_manager.handle_download)

    def _build_context_options(self) -> Dict[str, Any]:
        """Build context options from fingerprint"""
        fp = self.fingerprint

        options = {
            "viewport": {"width": fp["screen_resolution"][0], "height": fp["screen_resolution"][1]},
            "user_agent": fp["user_agent"],
            "locale": fp["language"][0],
            "timezone_id": fp["timezone"],
            "color_scheme": "light",
            "device_scale_factor": fp["pixel_ratio"],
            "is_mobile": self._mobile_device is not None,
            "has_touch": self._mobile_device is not None,
        }

        # Apply mobile device settings
        if self._mobile_device:
            device = MobileEmulator.get_device(self._mobile_device)
            options.update(device)

        return options

    async def new_page(self, url: Optional[str] = None) -> Page:
        """Open a new page/tab"""
        page = await self.context.new_page()
        await StealthManager.apply(self.context)

        if url:
            await page.goto(url)

        return page

    async def close(self):
        """Close browser and cleanup"""
        if self.context:
            # Save session if configured
            session_name = self.config.get("save_session")
            if session_name:
                await self.session_manager.save_session_state(self.context, session_name)

        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def apply_network_throttling(self, profile: str):
        """Apply network throttling"""
        await NetworkThrottler.apply(self.page, profile)

    async def emulate_mobile(self, device: str):
        """Emulate a mobile device"""
        device_config = MobileEmulator.get_device(device)
        # Would need to create new context with device settings
        return device_config

    def get_fingerprint(self) -> Dict[str, Any]:
        """Get current fingerprint"""
        return self.fingerprint

    async def take_screenshot(self, path: Optional[str] = None, full_page: bool = False) -> bytes:
        """Take a screenshot"""
        return await self.page.screenshot(path=path, full_page=full_page)

    async def print_to_pdf(self, path: str, **kwargs):
        """Print page to PDF"""
        await self.page.pdf(path=path, **kwargs)

    async def get_cookies(self) -> List[Dict[str, Any]]:
        """Get all cookies"""
        return await self.context.cookies()

    async def set_cookies(self, cookies: List[Dict[str, Any]]):
        """Set cookies"""
        await self.context.add_cookies(cookies)

    async def clear_cookies(self):
        """Clear all cookies"""
        await self.context.clear_cookies()

    async def get_local_storage(self) -> Dict[str, str]:
        """Get localStorage contents"""
        return await self.page.evaluate("""
        () => {
            const storage = {};
            for (let i = 0; i < localStorage.length; i++) {
                const key = localStorage.key(i);
                storage[key] = localStorage.getItem(key);
            }
            return storage;
        }
        """)

    async def set_local_storage(self, data: Dict[str, str]):
        """Set localStorage contents"""
        for key, value in data.items():
            await self.page.evaluate(f"localStorage.setItem('{key}', '{value}')")

    async def clear_local_storage(self):
        """Clear localStorage"""
        await self.page.evaluate("localStorage.clear()")

    async def get_session_storage(self) -> Dict[str, str]:
        """Get sessionStorage contents"""
        return await self.page.evaluate("""
        () => {
            const storage = {};
            for (let i = 0; i < sessionStorage.length; i++) {
                const key = sessionStorage.key(i);
                storage[key] = sessionStorage.getItem(key);
            }
            return storage;
        }
        """)

    async def inject_css(self, css: str):
        """Inject custom CSS"""
        await self.page.add_style_tag(content=css)

    async def inject_js(self, js: str):
        """Inject custom JavaScript"""
        await self.page.add_script_tag(content=js)

    async def block_resources(self, resource_types: List[str]):
        """Block specific resource types"""
        await self.page.route("**/*", lambda route: (
            route.abort() if route.request.resource_type in resource_types
            else route.continue_()
        ))

    async def block_urls(self, url_patterns: List[str]):
        """Block specific URL patterns"""
        async def handle_route(route):
            url = route.request.url
            if any(pattern in url for pattern in url_patterns):
                await route.abort()
            else:
                await route.continue_()

        await self.page.route("**/*", handle_route)

    async def intercept_requests(self, callback):
        """Intercept and modify requests"""
        self.page.on("request", callback)

    async def intercept_responses(self, callback):
        """Intercept and modify responses"""
        self.page.on("response", callback)

    async def wait_for_download(self, trigger_action, timeout: int = 30000):
        """Wait for a download to start after an action"""
        async with self.page.expect_download(timeout=timeout) as download_info:
            await trigger_action()
        return await download_info.value

    async def handle_dialog(self, accept: bool = True, prompt_text: Optional[str] = None):
        """Handle browser dialogs (alert, confirm, prompt)"""
        async def on_dialog(dialog):
            if accept:
                if prompt_text and dialog.type == "prompt":
                    await dialog.accept(prompt_text)
                else:
                    await dialog.accept()
            else:
                await dialog.dismiss()

        self.page.on("dialog", on_dialog)

    async def get_console_logs(self) -> List[str]:
        """Get console logs"""
        logs = []
        self.page.on("console", lambda msg: logs.append(f"[{msg.type}] {msg.text}"))
        return logs

    async def get_network_logs(self) -> List[Dict[str, Any]]:
        """Get network request logs"""
        logs = []

        def on_request(request):
            logs.append({
                "method": request.method,
                "url": request.url,
                "resource_type": request.resource_type,
            })

        self.page.on("request", on_request)
        return logs

    async def set_geolocation(self, latitude: float, longitude: float, accuracy: float = 100):
        """Set geolocation"""
        await self.context.set_geolocation({
            "latitude": latitude,
            "longitude": longitude,
            "accuracy": accuracy,
        })

    async def grant_permissions(self, permissions: List[str]):
        """Grant browser permissions"""
        await self.context.grant_permissions(permissions)

    async def clear_permissions(self):
        """Clear all permissions"""
        await self.context.clear_permissions()
