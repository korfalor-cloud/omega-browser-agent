"""
Human Behavior - Simulates realistic human interaction patterns
"""

import asyncio
import random
import math
from typing import Optional
from playwright.async_api import Page, Mouse


class HumanBehavior:
    """
    Simulates human-like behavior for browser interactions.
    Includes natural mouse movement, typing delays, and random pauses.
    """

    def __init__(self):
        self.typing_speed = {
            "min_delay": 50,   # ms between keystrokes
            "max_delay": 150,  # ms between keystrokes
            "mistake_chance": 0.02,  # 2% chance of typo
        }

    async def random_delay(self, min_seconds: float = 0.5, max_seconds: float = 1.5):
        """Random delay to simulate human thinking/pause"""
        delay = random.uniform(min_seconds, max_seconds)
        await asyncio.sleep(delay)

    async def move_mouse(self, mouse: Mouse, target_x: float, target_y: float):
        """Move mouse with human-like curved path"""
        # Get current mouse position (approximate)
        # In real implementation, we'd track mouse position
        start_x = random.randint(100, 500)
        start_y = random.randint(100, 500)

        # Generate bezier curve control points
        control_x1 = start_x + (target_x - start_x) * random.uniform(0.2, 0.4)
        control_y1 = start_y + (target_y - start_y) * random.uniform(0.1, 0.3)
        control_x2 = start_x + (target_x - start_x) * random.uniform(0.6, 0.8)
        control_y2 = start_y + (target_y - start_y) * random.uniform(0.7, 0.9)

        # Move along curve with variable speed
        steps = random.randint(10, 25)

        for i in range(steps + 1):
            t = i / steps

            # Bezier curve formula
            x = (
                (1 - t) ** 3 * start_x
                + 3 * (1 - t) ** 2 * t * control_x1
                + 3 * (1 - t) * t ** 2 * control_x2
                + t ** 3 * target_x
            )
            y = (
                (1 - t) ** 3 * start_y
                + 3 * (1 - t) ** 2 * t * control_y1
                + 3 * (1 - t) * t ** 2 * control_y2
                + t ** 3 * target_y
            )

            # Add slight randomness
            x += random.gauss(0, 2)
            y += random.gauss(0, 2)

            await mouse.move(x, y)

            # Variable speed - faster in middle, slower at start/end
            speed = math.sin(t * math.pi) * 0.02 + 0.005
            await asyncio.sleep(speed + random.uniform(0, 0.01))

    async def type_text(self, page: Page, text: str):
        """Type text with human-like speed and occasional mistakes"""
        for i, char in enumerate(text):
            # Simulate mistake
            if random.random() < self.typing_speed["mistake_chance"]:
                # Type wrong character
                wrong_char = self._get_nearby_key(char)
                await page.keyboard.press(wrong_char)
                await asyncio.sleep(random.uniform(0.1, 0.3))

                # Backspace to correct
                await page.keyboard.press("Backspace")
                await asyncio.sleep(random.uniform(0.05, 0.15))

            # Type correct character
            await page.keyboard.press(char)

            # Random delay between keystrokes
            delay = random.uniform(
                self.typing_speed["min_delay"] / 1000,
                self.typing_speed["max_delay"] / 1000
            )

            # Add micro-pauses for longer words
            if i > 0 and i % random.randint(3, 8) == 0:
                delay += random.uniform(0.05, 0.15)

            await asyncio.sleep(delay)

    def _get_nearby_key(self, char: str) -> str:
        """Get a nearby key on the keyboard for realistic typos"""
        keyboard_layout = {
            'a': ['q', 'w', 's', 'z'],
            'b': ['v', 'g', 'h', 'n'],
            'c': ['x', 'd', 'f', 'v'],
            'd': ['s', 'e', 'r', 'f', 'c', 'x'],
            'e': ['w', 'r', 'd', 's'],
            'f': ['d', 'r', 't', 'g', 'v', 'c'],
            'g': ['f', 't', 'y', 'h', 'b', 'v'],
            'h': ['g', 'y', 'u', 'j', 'n', 'b'],
            'i': ['u', 'o', 'k', 'j'],
            'j': ['h', 'u', 'i', 'k', 'n', 'm'],
            'k': ['j', 'i', 'o', 'l', 'm'],
            'l': ['k', 'o', 'p'],
            'm': ['n', 'j', 'k'],
            'n': ['b', 'h', 'j', 'm'],
            'o': ['i', 'p', 'l', 'k'],
            'p': ['o', 'l'],
            'q': ['w', 'a'],
            'r': ['e', 't', 'f', 'd'],
            's': ['a', 'w', 'e', 'd', 'x', 'z'],
            't': ['r', 'y', 'g', 'f'],
            'u': ['y', 'i', 'j', 'h'],
            'v': ['c', 'f', 'g', 'b'],
            'w': ['q', 'e', 's', 'a'],
            'x': ['z', 's', 'd', 'c'],
            'y': ['t', 'u', 'h', 'g'],
            'z': ['a', 's', 'x'],
        }

        char_lower = char.lower()
        if char_lower in keyboard_layout:
            nearby = random.choice(keyboard_layout[char_lower])
            return nearby.upper() if char.isupper() else nearby

        return char

    async def random_mouse_movement(self, page: Page, bounds: dict):
        """Random mouse movement within page bounds"""
        x = random.randint(int(bounds["x"]), int(bounds["x"] + bounds["width"]))
        y = random.randint(int(bounds["y"]), int(bounds["y"] + bounds["height"]))

        await page.mouse.move(x, y)
        await self.random_delay(0.1, 0.3)

    async def simulate_reading(self, page: Page, duration: float = 2.0):
        """Simulate human reading behavior with random scrolls"""
        start_time = asyncio.get_event_loop().time()

        while asyncio.get_event_loop().time() - start_time < duration:
            # Random small scroll
            if random.random() < 0.3:
                scroll_amount = random.randint(50, 150)
                await page.mouse.wheel(0, scroll_amount)
                await self.random_delay(0.2, 0.5)

            # Random pause (as if reading)
            await self.random_delay(0.3, 0.8)

    async def simulate_thinking(self, duration: float = 1.0):
        """Simulate thinking pause"""
        await self.random_delay(duration * 0.5, duration * 1.5)

    async def random_scroll(self, page: Page):
        """Random scroll behavior"""
        scroll_directions = [
            (0, random.randint(100, 300)),   # Down
            (0, -random.randint(100, 300)),  # Up
            (random.randint(100, 200), 0),   # Right
        ]

        direction = random.choice(scroll_directions)
        await page.mouse.wheel(direction[0], direction[1])
        await self.random_delay(0.2, 0.5)

    async def hover_randomly(self, page: Page):
        """Hover over random elements on the page"""
        elements = await page.query_selector_all("a, button, [role='button']")

        if elements:
            element = random.choice(elements)
            bounds = await element.bounding_box()

            if bounds:
                x = bounds["x"] + bounds["width"] / 2
                y = bounds["y"] + bounds["height"] / 2

                await self.move_mouse(page.mouse, x, y)
                await self.random_delay(0.3, 0.7)
