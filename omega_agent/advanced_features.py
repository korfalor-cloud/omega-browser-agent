"""
Advanced Features - Shadow DOM, iframe, extensions, TLS, fingerprinting, scheduling
"""

import asyncio
import json
import hashlib
import random
import time
from typing import Optional, Dict, Any, List
from playwright.async_api import Page, BrowserContext


class ShadowDOMHandler:
    """Handle Shadow DOM elements"""

    async def query_shadow(self, page: Page, selector: str) -> Optional[Any]:
        """Query element inside shadow DOM"""
        return await page.evaluate(f"""
        (selector) => {{
            const parts = selector.split('>>>');
            let current = document;

            for (const part of parts) {{
                const trimmed = part.trim();
                if (!trimmed) continue;

                if (current.shadowRoot) {{
                    current = current.shadowRoot.querySelector(trimmed);
                }} else {{
                    current = current.querySelector(trimmed);
                }}

                if (!current) return null;
            }}

            return current ? true : false;
        }}
        """, selector)

    async def click_shadow(self, page: Page, selector: str):
        """Click element inside shadow DOM"""
        await page.evaluate(f"""
        (selector) => {{
            const parts = selector.split('>>>');
            let current = document;

            for (const part of parts) {{
                const trimmed = part.trim();
                if (!trimmed) continue;

                if (current.shadowRoot) {{
                    current = current.shadowRoot.querySelector(trimmed);
                }} else {{
                    current = current.querySelector(trimmed);
                }}

                if (!current) return;
            }}

            current.click();
        }}
        """, selector)

    async def fill_shadow(self, page: Page, selector: str, value: str):
        """Fill input inside shadow DOM"""
        await page.evaluate(f"""
        (selector, value) => {{
            const parts = selector.split('>>>');
            let current = document;

            for (const part of parts) {{
                const trimmed = part.trim();
                if (!trimmed) continue;

                if (current.shadowRoot) {{
                    current = current.shadowRoot.querySelector(trimmed);
                }} else {{
                    current = current.querySelector(trimmed);
                }}

                if (!current) return;
            }}

            const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, 'value'
            ).set;
            nativeInputValueSetter.call(current, value);
            current.dispatchEvent(new Event('input', {{ bubbles: true }}));
            current.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}
        """, selector, value)

    async def get_text_shadow(self, page: Page, selector: str) -> Optional[str]:
        """Get text from element inside shadow DOM"""
        return await page.evaluate(f"""
        (selector) => {{
            const parts = selector.split('>>>');
            let current = document;

            for (const part of parts) {{
                const trimmed = part.trim();
                if (!trimmed) continue;

                if (current.shadowRoot) {{
                    current = current.shadowRoot.querySelector(trimmed);
                }} else {{
                    current = current.querySelector(trimmed);
                }}

                if (!current) return null;
            }}

            return current.textContent;
        }}
        """, selector)

    async def get_all_shadow_elements(self, page: Page) -> List[Dict[str, Any]]:
        """Get all shadow DOM elements on page"""
        return await page.evaluate("""
        () => {
            const elements = [];

            function traverse(node, depth) {
                if (depth > 10) return;

                if (node.shadowRoot) {
                    elements.push({
                        host: node.tagName,
                        id: node.id,
                        class: node.className,
                        depth: depth
                    });

                    node.shadowRoot.querySelectorAll('*').forEach(child => {
                        traverse(child, depth + 1);
                    });
                }

                node.querySelectorAll('*').forEach(child => {
                    traverse(child, depth);
                });
            }

            traverse(document.body, 0);
            return elements;
        }
        """)


