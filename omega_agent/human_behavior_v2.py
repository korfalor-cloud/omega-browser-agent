"""
Human Behavior V2 - Complete human-like behavior simulation
"""

import asyncio
import random
import math
import time
from typing import Optional, Dict, Any, List, Tuple, Callable
from playwright.async_api import Page, Mouse, Keyboard, ElementHandle


class IdleDetector:
    """Detect and simulate idle periods"""

    def __init__(self):
        self.last_activity = time.time()
        self.idle_threshold = 30  # seconds

    def record_activity(self):
        """Record user activity"""
        self.last_activity = time.time()

    def is_idle(self) -> bool:
        """Check if user is idle"""
        return (time.time() - self.last_activity) > self.idle_threshold

    def get_idle_duration(self) -> float:
        """Get how long user has been idle"""
        return time.time() - self.last_activity

    async def simulate_idle_behavior(self, page: Page, duration: float):
        """Simulate behavior during idle period"""
        behaviors = [
            self._idle_mouse_movement,
            self._idle_scroll,
            self._idle_tab_switch,
            self._idle_window_blur,
        ]

        end_time = time.time() + duration
        while time.time() < end_time:
            behavior = random.choice(behaviors)
            await behavior(page)
            await asyncio.sleep(random.uniform(2, 8))

    async def _idle_mouse_movement(self, page: Page):
        """Random mouse movement during idle"""
        x = random.randint(100, 800)
        y = random.randint(100, 600)
        await page.mouse.move(x, y)

    async def _idle_scroll(self, page: Page):
        """Random scroll during idle"""
        await page.mouse.wheel(0, random.randint(-100, 100))

    async def _idle_tab_switch(self, page: Page):
        """Simulate tab switching during idle"""
        await page.keyboard.press("Alt+Tab")

    async def _idle_window_blur(self, page: Page):
        """Simulate window losing focus"""
        await page.evaluate("window.dispatchEvent(new Event('blur'))")
        await asyncio.sleep(random.uniform(1, 3))
        await page.evaluate("window.dispatchEvent(new Event('focus'))")


class TabSwitcher:
    """Simulate realistic tab switching behavior"""

    def __init__(self):
        self.tab_history: List[str] = []
        self.switch_count = 0

    async def switch_tab(self, page: Page, direction: str = "next"):
        """Switch to next/previous tab"""
        if direction == "next":
            await page.keyboard.press("Control+Tab")
        else:
            await page.keyboard.press("Control+Shift+Tab")

        self.switch_count += 1
        await asyncio.sleep(random.uniform(0.3, 0.8))

    async def switch_to_tab(self, page: Page, tab_index: int):
        """Switch to specific tab by index"""
        await page.keyboard.press(f"Control+{tab_index}")
        await asyncio.sleep(random.uniform(0.3, 0.8))

    async def open_new_tab(self, page: Page, url: Optional[str] = None):
        """Open a new tab"""
        await page.keyboard.press("Control+t")
        await asyncio.sleep(random.uniform(0.5, 1.0))

        if url:
            await page.keyboard.type(url)
            await page.keyboard.press("Enter")

    async def close_tab(self, page: Page):
        """Close current tab"""
        await page.keyboard.press("Control+w")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def reopen_closed_tab(self, page: Page):
        """Reopen closed tab"""
        await page.keyboard.press("Control+Shift+t")
        await asyncio.sleep(random.uniform(0.5, 1.0))

    def should_switch_tab(self) -> bool:
        """Determine if we should switch tabs based on behavior"""
        # More likely to switch if haven't switched recently
        if self.switch_count < 3:
            return random.random() < 0.3
        return random.random() < 0.1


class WindowFocusManager:
    """Manage window focus and blur events"""

    def __init__(self):
        self.is_focused = True
        self.focus_changes = 0

    async def blur_window(self, page: Page):
        """Simulate window losing focus"""
        await page.evaluate("""
        () => {
            window.dispatchEvent(new Event('blur'));
            document.dispatchEvent(new Event('visibilitychange'));
            Object.defineProperty(document, 'hidden', { value: true });
        }
        """)
        self.is_focused = False
        self.focus_changes += 1

    async def focus_window(self, page: Page):
        """Simulate window gaining focus"""
        await page.evaluate("""
        () => {
            Object.defineProperty(document, 'hidden', { value: false });
            document.dispatchEvent(new Event('visibilitychange'));
            window.dispatchEvent(new Event('focus'));
        }
        """)
        self.is_focused = True
        self.focus_changes += 1

    async def simulate_focus_loss(self, page: Page, duration: float = 2.0):
        """Simulate temporary focus loss"""
        await self.blur_window(page)
        await asyncio.sleep(duration)
        await self.focus_window(page)

    def should_lose_focus(self) -> bool:
        """Determine if window should lose focus"""
        return random.random() < 0.05


