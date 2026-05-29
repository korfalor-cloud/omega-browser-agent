"""
Main Omega Browser Agent - Orchestrates all components
"""

import asyncio
from typing import Optional, Dict, Any, List
from playwright.async_api import async_playwright, Browser, Page, BrowserContext

from .dom_reader import DOMReader
from .action_executor import ActionExecutor
from .decision_engine import DecisionEngine
from .memory_system import MemorySystem
from .captcha_solver import CaptchaSolver
from .human_behavior import HumanBehavior
from .data_extractor import DataExtractor
from .learning_engine import LearningEngine


class OmegaBrowserAgent:
    """
    Main AI Browser Agent that orchestrates all components.
    Provides a high-level interface for human-like browser interaction.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None

        # Initialize components
        self.dom_reader = DOMReader()
        self.action_executor = None  # Initialized after page is ready
        self.decision_engine = DecisionEngine(self.config.get("ai_model", "gpt-4"))
        self.memory = MemorySystem()
        self.captcha_solver = CaptchaSolver(self.config.get("captcha_api_key"))
        self.human_behavior = HumanBehavior()
        self.data_extractor = DataExtractor()
        self.learning_engine = LearningEngine(self.memory)

        self._is_initialized = False

    async def initialize(self, headless: bool = False):
        """Initialize the browser and all components"""
        self.playwright = await async_playwright().start()

        # Launch browser with human-like settings
        self.browser = await self.playwright.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
            ]
        )

        # Create context with realistic settings
        self.context = await self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="en-US",
            timezone_id="America/New_York",
        )

        # Create page
        self.page = await self.context.new_page()

        # Initialize action executor with page
        self.action_executor = ActionExecutor(self.page, self.human_behavior)

        # Inject stealth scripts
        await self._inject_stealth()

        self._is_initialized = True

    async def _inject_stealth(self):
        """Inject scripts to avoid detection"""
        stealth_script = """
        // Override webdriver property
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });

        // Override plugins
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });

        // Override languages
        Object.defineProperty(navigator, 'languages', {
            get: () => ['en-US', 'en']
        });

        // Override platform
        Object.defineProperty(navigator, 'platform', {
            get: () => 'Win32'
        });

        // Override Chrome
        window.chrome = {
            runtime: {}
        };

        // Override permissions
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
        """
        await self.page.add_init_script(stealth_script)

    async def goto(self, url: str, wait_until: str = "domcontentloaded"):
        """Navigate to a URL with human-like behavior"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        await self.page.goto(url, wait_until=wait_until)
        await self.human_behavior.random_delay(0.5, 1.5)

        # Check for CAPTCHAs
        await self._handle_captchas()

    async def click(self, selector: str, description: Optional[str] = None):
        """Click an element with human-like behavior"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        # Find element using multiple strategies
        element = await self.dom_reader.find_element(self.page, selector, description)

        if element:
            await self.action_executor.click(element)
            await self.human_behavior.random_delay(0.3, 0.8)

            # Check for CAPTCHAs after click
            await self._handle_captchas()
        else:
            raise Exception(f"Could not find element: {selector}")

    async def fill(self, selector: str, text: str, description: Optional[str] = None):
        """Fill an input field with human-like typing"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        element = await self.dom_reader.find_element(self.page, selector, description)

        if element:
            await self.action_executor.fill(element, text)
            await self.human_behavior.random_delay(0.2, 0.5)
        else:
            raise Exception(f"Could not find element: {selector}")

    async def type(self, text: str):
        """Type text with human-like speed"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        await self.action_executor.type_text(text)

    async def press(self, key: str):
        """Press a keyboard key"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        await self.action_executor.press_key(key)
        await self.human_behavior.random_delay(0.1, 0.3)

    async def scroll(self, direction: str = "down", amount: int = 3):
        """Scroll the page with human-like behavior"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        await self.action_executor.scroll(direction, amount)
        await self.human_behavior.random_delay(0.3, 0.8)

    async def wait_for_element(self, selector: str, timeout: int = 10000):
        """Wait for an element to appear"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        await self.page.wait_for_selector(selector, timeout=timeout)

    async def get_page_content(self) -> str:
        """Get the current page content"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        return await self.page.content()

    async def get_page_title(self) -> str:
        """Get the current page title"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        return await self.page.title()

    async def get_page_url(self) -> str:
        """Get the current page URL"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        return self.page.url

    async def extract_content(self, content_type: str = "all") -> Dict[str, Any]:
        """Extract content from the current page"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        return await self.data_extractor.extract(self.page, content_type)

    async def take_screenshot(self, path: Optional[str] = None) -> bytes:
        """Take a screenshot of the current page"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        return await self.page.screenshot(path=path)

    async def _handle_captchas(self):
        """Detect and handle CAPTCHAs"""
        captcha_detected = await self.captcha_solver.detect(self.page)

        if captcha_detected:
            print("CAPTCHA detected! Attempting to solve...")
            success = await self.captcha_solver.solve(self.page)

            if success:
                print("CAPTCHA solved successfully!")
                await self.learning_engine.record_captcha_success(self.page.url)
            else:
                print("Could not solve CAPTCHA automatically.")
                # Could implement human-in-the-loop here

    async def execute_task(self, task: str) -> Dict[str, Any]:
        """Execute a high-level task using AI decision making"""
        if not self._is_initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        # Get current page state
        page_state = await self.dom_reader.get_page_state(self.page)

        # Use decision engine to plan actions
        plan = await self.decision_engine.create_plan(task, page_state)

        # Execute the plan
        results = []
        for step in plan.steps:
            try:
                result = await self._execute_step(step)
                results.append({"step": step, "result": result, "success": True})

                # Learn from success
                await self.learning_engine.record_success(step, result)

            except Exception as e:
                results.append({"step": step, "error": str(e), "success": False})

                # Learn from failure
                await self.learning_engine.record_failure(step, str(e))

        return {
            "task": task,
            "steps_executed": len(results),
            "successful": sum(1 for r in results if r["success"]),
            "results": results
        }

    async def _execute_step(self, step):
        """Execute a single step from a plan"""
        action = step.get("action")
        params = step.get("params", {})

        if action == "navigate":
            return await self.goto(params["url"])
        elif action == "click":
            return await self.click(params["selector"], params.get("description"))
        elif action == "fill":
            return await self.fill(params["selector"], params["text"], params.get("description"))
        elif action == "type":
            return await self.type(params["text"])
        elif action == "press":
            return await self.press(params["key"])
        elif action == "scroll":
            return await self.scroll(params.get("direction", "down"), params.get("amount", 3))
        elif action == "wait":
            await asyncio.sleep(params.get("seconds", 1))
        elif action == "extract":
            return await self.extract_content(params.get("content_type", "all"))
        else:
            raise ValueError(f"Unknown action: {action}")

    async def close(self):
        """Close the browser and cleanup"""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def __aenter__(self):
        await self.initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