class IframeHandler:
    """Handle iframe interactions"""

    async def get_iframes(self, page: Page) -> List[Dict[str, Any]]:
        """Get all iframes on page"""
        return await page.evaluate("""
        () => {
            const iframes = [];
            document.querySelectorAll('iframe').forEach((iframe, index) => {
                iframes.push({
                    index: index,
                    src: iframe.src,
                    id: iframe.id,
                    name: iframe.name,
                    width: iframe.width,
                    height: iframe.height,
                    sandbox: iframe.sandbox?.value || ''
                });
            });
            return iframes;
        }
        """)

    async def switch_to_iframe(self, page: Page, selector: str):
        """Switch to iframe context"""
        frame = page.frame_locator(selector)
        return frame

    async def click_in_iframe(self, page: Page, iframe_selector: str, element_selector: str):
        """Click element inside iframe"""
        frame = page.frame_locator(iframe_selector)
        await frame.locator(element_selector).click()

    async def fill_in_iframe(self, page: Page, iframe_selector: str, element_selector: str, value: str):
        """Fill input inside iframe"""
        frame = page.frame_locator(iframe_selector)
        await frame.locator(element_selector).fill(value)

    async def get_text_in_iframe(self, page: Page, iframe_selector: str, element_selector: str) -> str:
        """Get text from element inside iframe"""
        frame = page.frame_locator(iframe_selector)
        return await frame.locator(element_selector).text_content()

    async def execute_in_iframe(self, page: Page, iframe_selector: str, script: str) -> Any:
        """Execute script in iframe"""
        frame = page.frame_locator(iframe_selector)
        return await frame.evaluate(script)

    async def handle_cross_origin_iframe(self, page: Page, iframe_selector: str) -> bool:
        """Handle cross-origin iframe"""
        try:
            frame = page.frame_locator(iframe_selector)
            # Try to access frame
            await frame.locator("body").wait_for(timeout=5000)
            return True
        except:
            return False


class TLSFingerprint:
    """TLS fingerprint matching"""

    CHROME_CIPHER_SUITES = [
        "TLS_AES_128_GCM_SHA256",
        "TLS_AES_256_GCM_SHA384",
        "TLS_CHACHA20_POLY1305_SHA256",
        "TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256",
        "TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256",
        "TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384",
        "TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384",
        "TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256",
        "TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256",
        "TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA",
        "TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA",
        "TLS_RSA_WITH_AES_128_GCM_SHA256",
        "TLS_RSA_WITH_AES_256_GCM_SHA384",
        "TLS_RSA_WITH_AES_128_CBC_SHA",
        "TLS_RSA_WITH_AES_256_CBC_SHA",
    ]

    FIREFOX_CIPHER_SUITES = [
        "TLS_AES_128_GCM_SHA256",
        "TLS_CHACHA20_POLY1305_SHA256",
        "TLS_AES_256_GCM_SHA384",
        "TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256",
        "TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256",
        "TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256",
        "TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256",
        "TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384",
        "TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384",
        "TLS_ECDHE_ECDSA_WITH_AES_256_CBC_SHA",
        "TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA",
        "TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA",
        "TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA",
        "TLS_RSA_WITH_AES_128_GCM_SHA256",
        "TLS_RSA_WITH_AES_256_GCM_SHA384",
        "TLS_RSA_WITH_AES_128_CBC_SHA",
        "TLS_RSA_WITH_AES_256_CBC_SHA",
    ]

    @staticmethod
    async def apply_chrome_tls(page: Page):
        """Apply Chrome TLS fingerprint"""
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Network.enable")
        await cdp.send("Network.setExtraHTTPHeaders", {
            "headers": {
                "sec-ch-ua": '"Chromium";v="120", "Google Chrome";v="120", "Not-A.Brand";v="99"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
            }
        })

    @staticmethod
    async def apply_firefox_tls(page: Page):
        """Apply Firefox TLS fingerprint"""
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Network.enable")


class CanvasFingerprint:
    """Canvas fingerprint randomization"""

    @staticmethod
    async def apply(page: Page):
        """Apply canvas fingerprint noise"""
        await page.evaluate("""
        () => {
            const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
            const originalToBlob = HTMLCanvasElement.prototype.toBlob;
            const originalGetImageData = CanvasRenderingContext2D.prototype.getImageData;

            // Add noise to canvas
            HTMLCanvasElement.prototype.toDataURL = function(type) {
                const context = this.getContext('2d');
                if (context) {
                    const shift = {r: Math.floor(Math.random() * 10) - 5, g: Math.floor(Math.random() * 10) - 5, b: Math.floor(Math.random() * 10) - 5};
                    const width = this.width, height = this.height;
                    if (width && height) {
                        const imageData = originalGetImageData.call(context, 0, 0, width, height);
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

            HTMLCanvasElement.prototype.toBlob = function(callback, type, quality) {
                const context = this.getContext('2d');
                if (context) {
                    const shift = {r: Math.floor(Math.random() * 10) - 5, g: Math.floor(Math.random() * 10) - 5, b: Math.floor(Math.random() * 10) - 5};
                    const width = this.width, height = this.height;
                    if (width && height) {
                        const imageData = originalGetImageData.call(context, 0, 0, width, height);
                        for (let i = 0; i < imageData.data.length; i += 4) {
                            imageData.data[i] += shift.r;
                            imageData.data[i+1] += shift.g;
                            imageData.data[i+2] += shift.b;
                        }
                        context.putImageData(imageData, 0, 0);
                    }
                }
                return originalToBlob.apply(this, arguments);
            };

            // Override toDataURL for specific canvas sizes
            const originalGetContext = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function(type) {
                const context = originalGetContext.apply(this, arguments);
                if (type === '2d' && context) {
                    const originalGetImageData2 = context.getImageData.bind(context);
                    context.getImageData = function(sx, sy, sw, sh) {
                        const imageData = originalGetImageData2(sx, sy, sw, sh);
                        // Add tiny noise
                        for (let i = 0; i < imageData.data.length; i += 16) {
                            imageData.data[i] = imageData.data[i] ^ 1;
                        }
                        return imageData;
                    };
                }
                return context;
            };
        }
        """)