class MouseJitter:
    """Simulate micro-movements when mouse is idle"""

    def __init__(self):
        self.last_position = (0, 0)
        self.jitter_range = 5  # pixels

    async def jitter(self, page: Page, x: int, y: int):
        """Apply jitter to mouse position"""
        jitter_x = x + random.randint(-self.jitter_range, self.jitter_range)
        jitter_y = y + random.randint(-self.jitter_range, self.jitter_range)

        await page.mouse.move(jitter_x, jitter_y)
        self.last_position = (jitter_x, jitter_y)

    async def idle_jitter(self, page: Page):
        """Apply jitter when mouse is idle"""
        x, y = self.last_position
        await self.jitter(page, x, y)
        await asyncio.sleep(random.uniform(0.1, 0.3))

    async def continuous_jitter(self, page: Page, duration: float):
        """Apply continuous jitter for a duration"""
        end_time = time.time() + duration
        while time.time() < end_time:
            await self.idle_jitter(page)
            await asyncio.sleep(random.uniform(0.5, 2.0))


class ScrollMomentum:
    """Simulate natural scroll momentum and deceleration"""

    def __init__(self):
        self.velocity = 0
        self.friction = 0.95

    async def scroll_with_momentum(self, page: Page, initial_velocity: int):
        """Scroll with momentum and deceleration"""
        self.velocity = initial_velocity

        while abs(self.velocity) > 1:
            await page.mouse.wheel(0, int(self.velocity))
            self.velocity *= self.friction
            await asyncio.sleep(0.016)  # ~60fps

    async def natural_scroll(self, page: Page, amount: int, direction: str = "down"):
        """Scroll with natural feel"""
        # Start with faster speed, decelerate
        steps = random.randint(5, 15)
        for i in range(steps):
            # Ease in-out
            progress = i / steps
            speed = math.sin(progress * math.pi)
            scroll_amount = int(amount * speed / steps)

            if direction == "down":
                await page.mouse.wheel(0, scroll_amount)
            elif direction == "up":
                await page.mouse.wheel(0, -scroll_amount)
            elif direction == "right":
                await page.mouse.wheel(scroll_amount, 0)
            elif direction == "left":
                await page.mouse.wheel(-scroll_amount, 0)

            await asyncio.sleep(random.uniform(0.01, 0.03))

    async def elastic_scroll(self, page: Page, amount: int):
        """Scroll with elastic bounce at boundaries"""
        # Scroll main amount
        await page.mouse.wheel(0, amount)
        await asyncio.sleep(0.1)

        # Small bounce back
        bounce = int(amount * 0.1)
        await page.mouse.wheel(0, -bounce)
        await asyncio.sleep(0.05)

        # Settle
        await page.mouse.wheel(0, int(bounce * 0.3))


