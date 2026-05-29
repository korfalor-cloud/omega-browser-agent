"""
CAPTCHA Solver - Multi-strategy CAPTCHA detection and solving
"""

import asyncio
import base64
import json
from typing import Optional, Dict, Any, Tuple
from playwright.async_api import Page
import aiohttp


class CaptchaSolver:
    """
    Detects and solves various types of CAPTCHAs using multiple strategies:
    1. Vision AI (for image-based CAPTCHAs)
    2. API Services (2Captcha, Anti-Captcha)
    3. Human-in-the-loop fallback
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self.captcha_patterns = self._load_captcha_patterns()

    def _load_captcha_patterns(self) -> Dict[str, Any]:
        """Load known CAPTCHA patterns for detection"""
        return {
            "recaptcha_v2": {
                "selectors": [
                    "iframe[src*='recaptcha']",
                    ".g-recaptcha",
                    "#recaptcha",
                    "[data-sitekey]"
                ],
                "name": "reCAPTCHA v2"
            },
            "recaptcha_v3": {
                "selectors": [
                    "script[src*='recaptcha/api.js']",
                    "[data-sitekey][data-size='invisible']"
                ],
                "name": "reCAPTCHA v3"
            },
            "hcaptcha": {
                "selectors": [
                    "iframe[src*='hcaptcha']",
                    ".h-captcha",
                    "#hcaptcha"
                ],
                "name": "hCaptcha"
            },
            "cloudflare": {
                "selectors": [
                    "#challenge-running",
                    ".cf-browser-verification",
                    "#challenge-form"
                ],
                "name": "Cloudflare Challenge"
            },
            "image_captcha": {
                "selectors": [
                    "img[alt*='captcha']",
                    "img[src*='captcha']",
                    ".captcha-image",
                    "#captcha-image"
                ],
                "name": "Image CAPTCHA"
            },
            "text_captcha": {
                "selectors": [
                    "input[name*='captcha']",
                    "#captcha-input",
                    ".captcha-input"
                ],
                "name": "Text CAPTCHA"
            }
        }

    async def detect(self, page: Page) -> bool:
        """Detect if a CAPTCHA is present on the page"""
        for captcha_type, patterns in self.captcha_patterns.items():
            for selector in patterns["selectors"]:
                try:
                    element = await page.query_selector(selector)
                    if element:
                        print(f"Detected {patterns['name']}")
                        return True
                except Exception:
                    continue

        return False

    async def detect_type(self, page: Page) -> Optional[str]:
        """Detect the type of CAPTCHA present"""
        for captcha_type, patterns in self.captcha_patterns.items():
            for selector in patterns["selectors"]:
                try:
                    element = await page.query_selector(selector)
                    if element:
                        return captcha_type
                except Exception:
                    continue

        return None

    async def solve(self, page: Page) -> bool:
        """Attempt to solve the detected CAPTCHA"""
        captcha_type = await self.detect_type(page)

        if not captcha_type:
            return False

        # Try different solving strategies
        strategies = [
            self._solve_with_api,
            self._solve_with_vision_ai,
            self._solve_recaptcha_v2_fallback,
            self._solve_hcaptcha_fallback,
        ]

        for strategy in strategies:
            try:
                success = await strategy(page, captcha_type)
                if success:
                    return True
            except Exception as e:
                print(f"Strategy failed: {e}")
                continue

        return False

    async def _solve_with_api(self, page: Page, captcha_type: str) -> bool:
        """Solve CAPTCHA using external API service"""
        if not self.api_key:
            return False

        if captcha_type == "recaptcha_v2":
            return await self._solve_recaptcha_api(page)
        elif captcha_type == "hcaptcha":
            return await self._solve_hcaptcha_api(page)

        return False

    async def _solve_recaptcha_api(self, page: Page) -> bool:
        """Solve reCAPTCHA using 2Captcha API"""
        try:
            # Get site key
            site_key = await page.evaluate("""
            () => {
                const recaptcha = document.querySelector('.g-recaptcha, [data-sitekey]');
                return recaptcha ? recaptcha.getAttribute('data-sitekey') : null;
            }
            """)

            if not site_key:
                return False

            # Submit to 2Captcha
            async with aiohttp.ClientSession() as session:
                # Create task
                data = {
                    "clientKey": self.api_key,
                    "task": {
                        "type": "RecaptchaV2TaskProxyless",
                        "websiteURL": page.url,
                        "websiteKey": site_key
                    }
                }

                async with session.post(
                    "https://api.2captcha.com/createTask",
                    json=data
                ) as response:
                    result = await response.json()

                    if result.get("errorId"):
                        return False

                    task_id = result.get("taskId")

                # Wait for solution
                for _ in range(30):  # 30 attempts
                    await asyncio.sleep(5)

                    check_data = {
                        "clientKey": self.api_key,
                        "taskId": task_id
                    }

                    async with session.post(
                        "https://api.2captcha.com/getTaskResult",
                        json=check_data
                    ) as response:
                        result = await response.json()

                        if result.get("status") == "ready":
                            solution = result.get("solution", {}).get("gRecaptchaResponse")

                            if solution:
                                # Inject solution
                                await page.evaluate(f"""
                                () => {{
                                    document.getElementById('g-recaptcha-response').value = '{solution}';
                                    if (typeof ___grecaptcha_cfg !== 'undefined') {{
                                        Object.entries(___grecaptcha_cfg.clients).forEach(([key, value]) => {{
                                            Object.entries(value).forEach(([key2, value2]) => {{
                                                if (value2 && value2.callback) {{
                                                    value2.callback('{solution}');
                                                }}
                                            }});
                                        }});
                                    }}
                                }}
                                """)
                                return True

            return False

        except Exception as e:
            print(f"reCAPTCHA API solving failed: {e}")
            return False

    async def _solve_hcaptcha_api(self, page: Page) -> bool:
        """Solve hCaptcha using 2Captcha API"""
        try:
            # Get site key
            site_key = await page.evaluate("""
            () => {
                const hcaptcha = document.querySelector('.h-captcha, [data-sitekey]');
                return hcaptcha ? hcaptcha.getAttribute('data-sitekey') : null;
            }
            """)

            if not site_key:
                return False

            # Submit to 2Captcha
            async with aiohttp.ClientSession() as session:
                data = {
                    "clientKey": self.api_key,
                    "task": {
                        "type": "HCaptchaTaskProxyless",
                        "websiteURL": page.url,
                        "websiteKey": site_key
                    }
                }

                async with session.post(
                    "https://api.2captcha.com/createTask",
                    json=data
                ) as response:
                    result = await response.json()

                    if result.get("errorId"):
                        return False

                    task_id = result.get("taskId")

                # Wait for solution
                for _ in range(30):
                    await asyncio.sleep(5)

                    check_data = {
                        "clientKey": self.api_key,
                        "taskId": task_id
                    }

                    async with session.post(
                        "https://api.2captcha.com/getTaskResult",
                        json=check_data
                    ) as response:
                        result = await response.json()

                        if result.get("status") == "ready":
                            solution = result.get("solution", {}).get("gRecaptchaResponse")

                            if solution:
                                await page.evaluate(f"""
                                () => {{
                                    document.querySelector('[name="h-captcha-response"]').value = '{solution}';
                                    document.querySelector('[name="g-recaptcha-response"]').value = '{solution}';
                                }}
                                """)
                                return True

            return False

        except Exception as e:
            print(f"hCaptcha API solving failed: {e}")
            return False

    async def _solve_with_vision_ai(self, page: Page, captcha_type: str) -> bool:
        """Solve CAPTCHA using Vision AI (for image CAPTCHAs)"""
        if captcha_type != "image_captcha":
            return False

        try:
            # Find CAPTCHA image
            captcha_img = await page.query_selector("img[alt*='captcha'], img[src*='captcha']")

            if not captcha_img:
                return False

            # Take screenshot of CAPTCHA
            screenshot = await captcha_img.screenshot()

            # Convert to base64
            img_base64 = base64.b64encode(screenshot).decode()

            # Here you would send to your Vision AI model
            # For example, using OpenAI's GPT-4V or Anthropic's Claude
            # This is a placeholder - implement your preferred Vision AI

            print("Vision AI CAPTCHA solving not yet implemented")
            return False

        except Exception as e:
            print(f"Vision AI solving failed: {e}")
            return False

    async def _solve_recaptcha_v2_fallback(self, page: Page, captcha_type: str) -> bool:
        """Fallback strategy for reCAPTCHA v2"""
        if captcha_type != "recaptcha_v2":
            return False

        try:
            # Try to click the checkbox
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
            print(f"reCAPTCHA v2 fallback failed: {e}")
            return False

    async def _solve_hcaptcha_fallback(self, page: Page, captcha_type: str) -> bool:
        """Fallback strategy for hCaptcha"""
        if captcha_type != "hcaptcha":
            return False

        try:
            # Try to click the checkbox
            checkbox = await page.query_selector("#checkbox, .hcaptcha-checkbox")

            if checkbox:
                await checkbox.click()
                await asyncio.sleep(3)

                # Check if solved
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
            print(f"hCaptcha fallback failed: {e}")
            return False

    async def wait_for_captcha_solved(self, page: Page, timeout: int = 120) -> bool:
        """Wait for CAPTCHA to be solved (useful for human-in-the-loop)"""
        start_time = asyncio.get_event_loop().time()

        while asyncio.get_event_loop().time() - start_time < timeout:
            if not await self.detect(page):
                return True

            await asyncio.sleep(2)

        return False

    async def get_captcha_image(self, page: Page) -> Optional[bytes]:
        """Get CAPTCHA image as bytes for manual solving"""
        captcha_img = await page.query_selector(
            "img[alt*='captcha'], img[src*='captcha'], .captcha-image"
        )

        if captcha_img:
            return await captcha_img.screenshot()

        return None
