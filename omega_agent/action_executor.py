"""
Action Executor - Performs human-like interactions with page elements
"""

import asyncio
import random
from typing import Optional, Dict, Any
from playwright.async_api import Page, ElementHandle, Mouse

from .human_behavior import HumanBehavior


class ActionExecutor:
    """
    Executes actions on page elements with human-like behavior.
    """

    def __init__(self, page: Page, human_behavior: HumanBehavior):
        self.page = page
        self.human_behavior = human_behavior

    async def click(self, element: ElementHandle):
        """Click an element with human-like mouse movement"""
        # Get element bounds
        bounds = await element.bounding_box()

        if not bounds:
            raise Exception("Element not visible or has no bounds")

        # Calculate click point (slightly randomized within element)
        x = bounds["x"] + bounds["width"] * random.uniform(0.3, 0.7)
        y = bounds["y"] + bounds["height"] * random.uniform(0.3, 0.7)

        # Move mouse with human-like curve
        await self.human_behavior.move_mouse(self.page.mouse, x, y)

        # Small delay before click
        await self.human_behavior.random_delay(0.05, 0.15)

        # Click
        await self.page.mouse.click(x, y)

    async def fill(self, element: ElementHandle, text: str):
        """Fill an input field with human-like typing"""
        # Click the element first
        await self.click(element)

        # Clear existing text
        await element.press("Control+a")
        await self.human_behavior.random_delay(0.1, 0.2)

        # Type with human-like speed
        await self.human_behavior.type_text(self.page, text)

    async def type_text(self, text: str):
        """Type text with human-like speed"""
        await self.human_behavior.type_text(self.page, text)

    async def press_key(self, key: str):
        """Press a keyboard key"""
        await self.page.keyboard.press(key)

    async def scroll(self, direction: str = "down", amount: int = 3):
        """Scroll the page with human-like behavior"""
        for _ in range(amount):
            if direction == "down":
                await self.page.mouse.wheel(0, random.randint(100, 300))
            elif direction == "up":
                await self.page.mouse.wheel(0, -random.randint(100, 300))
            elif direction == "right":
                await self.page.mouse.wheel(random.randint(100, 300), 0)
            elif direction == "left":
                await self.page.mouse.wheel(-random.randint(100, 300), 0)

            await self.human_behavior.random_delay(0.1, 0.3)

    async def hover(self, element: ElementHandle):
        """Hover over an element"""
        bounds = await element.bounding_box()

        if not bounds:
            raise Exception("Element not visible or has no bounds")

        x = bounds["x"] + bounds["width"] / 2
        y = bounds["y"] + bounds["height"] / 2

        await self.human_behavior.move_mouse(self.page.mouse, x, y)

    async def drag(self, source: ElementHandle, target: ElementHandle):
        """Drag from source to target element"""
        source_bounds = await source.bounding_box()
        target_bounds = await target.bounding_box()

        if not source_bounds or not target_bounds:
            raise Exception("Source or target element not visible")

        # Start position
        start_x = source_bounds["x"] + source_bounds["width"] / 2
        start_y = source_bounds["y"] + source_bounds["height"] / 2

        # End position
        end_x = target_bounds["x"] + target_bounds["width"] / 2
        end_y = target_bounds["y"] + target_bounds["height"] / 2

        # Move to start
        await self.human_behavior.move_mouse(self.page.mouse, start_x, start_y)
        await self.human_behavior.random_delay(0.1, 0.2)

        # Press and hold
        await self.page.mouse.down()
        await self.human_behavior.random_delay(0.1, 0.2)

        # Move to end with human-like curve
        await self.human_behavior.move_mouse(self.page.mouse, end_x, end_y)
        await self.human_behavior.random_delay(0.1, 0.2)

        # Release
        await self.page.mouse.up()

    async def select_option(self, element: ElementHandle, value: str):
        """Select an option from a dropdown"""
        await element.select_option(value=value)
        await self.human_behavior.random_delay(0.2, 0.4)

    async def check_checkbox(self, element: ElementHandle, checked: bool = True):
        """Check or uncheck a checkbox"""
        is_checked = await element.is_checked()

        if is_checked != checked:
            await self.click(element)
            await self.human_behavior.random_delay(0.1, 0.2)

    async def upload_file(self, element: ElementHandle, file_path: str):
        """Upload a file"""
        await element.set_input_files(file_path)
        await self.human_behavior.random_delay(0.3, 0.5)

    async def focus(self, element: ElementHandle):
        """Focus on an element"""
        await element.focus()
        await self.human_behavior.random_delay(0.1, 0.2)

    async def blur(self, element: ElementHandle):
        """Remove focus from an element"""
        await element.blur()
        await self.human_behavior.random_delay(0.1, 0.2)

    async def double_click(self, element: ElementHandle):
        """Double click an element"""
        bounds = await element.bounding_box()

        if not bounds:
            raise Exception("Element not visible or has no bounds")

        x = bounds["x"] + bounds["width"] / 2
        y = bounds["y"] + bounds["height"] / 2

        await self.human_behavior.move_mouse(self.page.mouse, x, y)
        await self.human_behavior.random_delay(0.05, 0.1)
        await self.page.mouse.dblclick(x, y)

    async def right_click(self, element: ElementHandle):
        """Right click an element (context menu)"""
        bounds = await element.bounding_box()

        if not bounds:
            raise Exception("Element not visible or has no bounds")

        x = bounds["x"] + bounds["width"] / 2
        y = bounds["y"] + bounds["height"] / 2

        await self.human_behavior.move_mouse(self.page.mouse, x, y)
        await self.human_behavior.random_delay(0.05, 0.1)
        await self.page.mouse.click(x, y, button="right")