class KeyboardShortcuts:
    """Handle keyboard shortcuts like a human"""

    def __init__(self):
        self.clipboard = ""

    async def copy(self, page: Page):
        """Copy selected text"""
        await page.keyboard.press("Control+c")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def paste(self, page: Page):
        """Paste from clipboard"""
        await page.keyboard.press("Control+v")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def cut(self, page: Page):
        """Cut selected text"""
        await page.keyboard.press("Control+x")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def select_all(self, page: Page):
        """Select all text"""
        await page.keyboard.press("Control+a")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def undo(self, page: Page):
        """Undo last action"""
        await page.keyboard.press("Control+z")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def redo(self, page: Page):
        """Redo last action"""
        await page.keyboard.press("Control+Shift+z")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def find(self, page: Page, text: str):
        """Open find and search for text"""
        await page.keyboard.press("Control+f")
        await asyncio.sleep(random.uniform(0.3, 0.5))
        await page.keyboard.type(text)
        await page.keyboard.press("Enter")

    async def save(self, page: Page):
        """Trigger save"""
        await page.keyboard.press("Control+s")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def refresh(self, page: Page):
        """Refresh page"""
        await page.keyboard.press("F5")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def go_back(self, page: Page):
        """Go back in history"""
        await page.keyboard.press("Alt+ArrowLeft")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def go_forward(self, page: Page):
        """Go forward in history"""
        await page.keyboard.press("Alt+ArrowRight")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def new_tab(self, page: Page):
        """Open new tab"""
        await page.keyboard.press("Control+t")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def close_tab(self, page: Page):
        """Close current tab"""
        await page.keyboard.press("Control+w")
        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def reopen_tab(self, page: Page):
        """Reopen closed tab"""
        await page.keyboard.press("Control+Shift+t")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def next_tab(self, page: Page):
        """Switch to next tab"""
        await page.keyboard.press("Control+Tab")
        await asyncio.sleep(random.uniform(0.2, 0.4))

    async def prev_tab(self, page: Page):
        """Switch to previous tab"""
        await page.keyboard.press("Control+Shift+Tab")
        await asyncio.sleep(random.uniform(0.2, 0.4))

    async def address_bar(self, page: Page):
        """Focus address bar"""
        await page.keyboard.press("Control+l")
        await asyncio.sleep(random.uniform(0.2, 0.3))

    async def scroll_to_top(self, page: Page):
        """Scroll to top of page"""
        await page.keyboard.press("Home")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def scroll_to_bottom(self, page: Page):
        """Scroll to bottom of page"""
        await page.keyboard.press("End")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def page_down(self, page: Page):
        """Scroll down one page"""
        await page.keyboard.press("PageDown")
        await asyncio.sleep(random.uniform(0.3, 0.5))

    async def page_up(self, page: Page):
        """Scroll up one page"""
        await page.keyboard.press("PageUp")
        await asyncio.sleep(random.uniform(0.3, 0.5))


class CopyPasteBehavior:
    """Simulate realistic copy/paste behavior"""

    def __init__(self):
        self.clipboard = ""
        self.copy_count = 0
        self.paste_count = 0

    async def copy_text(self, page: Page, selector: Optional[str] = None):
        """Copy text with human-like behavior"""
        if selector:
            # Click to select
            await page.click(selector)
            await asyncio.sleep(random.uniform(0.1, 0.2))

        # Select all
        await page.keyboard.press("Control+a")
        await asyncio.sleep(random.uniform(0.1, 0.3))

        # Copy
        await page.keyboard.press("Control+c")
        self.copy_count += 1

        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def paste_text(self, page: Page, text: Optional[str] = None):
        """Paste text with human-like behavior"""
        if text:
            # Use clipboard API
            await page.evaluate(f"navigator.clipboard.writeText('{text}')")
            self.clipboard = text

        await page.keyboard.press("Control+v")
        self.paste_count += 1

        await asyncio.sleep(random.uniform(0.1, 0.2))

    async def type_slowly(self, page: Page, text: str):
        """Type text slowly like pasting from external source"""
        for char in text:
            await page.keyboard.press(char)
            await asyncio.sleep(random.uniform(0.02, 0.05))

    async def cut_text(self, page: Page):
        """Cut selected text"""
        await page.keyboard.press("Control+x")
        await asyncio.sleep(random.uniform(0.1, 0.2))


