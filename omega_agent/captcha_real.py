"""
Real CAPTCHA Solving - Actual implementations with 2Captcha API and Vision AI
"""

import asyncio
import base64
import json
import time
from typing import Optional, Dict, Any, List
from playwright.async_api import Page
import aiohttp


class TwoCaptchaSolver:
    """Real 2Captcha API integration"""

    BASE_URL = "https://2captcha.com"
    API_URL = "https://2captcha.com"

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def solve_recaptcha_v2(
        self,
        page_url: str,
        site_key: str,
        is_invisible: bool = False
    ) -> Optional[str]:
        """Solve reCAPTCHA v2 using 2Captcha API"""
        async with aiohttp.ClientSession() as session:
            # Submit task
            data = {
                "key": self.api_key,
                "method": "userrecaptcha",
                "googlekey": site_key,
                "pageurl": page_url,
                "invisible": 1 if is_invisible else 0,
                "json": 1
            }

            async with session.post(f"{self.BASE_URL}/in.php", data=data) as resp:
                result = await resp.json()
                if result.get("status") != 1:
                    return None
                request_id = result.get("request")

            # Poll for result
            for _ in range(60):
                await asyncio.sleep(5)

                async with session.get(
                    f"{self.BASE_URL}/res.php",
                    params={"key": self.api_key, "action": "get", "id": request_id, "json": 1}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == 1:
                        return result.get("request")
                    elif result.get("request") != "CAPCHA_NOT_READY":
                        break

        return None

    async def solve_recaptcha_v3(
        self,
        page_url: str,
        site_key: str,
        action: str = "verify",
        min_score: float = 0.3
    ) -> Optional[str]:
        """Solve reCAPTCHA v3 using 2Captcha API"""
        async with aiohttp.ClientSession() as session:
            data = {
                "key": self.api_key,
                "method": "userrecaptcha",
                "googlekey": site_key,
                "pageurl": page_url,
                "version": "v3",
                "action": action,
                "min_score": min_score,
                "json": 1
            }

            async with session.post(f"{self.BASE_URL}/in.php", data=data) as resp:
                result = await resp.json()
                if result.get("status") != 1:
                    return None
                request_id = result.get("request")

            for _ in range(60):
                await asyncio.sleep(5)

                async with session.get(
                    f"{self.BASE_URL}/res.php",
                    params={"key": self.api_key, "action": "get", "id": request_id, "json": 1}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == 1:
                        return result.get("request")
                    elif result.get("request") != "CAPCHA_NOT_READY":
                        break

        return None

    async def solve_hcaptcha(
        self,
        page_url: str,
        site_key: str
    ) -> Optional[str]:
        """Solve hCaptcha using 2Captcha API"""
        async with aiohttp.ClientSession() as session:
            data = {
                "key": self.api_key,
                "method": "hcaptcha",
                "sitekey": site_key,
                "pageurl": page_url,
                "json": 1
            }

            async with session.post(f"{self.BASE_URL}/in.php", data=data) as resp:
                result = await resp.json()
                if result.get("status") != 1:
                    return None
                request_id = result.get("request")

            for _ in range(60):
                await asyncio.sleep(5)

                async with session.get(
                    f"{self.BASE_URL}/res.php",
                    params={"key": self.api_key, "action": "get", "id": request_id, "json": 1}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == 1:
                        return result.get("request")
                    elif result.get("request") != "CAPCHA_NOT_READY":
                        break

        return None

    async def solve_image(
        self,
        image_base64: str,
        is_case_sensitive: bool = False,
        is_numeric: int = 0,
        min_length: int = 0,
        max_length: int = 0
    ) -> Optional[str]:
        """Solve image CAPTCHA using 2Captcha API"""
        async with aiohttp.ClientSession() as session:
            data = {
                "key": self.api_key,
                "method": "base64",
                "body": image_base64,
                "case": 1 if is_case_sensitive else 0,
                "numeric": is_numeric,
                "min_len": min_length,
                "max_len": max_length,
                "json": 1
            }

            async with session.post(f"{self.BASE_URL}/in.php", data=data) as resp:
                result = await resp.json()
                if result.get("status") != 1:
                    return None
                request_id = result.get("request")

            for _ in range(30):
                await asyncio.sleep(3)

                async with session.get(
                    f"{self.BASE_URL}/res.php",
                    params={"key": self.api_key, "action": "get", "id": request_id, "json": 1}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == 1:
                        return result.get("request")
                    elif result.get("request") != "CAPCHA_NOT_READY":
                        break

        return None

    async def solve_funcaptcha(
        self,
        page_url: str,
        public_key: str
    ) -> Optional[str]:
        """Solve FunCAPTCHA using 2Captcha API"""
        async with aiohttp.ClientSession() as session:
            data = {
                "key": self.api_key,
                "method": "funcaptcha",
                "publickey": public_key,
                "pageurl": page_url,
                "json": 1
            }

            async with session.post(f"{self.BASE_URL}/in.php", data=data) as resp:
                result = await resp.json()
                if result.get("status") != 1:
                    return None
                request_id = result.get("request")

            for _ in range(60):
                await asyncio.sleep(5)

                async with session.get(
                    f"{self.BASE_URL}/res.php",
                    params={"key": self.api_key, "action": "get", "id": request_id, "json": 1}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == 1:
                        return result.get("request")
                    elif result.get("request") != "CAPCHA_NOT_READY":
                        break

        return None

    async def get_balance(self) -> Optional[float]:
        """Get account balance"""
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{self.BASE_URL}/res.php",
                params={"key": self.api_key, "action": "getbalance", "json": 1}
            ) as resp:
                result = await resp.json()
                if result.get("status") == 1:
                    return float(result.get("request", 0))
        return None


class AntiCaptchaSolver:
    """Real Anti-Captcha API integration"""

    BASE_URL = "https://api.anti-captcha.com"

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def solve_recaptcha_v2(
        self,
        page_url: str,
        site_key: str,
        is_invisible: bool = False
    ) -> Optional[str]:
        """Solve reCAPTCHA v2"""
        async with aiohttp.ClientSession() as session:
            task_data = {
                "clientKey": self.api_key,
                "task": {
                    "type": "RecaptchaV2TaskProxyless",
                    "websiteURL": page_url,
                    "websiteKey": site_key,
                    "isInvisible": is_invisible
                }
            }

            async with session.post(f"{self.BASE_URL}/createTask", json=task_data) as resp:
                result = await resp.json()
                if result.get("errorId") > 0:
                    return None
                task_id = result.get("taskId")

            for _ in range(60):
                await asyncio.sleep(5)

                async with session.post(
                    f"{self.BASE_URL}/getTaskResult",
                    json={"clientKey": self.api_key, "taskId": task_id}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == "ready":
                        return result.get("solution", {}).get("gRecaptchaResponse")

        return None

    async def solve_hcaptcha(
        self,
        page_url: str,
        site_key: str
    ) -> Optional[str]:
        """Solve hCaptcha"""
        async with aiohttp.ClientSession() as session:
            task_data = {
                "clientKey": self.api_key,
                "task": {
                    "type": "HCaptchaTaskProxyless",
                    "websiteURL": page_url,
                    "websiteKey": site_key
                }
            }

            async with session.post(f"{self.BASE_URL}/createTask", json=task_data) as resp:
                result = await resp.json()
                if result.get("errorId") > 0:
                    return None
                task_id = result.get("taskId")

            for _ in range(60):
                await asyncio.sleep(5)

                async with session.post(
                    f"{self.BASE_URL}/getTaskResult",
                    json={"clientKey": self.api_key, "taskId": task_id}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == "ready":
                        return result.get("solution", {}).get("gRecaptchaResponse")

        return None

    async def solve_image(self, image_base64: str) -> Optional[str]:
        """Solve image CAPTCHA"""
        async with aiohttp.ClientSession() as session:
            task_data = {
                "clientKey": self.api_key,
                "task": {
                    "type": "ImageToTextTask",
                    "body": image_base64
                }
            }

            async with session.post(f"{self.BASE_URL}/createTask", json=task_data) as resp:
                result = await resp.json()
                if result.get("errorId") > 0:
                    return None
                task_id = result.get("taskId")

            for _ in range(30):
                await asyncio.sleep(3)

                async with session.post(
                    f"{self.BASE_URL}/getTaskResult",
                    json={"clientKey": self.api_key, "taskId": task_id}
                ) as resp:
                    result = await resp.json()

                    if result.get("status") == "ready":
                        return result.get("solution", {}).get("text")

        return None

    async def get_balance(self) -> Optional[float]:
        """Get account balance"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/getBalance",
                json={"clientKey": self.api_key}
            ) as resp:
                result = await resp.json()
                if result.get("errorId") == 0:
                    return result.get("balance")
        return None


class VisionCaptchaSolver:
    """Solve CAPTCHAs using Vision AI (OpenAI GPT-4V, Claude Vision)"""

    def __init__(self, openai_key: Optional[str] = None, anthropic_key: Optional[str] = None):
        self.openai_key = openai_key
        self.anthropic_key = anthropic_key

    async def solve_with_openai(self, image_base64: str) -> Optional[str]:
        """Solve CAPTCHA using OpenAI Vision"""
        if not self.openai_key:
            return None

        import openai
        client = openai.AsyncOpenAI(api_key=self.openai_key)

        try:
            response = await client.chat.completions.create(
                model="gpt-4-vision-preview",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "What text do you see in this CAPTCHA image? Reply with ONLY the text, nothing else."},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_base64}"}
                        }
                    ]
                }],
                max_tokens=50
            )

            text = response.choices[0].message.content.strip()
            # Clean up response
            text = text.replace(" ", "").replace("\n", "")
            return text if text else None
        except Exception as e:
            print(f"OpenVision solve error: {e}")
            return None

    async def solve_with_anthropic(self, image_base64: str) -> Optional[str]:
        """Solve CAPTCHA using Anthropic Claude Vision"""
        if not self.anthropic_key:
            return None

        import anthropic
        client = anthropic.AsyncAnthropic(api_key=self.anthropic_key)

        try:
            response = await client.messages.create(
                model="claude-3-opus-20240229",
                max_tokens=50,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": image_base64,
                            }
                        },
                        {"type": "text", "text": "What text do you see in this CAPTCHA image? Reply with ONLY the text, nothing else."}
                    ]
                }]
            )

            text = response.content[0].text.strip()
            text = text.replace(" ", "").replace("\n", "")
            return text if text else None
        except Exception as e:
            print(f"Anthropic solve error: {e}")
            return None

    async def solve_slide_captcha(
        self,
        image_base64: str,
        puzzle_piece_base64: str
    ) -> Optional[int]:
        """Solve slide CAPTCHA using vision to find puzzle position"""
        if not self.openai_key:
            return None

        import openai
        client = openai.AsyncOpenAI(api_key=self.openai_key)

        try:
            response = await client.chat.completions.create(
                model="gpt-4-vision-preview",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Look at this slide puzzle CAPTCHA. The first image shows the background with a missing piece. The second image shows the puzzle piece. Estimate the X coordinate (in pixels, 0-400) where the puzzle piece should be placed. Reply with ONLY a number."},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_base64}"}
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{puzzle_piece_base64}"}
                        }
                    ]
                }],
                max_tokens=10
            )

            text = response.choices[0].message.content.strip()
            # Extract number
            import re
            match = re.search(r'\d+', text)
            if match:
                return int(match.group())
            return None
        except Exception as e:
            print(f"Slide CAPTCHA solve error: {e}")
            return None


class CloudflareBypasser:
    """Bypass Cloudflare challenges"""

    async def bypass(self, page: Page, max_wait: int = 30) -> bool:
        """Attempt to bypass Cloudflare challenge"""
        start_time = time.time()

        while time.time() - start_time < max_wait:
            # Check if challenge is present
            challenge = await page.query_selector(
                "#challenge-running, .cf-browser-verification, #challenge-form, .cf-turnstile"
            )

            if not challenge:
                # Check if we're past the challenge
                return True

            # Try to find and click verify button
            verify_btn = await page.query_selector(
                "#challenge-stage button, .cf-btn, [type='submit']"
            )

            if verify_btn:
                try:
                    await verify_btn.click()
                except:
                    pass

            # Wait for Turnstile to auto-solve
            await asyncio.sleep(2)

            # Check for Turnstile checkbox
            turnstile = await page.query_selector("iframe[src*='challenges.cloudflare.com']")
            if turnstile:
                # Turnstile usually auto-solves
                await asyncio.sleep(5)

        return not await page.query_selector(
            "#challenge-running, .cf-browser-verification"
        )


class RecaptchaSolver:
    """Real reCAPTCHA solver using multiple strategies"""

    def __init__(self, api_key: Optional[str] = None, service: str = "2captcha"):
        self.api_key = api_key
        self.service = service

        if api_key:
            if service == "2captcha":
                self.solver = TwoCaptchaSolver(api_key)
            elif service == "anticaptcha":
                self.solver = AntiCaptchaSolver(api_key)
            else:
                self.solver = None
        else:
            self.solver = None

    async def solve(self, page: Page) -> bool:
        """Solve reCAPTCHA on current page"""
        # Get site key
        site_key = await page.evaluate("""
        () => {
            const el = document.querySelector('.g-recaptcha, [data-sitekey]');
            return el ? el.getAttribute('data-sitekey') : null;
        }
        """)

        if not site_key:
            return False

        page_url = page.url

        # Try API solving
        if self.solver:
            token = await self.solver.solve_recaptcha_v2(page_url, site_key)

            if token:
                # Inject token
                await page.evaluate(f"""
                () => {{
                    // Set response
                    document.getElementById('g-recaptcha-response').value = '{token}';

                    // Try callback
                    if (typeof ___grecaptcha_cfg !== 'undefined') {{
                        Object.entries(___grecaptcha_cfg.clients).forEach(([key, value]) => {{
                            const findCallback = (obj) => {{
                                for (let k in obj) {{
                                    if (obj[k] && typeof obj[k] === 'function' && k === 'callback') {{
                                        obj[k]('{token}');
                                        return true;
                                    }}
                                    if (typeof obj[k] === 'object') {{
                                        if (findCallback(obj[k])) return true;
                                    }}
                                }}
                                return false;
                            }};
                            findCallback(value);
                        }});
                    }}
                }}
                """)

                return True

        # Try clicking checkbox (sometimes works)
        checkbox = await page.query_selector("#recaptcha-anchor")
        if checkbox:
            await checkbox.click()
            await asyncio.sleep(3)

            is_checked = await page.evaluate("""
            () => {
                const cb = document.querySelector('#recaptcha-anchor');
                return cb ? cb.getAttribute('aria-checked') === 'true' : false;
            }
            """)

            if is_checked:
                return True

        return False


class HcaptchaSolver:
    """Real hCaptcha solver"""

    def __init__(self, api_key: Optional[str] = None, service: str = "2captcha"):
        self.api_key = api_key
        self.service = service

        if api_key:
            if service == "2captcha":
                self.solver = TwoCaptchaSolver(api_key)
            elif service == "anticaptcha":
                self.solver = AntiCaptchaSolver(api_key)
            else:
                self.solver = None
        else:
            self.solver = None

    async def solve(self, page: Page) -> bool:
        """Solve hCaptcha on current page"""
        site_key = await page.evaluate("""
        () => {
            const el = document.querySelector('.h-captcha, [data-hcaptcha-sitekey]');
            return el ? el.getAttribute('data-sitekey') || el.getAttribute('data-hcaptcha-sitekey') : null;
        }
        """)

        if not site_key:
            return False

        page_url = page.url

        if self.solver:
            token = await self.solver.solve_hcaptcha(page_url, site_key)

            if token:
                await page.evaluate(f"""
                () => {{
                    document.querySelector('[name="h-captcha-response"]').value = '{token}';
                    document.querySelector('[name="g-recaptcha-response"]').value = '{token}';
                }}
                """)
                return True

        # Try clicking checkbox
        checkbox = await page.query_selector("#checkbox, .hcaptcha-checkbox")
        if checkbox:
            await checkbox.click()
            await asyncio.sleep(3)

        return False


class ImageCaptchaSolver:
    """Real image CAPTCHA solver with OCR"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        service: str = "2captcha",
        openai_key: Optional[str] = None,
        anthropic_key: Optional[str] = None
    ):
        self.api_key = api_key
        self.service = service
        self.vision_solver = VisionCaptchaSolver(openai_key, anthropic_key)

        if api_key:
            if service == "2captcha":
                self.api_solver = TwoCaptchaSolver(api_key)
            elif service == "anticaptcha":
                self.api_solver = AntiCaptchaSolver(api_key)
            else:
                self.api_solver = None
        else:
            self.api_solver = None

    async def solve(self, page: Page) -> bool:
        """Solve image CAPTCHA"""
        # Find CAPTCHA image
        img = await page.query_selector(
            "img[alt*='captcha'], img[src*='captcha'], .captcha-image, #captcha-image"
        )

        if not img:
            return False

        # Take screenshot
        screenshot = await img.screenshot()
        img_base64 = base64.b64encode(screenshot).decode()

        text = None

        # Try API solving
        if self.api_solver:
            text = await self.api_solver.solve_image(img_base64)

        # Try Vision AI
        if not text:
            text = await self.vision_solver.solve_with_openai(img_base64)

        if not text:
            text = await self.vision_solver.solve_with_anthropic(img_base64)

        if text:
            # Find input field
            input_field = await page.query_selector(
                "input[name*='captcha'], #captcha-input, .captcha-input, input[type='text']"
            )

            if input_field:
                await input_field.fill(text)
                return True

        return False


class SlideCaptchaSolver:
    """Real slide/jigsaw CAPTCHA solver"""

    def __init__(self, openai_key: Optional[str] = None):
        self.vision_solver = VisionCaptchaSolver(openai_key)

    async def solve(self, page: Page) -> bool:
        """Solve slide CAPTCHA"""
        # Find slider
        slider = await page.query_selector(
            ".slide-verify-slider, .captcha-slider, [class*='slider'], .slider-btn"
        )

        if not slider:
            return False

        # Get slider bounds
        bounds = await slider.bounding_box()
        if not bounds:
            return False

        # Get puzzle images
        bg_img = await page.query_selector(".slide-verify-image, .captcha-bg, [class*='bg-img']")
        piece_img = await page.query_selector(".slide-verify-block, .captcha-piece, [class*='piece']")

        if bg_img and piece_img:
            bg_screenshot = await bg_img.screenshot()
            piece_screenshot = await piece_img.screenshot()

            bg_base64 = base64.b64encode(bg_screenshot).decode()
            piece_base64 = base64.b64encode(piece_screenshot).decode()

            # Use vision to find position
            position = await self.vision_solver.solve_slide_captcha(bg_base64, piece_base64)

            if position:
                # Calculate slide distance
                slide_distance = position * (bounds["width"] / 400)

                # Perform slide
                start_x = bounds["x"] + 10
                start_y = bounds["y"] + bounds["height"] / 2

                await page.mouse.move(start_x, start_y)
                await page.mouse.down()

                # Slide with human-like movement
                steps = 30
                for i in range(steps):
                    progress = i / steps
                    ease = 0.5 - 0.5 * math.cos(progress * math.pi)
                    x = start_x + slide_distance * ease
                    await page.mouse.move(x, start_y + random.gauss(0, 2))
                    await asyncio.sleep(random.uniform(0.01, 0.03))

                await page.mouse.up()
                await asyncio.sleep(1)

                return True

        return False


class ComprehensiveCaptchaSolver:
    """Complete CAPTCHA solver with all strategies"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

        # Initialize solvers
        self.twocaptcha = TwoCaptchaSolver(config.get("twocaptcha_key", "")) if config.get("twocaptcha_key") else None
        self.anticaptcha = AntiCaptchaSolver(config.get("anticaptcha_key", "")) if config.get("anticaptcha_key") else None
        self.vision = VisionCaptchaSolver(
            config.get("openai_key"),
            config.get("anthropic_key")
        )
        self.cloudflare = CloudflareBypasser()
        self.recaptcha = RecaptchaSolver(config.get("twocaptcha_key") or config.get("anticaptcha_key"))
        self.hcaptcha = HcaptchaSolver(config.get("twocaptcha_key") or config.get("anticaptcha_key"))
        self.image = ImageCaptchaSolver(
            config.get("twocaptcha_key") or config.get("anticaptcha_key"),
            openai_key=config.get("openai_key"),
            anthropic_key=config.get("anthropic_key")
        )
        self.slide = SlideCaptchaSolver(config.get("openai_key"))

        # Stats
        self.solved = 0
        self.failed = 0

    async def detect_and_solve(self, page: Page) -> bool:
        """Detect and solve any CAPTCHA on the page"""
        # Check for Cloudflare
        if await page.query_selector("#challenge-running, .cf-browser-verification"):
            if await self.cloudflare.bypass(page):
                self.solved += 1
                return True

        # Check for reCAPTCHA
        if await page.query_selector("iframe[src*='recaptcha'], .g-recaptcha"):
            if await self.recaptcha.solve(page):
                self.solved += 1
                return True

        # Check for hCaptcha
        if await page.query_selector("iframe[src*='hcaptcha'], .h-captcha"):
            if await self.hcaptcha.solve(page):
                self.solved += 1
                return True

        # Check for image CAPTCHA
        if await page.query_selector("img[alt*='captcha'], img[src*='captcha']"):
            if await self.image.solve(page):
                self.solved += 1
                return True

        # Check for slide CAPTCHA
        if await page.query_selector(".slide-verify, .captcha-slider"):
            if await self.slide.solve(page):
                self.solved += 1
                return True

        self.failed += 1
        return False

    async def get_balance(self) -> Dict[str, Optional[float]]:
        """Get balances for all services"""
        balances = {}

        if self.twocaptcha:
            balances["2captcha"] = await self.twocaptcha.get_balance()

        if self.anticaptcha:
            balances["anticaptcha"] = await self.anticaptcha.get_balance()

        return balances

    def get_stats(self) -> Dict[str, int]:
        """Get solving statistics"""
        return {
            "solved": self.solved,
            "failed": self.failed,
            "total": self.solved + self.failed,
            "success_rate": self.solved / (self.solved + self.failed) if (self.solved + self.failed) > 0 else 0
        }
