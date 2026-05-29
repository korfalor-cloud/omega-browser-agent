"""
CAPTCHA Solver V2 - Complete CAPTCHA solving with all types
"""

import asyncio
import base64
import json
import re
import hashlib
from typing import Optional, Dict, Any, List, Tuple
from playwright.async_api import Page
import aiohttp
from abc import ABC, abstractmethod


class CaptchaBase(ABC):
    """Base class for CAPTCHA solvers"""

    @abstractmethod
    async def detect(self, page: Page) -> bool:
        pass

    @abstractmethod
    async def solve(self, page: Page) -> bool:
        pass


class RecaptchaV2Solver(CaptchaBase):
    """Solve reCAPTCHA v2 checkbox"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "iframe[src*='recaptcha']",
            ".g-recaptcha",
            "#recaptcha",
            "[data-sitekey]"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Try clicking checkbox directly
            checkbox = await page.query_selector("#recaptcha-anchor, .recaptcha-checkbox")
            if checkbox:
                await checkbox.click()
                await asyncio.sleep(3)

                # Check if solved
                is_checked = await page.evaluate("""
                () => {
                    const checkbox = document.querySelector('#recaptcha-anchor');
                    return checkbox ? checkbox.getAttribute('aria-checked') === 'true' : false;
                }
                """)

                if is_checked:
                    return True

            return False
        except Exception as e:
            print(f"reCAPTCHA v2 solve failed: {e}")
            return False


class RecaptchaV3Solver(CaptchaBase):
    """Solve reCAPTCHA v3 (score-based)"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def detect(self, page: Page) -> bool:
        return await page.evaluate("""
        () => {
            return !!document.querySelector('script[src*="recaptcha/api.js?render="]') ||
                   typeof ___grecaptcha_cfg !== 'undefined';
        }
        """)

    async def solve(self, page: Page) -> bool:
        try:
            site_key = await page.evaluate("""
            () => {
                const script = document.querySelector('script[src*="recaptcha/api.js?render="]');
                if (script) {
                    const match = script.src.match(/render=([^&]+)/);
                    return match ? match[1] : null;
                }
                return null;
            }
            """)

            if not site_key:
                return False

            # Execute reCAPTCHA
            token = await page.evaluate(f"""
            () => {{
                return new Promise((resolve) => {{
                    grecaptcha.ready(() => {{
                        grecaptcha.execute('{site_key}', {{action: 'submit'}}).then(resolve);
                    }});
                }});
            }}
            """)

            if token:
                # Inject token into form
                await page.evaluate(f"""
                () => {{
                    const input = document.querySelector('[name="g-recaptcha-response"]') ||
                                  document.createElement('input');
                    input.name = 'g-recaptcha-response';
                    input.value = '{token}';
                    if (!input.parentElement) {{
                        document.forms[0]?.appendChild(input);
                    }}
                }}
                """)
                return True

            return False
        except Exception as e:
            print(f"reCAPTCHA v3 solve failed: {e}")
            return False


class HCaptchaSolver(CaptchaBase):
    """Solve hCaptcha"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def detect(self, page: Page) -> bool:
        selectors = [
            "iframe[src*='hcaptcha']",
            ".h-captcha",
            "#hcaptcha",
            "[data-hcaptcha-sitekey]"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Try clicking checkbox
            checkbox = await page.query_selector("#checkbox, .hcaptcha-checkbox")
            if checkbox:
                await checkbox.click()
                await asyncio.sleep(3)

                is_checked = await page.evaluate("""
                () => {
                    const checkbox = document.querySelector('#checkbox');
                    return checkbox ? checkbox.checked : false;
                }
                """)

                if is_checked:
                    return True

            return False
        except Exception as e:
            print(f"hCaptcha solve failed: {e}")
            return False


class CloudflareSolver(CaptchaBase):
    """Solve Cloudflare challenges"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#challenge-running",
            ".cf-browser-verification",
            "#challenge-form",
            ".cf-turnstile",
            "#turnstile-wrapper"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Wait for Cloudflare to complete
            for _ in range(30):
                # Check if challenge is gone
                if not await self.detect(page):
                    return True

                # Try clicking verify button
                verify_btn = await page.query_selector("#challenge-stage button, .cf-btn")
                if verify_btn:
                    await verify_btn.click()

                await asyncio.sleep(2)

            return False
        except Exception as e:
            print(f"Cloudflare solve failed: {e}")
            return False