class TouchSimulator:
    """Simulate touch interactions for mobile emulation"""

    def __init__(self):
        self.touch_points = []

    async def tap(self, page: Page, x: int, y: int):
        """Simulate a tap"""
        await page.evaluate(f"""
        () => {{
            const touch = new Touch({{
                identifier: 0,
                target: document.elementFromPoint({x}, {y}),
                clientX: {x},
                clientY: {y},
                pageX: {x},
                pageY: {y}
            }});

            const touchStart = new TouchEvent('touchstart', {{
                touches: [touch],
                targetTouches: [touch],
                changedTouches: [touch],
                bubbles: true
            }});

            const touchEnd = new TouchEvent('touchend', {{
                touches: [],
                targetTouches: [],
                changedTouches: [touch],
                bubbles: true
            }});

            document.elementFromPoint({x}, {y}).dispatchEvent(touchStart);
            setTimeout(() => {{
                document.elementFromPoint({x}, {y}).dispatchEvent(touchEnd);
            }}, 100);
        }}
        """)

    async def long_press(self, page: Page, x: int, y: int, duration: float = 1.0):
        """Simulate a long press"""
        await page.evaluate(f"""
        () => {{
            const touch = new Touch({{
                identifier: 0,
                target: document.elementFromPoint({x}, {y}),
                clientX: {x},
                clientY: {y},
                pageX: {x},
                pageY: {y}
            }});

            const touchStart = new TouchEvent('touchstart', {{
                touches: [touch],
                targetTouches: [touch],
                changedTouches: [touch],
                bubbles: true
            }});

            document.elementFromPoint({x}, {y}).dispatchEvent(touchStart);

            setTimeout(() => {{
                const touchEnd = new TouchEvent('touchend', {{
                    touches: [],
                    targetTouches: [],
                    changedTouches: [touch],
                    bubbles: true
                }});
                document.elementFromPoint({x}, {y}).dispatchEvent(touchEnd);
            }}, {int(duration * 1000)});
        }}
        """)

    async def swipe(
        self,
        page: Page,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration: float = 0.5
    ):
        """Simulate a swipe gesture"""
        steps = int(duration * 60)  # 60fps
        for i in range(steps):
            progress = i / steps
            current_x = start_x + (end_x - start_x) * progress
            current_y = start_y + (end_y - start_y) * progress

            await page.evaluate(f"""
            () => {{
                const touch = new Touch({{
                    identifier: 0,
                    target: document.elementFromPoint({current_x}, {current_y}),
                    clientX: {current_x},
                    clientY: {current_y},
                    pageX: {current_x},
                    pageY: {current_y}
                }});

                const touchMove = new TouchEvent('touchmove', {{
                    touches: [touch],
                    targetTouches: [touch],
                    changedTouches: [touch],
                    bubbles: true
                }});

                document.elementFromPoint({current_x}, {current_y}).dispatchEvent(touchMove);
            }}
            """)

            await asyncio.sleep(1 / 60)

        # Touch end
        await page.evaluate(f"""
        () => {{
            const touch = new Touch({{
                identifier: 0,
                target: document.elementFromPoint({end_x}, {end_y}),
                clientX: {end_x},
                clientY: {end_y},
                pageX: {end_x},
                pageY: {end_y}
            }});

            const touchEnd = new TouchEvent('touchend', {{
                touches: [],
                targetTouches: [],
                changedTouches: [touch],
                bubbles: true
            }});

            document.elementFromPoint({end_x}, {end_y}).dispatchEvent(touchEnd);
        }}
        """)


class PinchZoomSimulator:
    """Simulate pinch/zoom gestures"""

    async def zoom_in(self, page: Page, x: int, y: int, scale: float = 2.0):
        """Simulate zoom in"""
        await page.evaluate(f"""
        () => {{
            const target = document.elementFromPoint({x}, {y});
            const wheelEvent = new WheelEvent('wheel', {{
                clientX: {x},
                clientY: {y},
                deltaY: -100,
                ctrlKey: true,
                bubbles: true
            }});
            target.dispatchEvent(wheelEvent);
        }}
        """)

    async def zoom_out(self, page: Page, x: int, y: int, scale: float = 0.5):
        """Simulate zoom out"""
        await page.evaluate(f"""
        () => {{
            const target = document.elementFromPoint({x}, {y});
            const wheelEvent = new WheelEvent('wheel', {{
                clientX: {x},
                clientY: {y},
                deltaY: 100,
                ctrlKey: true,
                bubbles: true
            }});
            target.dispatchEvent(wheelEvent);
        }}
        """)

    async def pinch(self, page: Page, x: int, y: int, scale: float):
        """Simulate pinch gesture"""
        await page.evaluate(f"""
        () => {{
            const target = document.elementFromPoint({x}, {y});

            // Create two touch points
            const touch1 = new Touch({{
                identifier: 0,
                target: target,
                clientX: {x} - 50,
                clientY: {y},
                pageX: {x} - 50,
                pageY: {y}
            }});

            const touch2 = new Touch({{
                identifier: 1,
                target: target,
                clientX: {x} + 50,
                clientY: {y},
                pageX: {x} + 50,
                pageY: {y}
            }});

            // Start touches
            const touchStart = new TouchEvent('touchstart', {{
                touches: [touch1, touch2],
                targetTouches: [touch1, touch2],
                changedTouches: [touch1, touch2],
                bubbles: true
            }});
            target.dispatchEvent(touchStart);

            // Move touches (zoom)
            const distance = {scale} * 50;
            const newTouch1 = new Touch({{
                identifier: 0,
                target: target,
                clientX: {x} - distance,
                clientY: {y},
                pageX: {x} - distance,
                pageY: {y}
            }});

            const newTouch2 = new Touch({{
                identifier: 1,
                target: target,
                clientX: {x} + distance,
                clientY: {y},
                pageX: {x} + distance,
                pageY: {y}
            }});

            const touchMove = new TouchEvent('touchmove', {{
                touches: [newTouch1, newTouch2],
                targetTouches: [newTouch1, newTouch2],
                changedTouches: [newTouch1, newTouch2],
                bubbles: true
            }});
            target.dispatchEvent(touchMove);

            // End touches
            const touchEnd = new TouchEvent('touchend', {{
                touches: [],
                targetTouches: [],
                changedTouches: [newTouch1, newTouch2],
                bubbles: true
            }});
            target.dispatchEvent(touchEnd);
        }}
        """)