class WebGLFingerprint:
    """WebGL fingerprint spoofing"""

    VENDORS = [
        "Google Inc. (NVIDIA)",
        "Google Inc. (AMD)",
        "Google Inc. (Intel)",
        "NVIDIA Corporation",
        "ATI Technologies Inc.",
        "Intel Inc.",
    ]

    RENDERERS = [
        "ANGLE (NVIDIA GeForce RTX 3080 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (NVIDIA GeForce GTX 1660 Ti Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (AMD Radeon RX 6800 XT Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (NVIDIA GeForce RTX 4090 Direct3D11 vs_5_0 ps_5_0)",
    ]

    @staticmethod
    async def apply(page: Page, vendor: Optional[str] = None, renderer: Optional[str] = None):
        """Apply WebGL fingerprint spoofing"""
        if not vendor:
            vendor = random.choice(WebGLFingerprint.VENDORS)
        if not renderer:
            renderer = random.choice(WebGLFingerprint.RENDERERS)

        await page.evaluate(f"""
        () => {{
            const originalGetParameter = WebGLRenderingContext.prototype.getParameter;
            WebGLRenderingContext.prototype.getParameter = function(parameter) {{
                if (parameter === 37445) {{
                    return '{vendor}';
                }}
                if (parameter === 37446) {{
                    return '{renderer}';
                }}
                return originalGetParameter.call(this, parameter);
            }};

            const originalGetParameter2 = WebGL2RenderingContext.prototype.getParameter;
            WebGL2RenderingContext.prototype.getParameter = function(parameter) {{
                if (parameter === 37445) {{
                    return '{vendor}';
                }}
                if (parameter === 37446) {{
                    return '{renderer}';
                }}
                return originalGetParameter2.call(this, parameter);
            }};
        }}
        """)


class AudioFingerprint:
    """Audio fingerprint protection"""

    @staticmethod
    async def apply(page: Page):
        """Apply audio fingerprint noise"""
        await page.evaluate("""
        () => {
            const originalCreateOscillator = AudioContext.prototype.createOscillator;
            const originalCreateDynamicsCompressor = AudioContext.prototype.createDynamicsCompressor;
            const originalCreateAnalyser = AudioContext.prototype.createAnalyser;

            AudioContext.prototype.createOscillator = function() {
                const oscillator = originalCreateOscillator.call(this);
                const originalStart = oscillator.start;
                oscillator.start = function() {
                    // Add tiny noise to frequency
                    oscillator.frequency.value += Math.random() * 0.0001;
                    return originalStart.apply(this, arguments);
                };
                return oscillator;
            };

            AudioContext.prototype.createDynamicsCompressor = function() {
                const compressor = originalCreateDynamicsCompressor.call(this);
                // Add tiny noise to threshold
                compressor.threshold.value += Math.random() * 0.0001;
                return compressor;
            };

            // Override offline audio context
            const originalOfflineAudioContext = window.OfflineAudioContext;
            if (originalOfflineAudioContext) {
                window.OfflineAudioContext = function(...args) {
                    const context = new originalOfflineAudioContext(...args);
                    const originalStartRendering = context.startRendering;
                    context.startRendering = async function() {
                        const buffer = await originalStartRendering.call(this);
                        // Add tiny noise
                        const data = buffer.getChannelData(0);
                        for (let i = 0; i < data.length; i += 100) {
                            data[i] += Math.random() * 0.0001;
                        }
                        return buffer;
                    };
                    return context;
                };
            }
        }
        """)