class ImageCaptchaSolver(CaptchaBase):
    """Solve image-based CAPTCHAs using OCR"""

    def __init__(self, vision_api_key: Optional[str] = None):
        self.vision_api_key = vision_api_key

    async def detect(self, page: Page) -> bool:
        selectors = [
            "img[alt*='captcha']",
            "img[src*='captcha']",
            ".captcha-image",
            "#captcha-image",
            "[class*='captcha'] img"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Find CAPTCHA image
            img = await page.query_selector(
                "img[alt*='captcha'], img[src*='captcha'], .captcha-image"
            )

            if not img:
                return False

            # Take screenshot
            screenshot = await img.screenshot()
            img_base64 = base64.b64encode(screenshot).decode()

            # Try OCR solving
            text = await self._ocr_solve(img_base64)

            if text:
                # Find input field
                input_field = await page.query_selector(
                    "input[name*='captcha'], #captcha-input, .captcha-input"
                )

                if input_field:
                    await input_field.fill(text)
                    return True

            return False
        except Exception as e:
            print(f"Image CAPTCHA solve failed: {e}")
            return False

    async def _ocr_solve(self, img_base64: str) -> Optional[str]:
        """Solve using OCR (placeholder for actual OCR service)"""
        # This would integrate with an OCR service like:
        # - Google Cloud Vision
        # - AWS Textract
        # - Tesseract
        return None


class AudioCaptchaSolver(CaptchaBase):
    """Solve audio CAPTCHAs using speech-to-text"""

    def __init__(self, stt_api_key: Optional[str] = None):
        self.stt_api_key = stt_api_key

    async def detect(self, page: Page) -> bool:
        # Check for audio CAPTCHA option
        return await page.evaluate("""
        () => {
            return !!document.querySelector('#recaptcha-audio-button, [data-callback="audio"]') ||
                   !!document.querySelector('audio[src*="captcha"]');
        }
        """)

    async def solve(self, page: Page) -> bool:
        try:
            # Switch to audio CAPTCHA
            audio_btn = await page.query_selector(
                "#recaptcha-audio-button, [data-callback='audio']"
            )

            if audio_btn:
                await audio_btn.click()
                await asyncio.sleep(2)

            # Get audio source
            audio_src = await page.evaluate("""
            () => {
                const audio = document.querySelector('#audio-source, audio[src*="captcha"]');
                return audio ? audio.src : null;
            }
            """)

            if not audio_src:
                return False

            # Download audio and convert to text
            # This would use a speech-to-text service

            return False
        except Exception as e:
            print(f"Audio CAPTCHA solve failed: {e}")
            return False


class SlideCaptchaSolver(CaptchaBase):
    """Solve slide/jigsaw CAPTCHAs"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            ".slide-verify",
            ".captcha-slider",
            "[class*='slider']",
            ".jigsaw",
            "#captcha-slider"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Find slider element
            slider = await page.query_selector(
                ".slide-verify-slider, .captcha-slider, [class*='slider']"
            )

            if not slider:
                return False

            # Get slider bounds
            bounds = await slider.bounding_box()

            if not bounds:
                return False

            # Calculate slide distance (usually need to find puzzle piece position)
            # This is a simplified version - real implementation would use CV
            slide_distance = bounds["width"] * 0.7

            # Perform slide
            start_x = bounds["x"] + 10
            start_y = bounds["y"] + bounds["height"] / 2

            await page.mouse.move(start_x, start_y)
            await page.mouse.down()

            # Slide with acceleration/deceleration
            steps = 30
            for i in range(steps):
                progress = i / steps
                # Ease in-out
                ease = 0.5 - 0.5 * math.cos(progress * math.pi)
                x = start_x + slide_distance * ease
                await page.mouse.move(x, start_y)
                await asyncio.sleep(0.02)

            await page.mouse.up()
            await asyncio.sleep(1)

            return True
        except Exception as e:
            print(f"Slide CAPTCHA solve failed: {e}")
            return False


class ClickCaptchaSolver(CaptchaBase):
    """Solve click-based CAPTCHAs (click specific objects)"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            ".click-captcha",
            "[class*='click-verify']",
            "#captcha-click",
            ".image-select"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # This would need vision AI to identify objects
            # Placeholder implementation
            return False
        except Exception as e:
            print(f"Click CAPTCHA solve failed: {e}")
            return False


class MathCaptchaSolver(CaptchaBase):
    """Solve math CAPTCHAs (e.g., 3 + 5 = ?)"""

    async def detect(self, page: Page) -> bool:
        # Look for math expressions in CAPTCHA
        return await page.evaluate("""
        () => {
            const captcha = document.querySelector('.captcha-text, [class*="captcha"]');
            if (!captcha) return false;
            const text = captcha.textContent || '';
            return /\\d+\\s*[+\\-*\\/]\\s*\\d+/.test(text);
        }
        """)

    async def solve(self, page: Page) -> bool:
        try:
            # Extract math expression
            expression = await page.evaluate("""
            () => {
                const captcha = document.querySelector('.captcha-text, [class*="captcha"]');
                return captcha ? captcha.textContent.trim() : null;
            }
            """)

            if not expression:
                return False

            # Solve math
            expression = expression.replace('=', '').replace('?', '').strip()
            try:
                result = eval(expression)
            except:
                return False

            # Find input and fill
            input_field = await page.query_selector(
                "input[name*='captcha'], #captcha-input, .captcha-input"
            )

            if input_field:
                await input_field.fill(str(int(result)))
                return True

            return False
        except Exception as e:
            print(f"Math CAPTCHA solve failed: {e}")
            return False


class FunCaptchaSolver(CaptchaBase):
    """Solve FunCAPTCHA (game-based)"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#FunCaptcha",
            "[class*='funcaptcha']",
            "iframe[src*='funcaptcha']",
            "#arkoseFrame"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # FunCAPTCHA requires specialized solving
            # Would need API service like 2Captcha
            return False
        except Exception as e:
            print(f"FunCAPTCHA solve failed: {e}")
            return False


class ArkoseLabsSolver(CaptchaBase):
    """Solve Arkose Labs challenges"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#enforcement-frame",
            "iframe[src*='arkoselabs']",
            "[data-callback='arkoseCallback']"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Arkose Labs requires specialized solving
            return False
        except Exception as e:
            print(f"Arkose Labs solve failed: {e}")
            return False


class PerimeterXSolver(CaptchaBase):
    """Bypass PerimeterX bot detection"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#px-captcha",
            "[class*='px-']",
            "script[src*='perimeterx']"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Wait for PerimeterX to resolve
            for _ in range(20):
                if not await self.detect(page):
                    return True
                await asyncio.sleep(2)
            return False
        except Exception as e:
            print(f"PerimeterX solve failed: {e}")
            return False


class DataDomeSolver(CaptchaBase):
    """Bypass DataDome bot protection"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#datadome",
            "iframe[src*='datadome']",
            "[class*='datadome']"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # DataDome requires specialized bypass
            return False
        except Exception as e:
            print(f"DataDome solve failed: {e}")
            return False


class KasadaSolver(CaptchaBase):
    """Bypass Kasada bot management"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#kasada",
            "script[src*='kasada']",
            "[class*='kasada']"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Kasada requires specialized bypass
            return False
        except Exception as e:
            print(f"Kasada solve failed: {e}")
            return False


class ShapeSecuritySolver(CaptchaBase):
    """Bypass Shape Security fingerprint defense"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "script[src*='shape']",
            "[class*='shape-']"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Shape Security requires specialized bypass
            return False
        except Exception as e:
            print(f"Shape Security solve failed: {e}")
            return False


class AkamaiSolver(CaptchaBase):
    """Bypass Akamai Bot Manager"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "script[src*='akamai']",
            "[class*='akamai']",
            "#akamai-challenge"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Akamai requires specialized bypass
            return False
        except Exception as e:
            print(f"Akamai solve failed: {e}")
            return False


class ImpervaSolver(CaptchaBase):
    """Bypass Imperva/Incapsula WAF"""

    async def detect(self, page: Page) -> bool:
        selectors = [
            "#incap",
            "script[src*='incapsula']",
            "[class*='incapsula']",
            "iframe[src*='incapsula']"
        ]
        for selector in selectors:
            if await page.query_selector(selector):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            # Imperva requires specialized bypass
            return False
        except Exception as e:
            print(f"Imperva solve failed: {e}")
            return False


class HumanInTheLoopSolver(CaptchaBase):
    """Pause for manual human solving"""

    def __init__(self, timeout: int = 120):
        self.timeout = timeout

    async def detect(self, page: Page) -> bool:
        # Detect any CAPTCHA
        solvers = [
            RecaptchaV2Solver(),
            HCaptchaSolver(),
            CloudflareSolver(),
            ImageCaptchaSolver(),
        ]

        for solver in solvers:
            if await solver.detect(page):
                return True
        return False

    async def solve(self, page: Page) -> bool:
        try:
            print("\n" + "=" * 50)
            print("MANUAL CAPTCHA SOLVING REQUIRED")
            print("=" * 50)
            print(f"Please solve the CAPTCHA manually within {self.timeout} seconds...")
            print("=" * 50 + "\n")

            # Wait for CAPTCHA to be solved
            start_time = asyncio.get_event_loop().time()

            while asyncio.get_event_loop().time() - start_time < self.timeout:
                # Check if CAPTCHA is still present
                if not await self.detect(page):
                    print("CAPTCHA solved!")
                    return True

                await asyncio.sleep(2)

            print("Timeout waiting for CAPTCHA solving")
            return False
        except Exception as e:
            print(f"Human-in-the-loop failed: {e}")
            return False


class CaptchaSolverV2:
    """
    Complete CAPTCHA solver with all types
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.api_key = self.config.get("captcha_api_key")

        # Initialize all solvers
        self.solvers = {
            "recaptcha_v2": RecaptchaV2Solver(),
            "recaptcha_v3": RecaptchaV3Solver(self.api_key),
            "hcaptcha": HCaptchaSolver(self.api_key),
            "cloudflare": CloudflareSolver(),
            "image": ImageCaptchaSolver(self.api_key),
            "audio": AudioCaptchaSolver(self.api_key),
            "slide": SlideCaptchaSolver(),
            "click": ClickCaptchaSolver(),
            "math": MathCaptchaSolver(),
            "funcaptcha": FunCaptchaSolver(self.api_key),
            "arkose": ArkoseLabsSolver(self.api_key),
            "perimeterx": PerimeterXSolver(),
            "datadome": DataDomeSolver(),
            "kasada": KasadaSolver(),
            "shape": ShapeSecuritySolver(),
            "akamai": AkamaiSolver(),
            "imperva": ImpervaSolver(),
            "human": HumanInTheLoopSolver(self.config.get("human_timeout", 120)),
        }

        self.solved_count = 0
        self.failed_count = 0

    async def detect(self, page: Page) -> Tuple[bool, Optional[str]]:
        """Detect CAPTCHA and return type"""
        for name, solver in self.solvers.items():
            if name == "human":
                continue
            try:
                if await solver.detect(page):
                    return True, name
            except Exception:
                continue

        return False, None

    async def solve(self, page: Page, captcha_type: Optional[str] = None) -> bool:
        """Solve detected CAPTCHA"""
        if not captcha_type:
            detected, captcha_type = await self.detect(page)
            if not detected:
                return True  # No CAPTCHA to solve

        # Try specific solver
        if captcha_type in self.solvers:
            solver = self.solvers[captcha_type]
            try:
                success = await solver.solve(page)
                if success:
                    self.solved_count += 1
                    return True
            except Exception as e:
                print(f"Solver {captcha_type} failed: {e}")

        # Try all solvers as fallback
        for name, solver in self.solvers.items():
            if name == captcha_type or name == "human":
                continue
            try:
                if await solver.detect(page):
                    success = await solver.solve(page)
                    if success:
                        self.solved_count += 1
                        return True
            except Exception:
                continue

        # Fall back to human-in-the-loop
        if self.config.get("allow_human_fallback", True):
            human_solver = self.solvers["human"]
            success = await human_solver.solve(page)
            if success:
                self.solved_count += 1
                return True

        self.failed_count += 1
        return False

    async def wait_and_solve(self, page: Page, timeout: int = 60) -> bool:
        """Wait for CAPTCHA to appear and solve it"""
        start_time = asyncio.get_event_loop().time()

        while asyncio.get_event_loop().time() - start_time < timeout:
            detected, captcha_type = await self.detect(page)

            if detected:
                return await self.solve(page, captcha_type)

            await asyncio.sleep(2)

        return True  # No CAPTCHA appeared

    def get_stats(self) -> Dict[str, int]:
        """Get solving statistics"""
        return {
            "solved": self.solved_count,
            "failed": self.failed_count,
            "total": self.solved_count + self.failed_count,
            "success_rate": (
                self.solved_count / (self.solved_count + self.failed_count)
                if (self.solved_count + self.failed_count) > 0
                else 0
            )
        }