class OrientationSimulator:
    """Simulate device orientation changes"""

    ORIENTATIONS = {
        "portrait": {"alpha": 0, "beta": 0, "gamma": 0},
        "landscape": {"alpha": 90, "beta": 0, "gamma": 90},
        "portrait_inverted": {"alpha": 180, "beta": 0, "gamma": 0},
        "landscape_inverted": {"alpha": 270, "beta": 0, "gamma": -90},
    }

    async def set_orientation(self, page: Page, orientation: str):
        """Set device orientation"""
        if orientation in self.ORIENTATIONS:
            angles = self.ORIENTATIONS[orientation]
            await page.evaluate(f"""
            () => {{
                const event = new DeviceOrientationEvent('deviceorientation', {{
                    alpha: {angles['alpha']},
                    beta: {angles['beta']},
                    gamma: {angles['gamma']},
                    absolute: false
                }});
                window.dispatchEvent(event);
            }}
            """)

    async def rotate(self, page: Page, angle: float):
        """Rotate device by angle"""
        await page.evaluate(f"""
        () => {{
            const event = new DeviceOrientationEvent('deviceorientation', {{
                alpha: {angle},
                beta: 0,
                gamma: 0,
                absolute: false
            }});
            window.dispatchEvent(event);
        }}
        """)


class BatterySimulator:
    """Simulate battery status"""

    def __init__(self):
        self.level = 1.0
        self.charging = True
        self.charging_time = 0
        self.discharging_time = float('inf')

    async def set_battery(self, page: Page, level: float, charging: bool):
        """Set battery status"""
        self.level = max(0, min(1, level))
        self.charging = charging

        await page.evaluate(f"""
        () => {{
            const battery = {{
                charging: {str(charging).lower()},
                chargingTime: {0 if charging else 'Infinity'},
                dischargingTime: {0 if not charging else 'Infinity'},
                level: {self.level},
                addEventListener: () => {{}},
                removeEventListener: () => {{}},
                dispatchEvent: () => {{}}
            }};

            if (navigator.getBattery) {{
                navigator.getBattery = () => Promise.resolve(battery);
            }}
        }}
        """)

    async def simulate_drain(self, page: Page, rate: float = 0.01):
        """Simulate battery drain"""
        self.level -= rate
        if self.level < 0:
            self.level = 0
        await self.set_battery(page, self.level, self.charging)


class DeviceMotionSimulator:
    """Simulate device motion (accelerometer, gyroscope)"""

    async def simulate_shake(self, page: Page, intensity: float = 1.0):
        """Simulate device shake"""
        for _ in range(5):
            x = random.uniform(-10, 10) * intensity
            y = random.uniform(-10, 10) * intensity
            z = random.uniform(-10, 10) * intensity

            await page.evaluate(f"""
            () => {{
                const event = new DeviceMotionEvent('devicemotion', {{
                    acceleration: {{
                        x: {x},
                        y: {y},
                        z: {z}
                    }},
                    accelerationIncludingGravity: {{
                        x: {x},
                        y: {y + 9.8},
                        z: {z}
                    }},
                    rotationRate: {{
                        alpha: 0,
                        beta: 0,
                        gamma: 0
                    }},
                    interval: 16
                }});
                window.dispatchEvent(event);
            }}
            """)

            await asyncio.sleep(0.1)

    async def simulate_tilt(self, page: Page, beta: float, gamma: float):
        """Simulate device tilt"""
        await page.evaluate(f"""
        () => {{
            const event = new DeviceMotionEvent('devicemotion', {{
                acceleration: {{ x: 0, y: 0, z: 0 }},
                accelerationIncludingGravity: {{
                    x: {math.sin(gamma * math.pi / 180) * 9.8},
                    y: {math.cos(beta * math.pi / 180) * 9.8},
                    z: {math.sin(beta * math.pi / 180) * 9.8}
                }},
                rotationRate: {{
                    alpha: 0,
                    beta: {beta},
                    gamma: {gamma}
                }},
                interval: 16
            }});
            window.dispatchEvent(event);
        }}
        """)