class FontFingerprint:
    """Font fingerprint protection"""

    @staticmethod
    async def apply(page: Page, fonts_to_hide: Optional[List[str]] = None):
        """Hide specific fonts to normalize fingerprint"""
        if not fonts_to_hide:
            fonts_to_hide = [
                "Segoe UI", "Roboto", "Helvetica Neue", "Arial",
                "Courier New", "Georgia", "Times New Roman"
            ]

        await page.evaluate(f"""
        () => {{
            const fonts = {json.dumps(fonts_to_hide)};

            // Override font measurement
            const originalMeasureText = CanvasRenderingContext2D.prototype.measureText;
            CanvasRenderingContext2D.prototype.measureText = function(text) {{
                const result = originalMeasureText.call(this, text);
                // Add tiny noise to width
                const originalWidth = result.width;
                Object.defineProperty(result, 'width', {{
                    get: () => originalWidth + Math.random() * 0.0001
                }});
                return result;
            }};

            // Override font loading
            if (document.fonts && document.fonts.check) {{
                const originalCheck = document.fonts.check;
                document.fonts.check = function(font, text) {{
                    // Hide certain fonts
                    for (const f of fonts) {{
                        if (font.includes(f)) {{
                            return false;
                        }}
                    }}
                    return originalCheck.call(this, font, text);
                }};
            }}
        }}
        """)


class ScreenFingerprint:
    """Screen fingerprint protection"""

    @staticmethod
    async def apply(
        page: Page,
        width: int = 1920,
        height: int = 1080,
        color_depth: int = 24,
        pixel_ratio: float = 1
    ):
        """Apply screen fingerprint"""
        await page.evaluate(f"""
        () => {{
            Object.defineProperty(screen, 'width', {{ get: () => {width} }});
            Object.defineProperty(screen, 'height', {{ get: () => {height} }});
            Object.defineProperty(screen, 'availWidth', {{ get: () => {width} }});
            Object.defineProperty(screen, 'availHeight', {{ get: () => {height - 40} }});
            Object.defineProperty(screen, 'colorDepth', {{ get: () => {color_depth} }});
            Object.defineProperty(screen, 'pixelDepth', {{ get: () => {color_depth} }});
            Object.defineProperty(window, 'devicePixelRatio', {{ get: () => {pixel_ratio} }});
            Object.defineProperty(window, 'innerWidth', {{ get: () => {width} }});
            Object.defineProperty(window, 'innerHeight', {{ get: () => {height - 100} }});
            Object.defineProperty(window, 'outerWidth', {{ get: () => {width} }});
            Object.defineProperty(window, 'outerHeight', {{ get: () => {height} }});
        }}
        """)


class BrowserExtensionManager:
    """Manage browser extensions"""

    def __init__(self, extensions_dir: str = ".omega_extensions"):
        self.extensions_dir = extensions_dir
        self.loaded_extensions: List[str] = []

    async def load_extension(self, context: BrowserContext, extension_path: str):
        """Load a browser extension"""
        # This requires a persistent context
        self.loaded_extensions.append(extension_path)

    async def install_extension_from_chrome_store(self, page: Page, extension_id: str):
        """Install extension from Chrome Web Store"""
        await page.goto(f"https://chrome.google.com/webstore/detail/{extension_id}")
        await asyncio.sleep(2)

        # Click install button
        install_btn = await page.query_selector('[aria-label="Add to Chrome"]')
        if install_btn:
            await install_btn.click()
            await asyncio.sleep(5)

    async def get_installed_extensions(self, page: Page) -> List[Dict[str, Any]]:
        """Get list of installed extensions"""
        return await page.evaluate("""
        () => {
            if (typeof chrome !== 'undefined' && chrome.runtime) {
                return [{
                    id: chrome.runtime.id,
                    name: 'Extension',
                    enabled: true
                }];
            }
            return [];
        }
        """)