class GeolocationSimulator:
    """Simulate geolocation with realistic coordinates"""

    MAJOR_CITIES = {
        "new_york": {"lat": 40.7128, "lng": -74.0060},
        "los_angeles": {"lat": 34.0522, "lng": -118.2437},
        "london": {"lat": 51.5074, "lng": -0.1278},
        "paris": {"lat": 48.8566, "lng": 2.3522},
        "tokyo": {"lat": 35.6762, "lng": 139.6503},
        "sydney": {"lat": -33.8688, "lng": 151.2093},
        "dubai": {"lat": 25.2048, "lng": 55.2708},
        "singapore": {"lat": 1.3521, "lng": 103.8198},
    }

    async def set_location(self, page: Page, city: str):
        """Set location to a major city"""
        if city in self.MAJOR_CITIES:
            coords = self.MAJOR_CITIES[city]
            await page.context.set_geolocation({
                "latitude": coords["lat"],
                "longitude": coords["lng"],
                "accuracy": 100
            })

    async def set_custom_location(self, page: Page, lat: float, lng: float):
        """Set custom location"""
        await page.context.set_geolocation({
            "latitude": lat,
            "longitude": lng,
            "accuracy": 100
        })

    async def simulate_movement(
        self,
        page: Page,
        start_lat: float,
        start_lng: float,
        end_lat: float,
        end_lng: float,
        steps: int = 10
    ):
        """Simulate movement between two points"""
        for i in range(steps):
            progress = i / steps
            lat = start_lat + (end_lat - start_lat) * progress
            lng = start_lng + (end_lng - start_lng) * progress

            await page.context.set_geolocation({
                "latitude": lat,
                "longitude": lng,
                "accuracy": 100
            })

            await asyncio.sleep(random.uniform(0.5, 2.0))

    async def add_noise(self, page: Page, lat: float, lng: float, radius: float = 0.001):
        """Add GPS noise to location"""
        noisy_lat = lat + random.uniform(-radius, radius)
        noisy_lng = lng + random.uniform(-radius, radius)

        await page.context.set_geolocation({
            "latitude": noisy_lat,
            "longitude": noisy_lng,
            "accuracy": random.uniform(50, 200)
        })


class CookieConsentHandler:
    """Handle cookie consent popups"""

    CONSENT_SELECTORS = [
        # Common cookie consent buttons
        "button:has-text('Accept')",
        "button:has-text('Accept All')",
        "button:has-text('Accept Cookies')",
        "button:has-text('I Accept')",
        "button:has-text('Agree')",
        "button:has-text('Allow')",
        "button:has-text('Allow All')",
        "button:has-text('OK')",
        "button:has-text('Got It')",
        "button:has-text('Continue')",
        "button:has-text('I Agree')",
        "[id*='cookie'] button",
        "[class*='cookie'] button",
        "[id*='consent'] button",
        "[class*='consent'] button",
        "[id*='gdpr'] button",
        "[class*='gdpr'] button",
        "[data-testid*='cookie'] button",
        "[aria-label*='cookie'] button",
        "[aria-label*='consent'] button",
    ]

    REJECT_SELECTORS = [
        "button:has-text('Reject')",
        "button:has-text('Reject All')",
        "button:has-text('Decline')",
        "button:has-text('Deny')",
        "button:has-text('Necessary Only')",
        "button:has-text('Essential Only')",
    ]

    async def handle(self, page: Page, accept: bool = True) -> bool:
        """Handle cookie consent popup"""
        selectors = self.CONSENT_SELECTORS if accept else self.REJECT_SELECTORS

        for selector in selectors:
            try:
                button = await page.query_selector(selector)
                if button and await button.is_visible():
                    await button.click()
                    await asyncio.sleep(0.5)
                    return True
            except Exception:
                continue

        return False

    async def detect(self, page: Page) -> bool:
        """Detect if cookie consent popup is present"""
        all_selectors = self.CONSENT_SELECTORS + self.REJECT_SELECTORS

        for selector in all_selectors:
            try:
                button = await page.query_selector(selector)
                if button and await button.is_visible():
                    return True
            except Exception:
                continue

        return False


class DoNotTrackManager:
    """Manage Do Not Track settings"""

    async def enable(self, page: Page):
        """Enable Do Not Track"""
        await page.evaluate("""
        () => {
            Object.defineProperty(navigator, 'doNotTrack', {
                get: () => '1'
            });
        }
        """)

    async def disable(self, page: Page):
        """Disable Do Not Track"""
        await page.evaluate("""
        () => {
            Object.defineProperty(navigator, 'doNotTrack', {
                get: () => '0'
            });
        }
        """)


class HumanBehaviorV2:
    """
    Complete human behavior simulation with all features
    """

    def __init__(self):
        # Core behaviors
        self.typing_speed = {"min_delay": 50, "max_delay": 150, "mistake_chance": 0.02}

        # Sub-managers
        self.idle_detector = IdleDetector()
        self.tab_switcher = TabSwitcher()
        self.window_focus = WindowFocusManager()
        self.mouse_jitter = MouseJitter()
        self.scroll_momentum = ScrollMomentum()
        self.keyboard = KeyboardShortcuts()
        self.copy_paste = CopyPasteBehavior()
        self.touch = TouchSimulator()
        self.pinch_zoom = PinchZoomSimulator()
        self.orientation = OrientationSimulator()
        self.battery = BatterySimulator()
        self.device_motion = DeviceMotionSimulator()
        self.geolocation = GeolocationSimulator()
        self.cookie_consent = CookieConsentHandler()
        self.dnt = DoNotTrackManager()

    async def random_delay(self, min_seconds: float = 0.5, max_seconds: float = 1.5):
        """Random delay"""
        await asyncio.sleep(random.uniform(min_seconds, max_seconds))

    async def move_mouse(self, mouse: Mouse, target_x: float, target_y: float):
        """Move mouse with human-like curve"""
        start_x = random.randint(100, 500)
        start_y = random.randint(100, 500)

        control_x1 = start_x + (target_x - start_x) * random.uniform(0.2, 0.4)
        control_y1 = start_y + (target_y - start_y) * random.uniform(0.1, 0.3)
        control_x2 = start_x + (target_x - start_x) * random.uniform(0.6, 0.8)
        control_y2 = start_y + (target_y - start_y) * random.uniform(0.7, 0.9)

        steps = random.randint(10, 25)
        for i in range(steps + 1):
            t = i / steps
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

            x += random.gauss(0, 2)
            y += random.gauss(0, 2)

            await mouse.move(x, y)
            speed = math.sin(t * math.pi) * 0.02 + 0.005
            await asyncio.sleep(speed + random.uniform(0, 0.01))

    async def type_text(self, page: Page, text: str):
        """Type text with human-like speed and mistakes"""
        for i, char in enumerate(text):
            if random.random() < self.typing_speed["mistake_chance"]:
                wrong_char = self._get_nearby_key(char)
                await page.keyboard.press(wrong_char)
                await asyncio.sleep(random.uniform(0.1, 0.3))
                await page.keyboard.press("Backspace")
                await asyncio.sleep(random.uniform(0.05, 0.15))

            await page.keyboard.press(char)

            delay = random.uniform(
                self.typing_speed["min_delay"] / 1000,
                self.typing_speed["max_delay"] / 1000
            )

            if i > 0 and i % random.randint(3, 8) == 0:
                delay += random.uniform(0.05, 0.15)

            await asyncio.sleep(delay)
            self.idle_detector.record_activity()

    def _get_nearby_key(self, char: str) -> str:
        """Get nearby key for realistic typos"""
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

    async def simulate_reading(self, page: Page, duration: float = 2.0):
        """Simulate reading behavior"""
        start_time = time.time()
        while time.time() - start_time < duration:
            if random.random() < 0.3:
                await page.mouse.wheel(0, random.randint(50, 150))
                await self.random_delay(0.2, 0.5)
            await self.random_delay(0.3, 0.8)
            self.idle_detector.record_activity()

    async def handle_cookie_consent(self, page: Page, accept: bool = True) -> bool:
        """Handle cookie consent popup"""
        return await self.cookie_consent.handle(page, accept)