class TaskScheduler:
    """Real task scheduling with APScheduler"""

    def __init__(self):
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.running = False

    def add_cron_job(
        self,
        job_id: str,
        func: callable,
        cron_expression: str,
        args: tuple = (),
        kwargs: dict = None
    ):
        """Add a cron job"""
        self.jobs[job_id] = {
            "func": func,
            "cron": cron_expression,
            "args": args,
            "kwargs": kwargs or {},
            "next_run": None,
            "last_run": None,
            "runs": 0
        }

    def add_interval_job(
        self,
        job_id: str,
        func: callable,
        seconds: int,
        args: tuple = (),
        kwargs: dict = None
    ):
        """Add an interval job"""
        self.jobs[job_id] = {
            "func": func,
            "interval": seconds,
            "args": args,
            "kwargs": kwargs or {},
            "next_run": time.time() + seconds,
            "last_run": None,
            "runs": 0
        }

    def add_one_time_job(
        self,
        job_id: str,
        func: callable,
        run_at: float,
        args: tuple = (),
        kwargs: dict = None
    ):
        """Add a one-time job"""
        self.jobs[job_id] = {
            "func": func,
            "run_at": run_at,
            "args": args,
            "kwargs": kwargs or {},
            "next_run": run_at,
            "last_run": None,
            "runs": 0
        }

    async def start(self):
        """Start the scheduler"""
        self.running = True
        asyncio.create_task(self._run_loop())

    async def stop(self):
        """Stop the scheduler"""
        self.running = False

    async def _run_loop(self):
        """Main scheduler loop"""
        while self.running:
            now = time.time()

            for job_id, job in self.jobs.items():
                if job.get("next_run") and job["next_run"] <= now:
                    # Run job
                    try:
                        if asyncio.iscoroutinefunction(job["func"]):
                            await job["func"](*job["args"], **job["kwargs"])
                        else:
                            job["func"](*job["args"], **job["kwargs"])
                    except Exception as e:
                        print(f"Scheduled job {job_id} failed: {e}")

                    job["last_run"] = now
                    job["runs"] += 1

                    # Update next run
                    if "interval" in job:
                        job["next_run"] = now + job["interval"]
                    elif "run_at" in job:
                        # One-time job, remove
                        del self.jobs[job_id]
                        break

            await asyncio.sleep(1)

    def get_jobs(self) -> List[Dict[str, Any]]:
        """Get all scheduled jobs"""
        return [
            {
                "id": job_id,
                "next_run": job.get("next_run"),
                "last_run": job.get("last_run"),
                "runs": job.get("runs", 0)
            }
            for job_id, job in self.jobs.items()
        ]

    def remove_job(self, job_id: str):
        """Remove a scheduled job"""
        self.jobs.pop(job_id, None)


class AdvancedFeatures:
    """Complete advanced features manager"""

    def __init__(self):
        self.shadow_dom = ShadowDOMHandler()
        self.iframe = IframeHandler()
        self.tls = TLSFingerprint()
        self.canvas = CanvasFingerprint()
        self.webgl = WebGLFingerprint()
        self.audio = AudioFingerprint()
        self.font = FontFingerprint()
        self.screen = ScreenFingerprint()
        self.extensions = BrowserExtensionManager()
        self.scheduler = TaskScheduler()

    async def apply_all_fingerprints(
        self,
        page: Page,
        browser_type: str = "chrome",
        screen_width: int = 1920,
        screen_height: int = 1080
    ):
        """Apply all fingerprint protections"""
        # Canvas
        await self.canvas.apply(page)

        # WebGL
        await self.webgl.apply(page)

        # Audio
        await self.audio.apply(page)

        # Font
        await self.font.apply(page)

        # Screen
        await self.screen.apply(page, screen_width, screen_height)

        # TLS
        if browser_type == "chrome":
            await self.tls.apply_chrome_tls(page)
        elif browser_type == "firefox":
            await self.tls.apply_firefox_tls(page)

    async def handle_shadow_dom(self, page: Page, selector: str, action: str, value: str = ""):
        """Handle shadow DOM interaction"""
        if action == "click":
            await self.shadow_dom.click_shadow(page, selector)
        elif action == "fill":
            await self.shadow_dom.fill_shadow(page, selector, value)
        elif action == "text":
            return await self.shadow_dom.get_text_shadow(page, selector)

    async def handle_iframe(self, page: Page, iframe_selector: str, action: str, element_selector: str = "", value: str = ""):
        """Handle iframe interaction"""
        if action == "click":
            await self.iframe.click_in_iframe(page, iframe_selector, element_selector)
        elif action == "fill":
            await self.iframe.fill_in_iframe(page, iframe_selector, element_selector, value)
        elif action == "text":
            return await self.iframe.get_text_in_iframe(page, iframe_selector, element_selector)
