"""
DOM Reader - Live DOM interaction and element finding
"""

import asyncio
from typing import Optional, Dict, Any, List
from playwright.async_api import Page, ElementHandle


class DOMReader:
    """
    Reads and interacts with the live DOM structure.
    Uses multiple strategies to find elements like a human would.
    """

    def __init__(self):
        self._selector_cache = {}

    async def get_page_state(self, page: Page) -> Dict[str, Any]:
        """Get comprehensive page state for AI decision making"""
        state = {
            "url": page.url,
            "title": await page.title(),
            "interactive_elements": await self._get_interactive_elements(page),
            "headings": await self._get_headings(page),
            "links": await self._get_links(page),
            "forms": await self._get_forms(page),
            "text_content": await self._get_main_text(page),
            "accessibility_tree": await self._get_accessibility_tree(page),
        }
        return state

    async def _get_interactive_elements(self, page: Page) -> List[Dict[str, Any]]:
        """Get all interactive elements (buttons, inputs, links, etc.)"""
        elements = await page.evaluate("""
        () => {
            const elements = [];

            // Buttons
            document.querySelectorAll('button, [role="button"], input[type="button"], input[type="submit"]').forEach(el => {
                elements.push({
                    type: 'button',
                    text: el.textContent?.trim() || el.value || '',
                    id: el.id,
                    classes: el.className,
                    ariaLabel: el.getAttribute('aria-label'),
                    disabled: el.disabled,
                    visible: el.offsetParent !== null,
                    tag: el.tagName.toLowerCase()
                });
            });

            // Inputs
            document.querySelectorAll('input, textarea, select').forEach(el => {
                elements.push({
                    type: 'input',
                    inputType: el.type || 'text',
                    name: el.name,
                    id: el.id,
                    placeholder: el.placeholder,
                    value: el.value,
                    ariaLabel: el.getAttribute('aria-label'),
                    visible: el.offsetParent !== null,
                    tag: el.tagName.toLowerCase()
                });
            });

            // Links
            document.querySelectorAll('a[href]').forEach(el => {
                elements.push({
                    type: 'link',
                    text: el.textContent?.trim() || '',
                    href: el.href,
                    id: el.id,
                    ariaLabel: el.getAttribute('aria-label'),
                    visible: el.offsetParent !== null,
                    tag: 'a'
                });
            });

            // Clickable elements
            document.querySelectorAll('[onclick], [role="link"], [role="menuitem"], [tabindex]').forEach(el => {
                if (!elements.find(e => e.id === el.id)) {
                    elements.push({
                        type: 'clickable',
                        text: el.textContent?.trim() || '',
                        id: el.id,
                        classes: el.className,
                        ariaLabel: el.getAttribute('aria-label'),
                        role: el.getAttribute('role'),
                        visible: el.offsetParent !== null,
                        tag: el.tagName.toLowerCase()
                    });
                }
            });

            return elements.filter(el => el.visible);
        }
        """)
        return elements

    async def _get_headings(self, page: Page) -> List[Dict[str, str]]:
        """Get all headings for page structure understanding"""
        return await page.evaluate("""
        () => {
            const headings = [];
            document.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach(h => {
                headings.push({
                    level: h.tagName,
                    text: h.textContent?.trim() || ''
                });
            });
            return headings;
        }
        """)

    async def _get_links(self, page: Page) -> List[Dict[str, str]]:
        """Get all visible links"""
        return await page.evaluate("""
        () => {
            const links = [];
            document.querySelectorAll('a[href]').forEach(a => {
                if (a.offsetParent !== null) {
                    links.push({
                        text: a.textContent?.trim() || '',
                        href: a.href,
                        title: a.title || ''
                    });
                }
            });
            return links;
        }
        """)

    async def _get_forms(self, page: Page) -> List[Dict[str, Any]]:
        """Get all forms and their fields"""
        return await page.evaluate("""
        () => {
            const forms = [];
            document.querySelectorAll('form').forEach(form => {
                const fields = [];
                form.querySelectorAll('input, textarea, select').forEach(field => {
                    fields.push({
                        type: field.type || 'text',
                        name: field.name,
                        id: field.id,
                        placeholder: field.placeholder,
                        required: field.required
                    });
                });
                forms.push({
                    id: form.id,
                    action: form.action,
                    method: form.method,
                    fields: fields
                });
            });
            return forms;
        }
        """)

    async def _get_main_text(self, page: Page) -> str:
        """Get main text content"""
        return await page.evaluate("""
        () => {
            const article = document.querySelector('article, main, [role="main"]');
            if (article) return article.textContent?.trim() || '';

            const body = document.body;
            if (body) return body.textContent?.trim().substring(0, 5000) || '';

            return '';
        }
        """)

    async def _get_accessibility_tree(self, page: Page) -> Dict[str, Any]:
        """Get accessibility tree for semantic understanding"""
        try:
            # Get the accessibility snapshot
            snapshot = await page.accessibility.snapshot()
            return snapshot
        except Exception:
            return {"error": "Could not get accessibility tree"}

    async def find_element(
        self,
        page: Page,
        selector: str,
        description: Optional[str] = None
    ) -> Optional[ElementHandle]:
        """
        Find an element using multiple strategies:
        1. Direct CSS selector
        2. Text content matching
        3. ARIA label matching
        4. Placeholder matching
        5. AI-assisted finding
        """
        # Strategy 1: Direct selector
        element = await page.query_selector(selector)
        if element:
            return element

        # Strategy 2: Text content (for buttons, links, etc.)
        text_selectors = [
            f"text={selector}",
            f"button:has-text('{selector}')",
            f"a:has-text('{selector}')",
            f"[aria-label='{selector}']",
            f"[placeholder='{selector}']",
            f"label:has-text('{selector}')",
        ]

        for text_sel in text_selectors:
            try:
                element = await page.query_selector(text_sel)
                if element:
                    return element
            except Exception:
                continue

        # Strategy 3: Partial text match
        element = await page.evaluate(f"""
        () => {{
            const elements = document.querySelectorAll('button, a, [role="button"], input, textarea');
            for (const el of elements) {{
                const text = el.textContent?.trim().toLowerCase() || '';
                const ariaLabel = (el.getAttribute('aria-label') || '').toLowerCase();
                const placeholder = (el.placeholder || '').toLowerCase();
                const selector = '{selector}'.toLowerCase();

                if (text.includes(selector) || ariaLabel.includes(selector) || placeholder.includes(selector)) {{
                    return el;
                }}
            }}
            return null;
        }}
        """)

        if element:
            # Convert back to ElementHandle
            return await page.query_selector(f"xpath=//{element}")

        return None

    async def get_element_info(self, element: ElementHandle) -> Dict[str, Any]:
        """Get detailed information about an element"""
        return await element.evaluate("""
        (el) => ({
            tag: el.tagName.toLowerCase(),
            id: el.id,
            classes: el.className,
            text: el.textContent?.trim() || '',
            value: el.value || '',
            href: el.href || '',
            type: el.type || '',
            name: el.name || '',
            placeholder: el.placeholder || '',
            ariaLabel: el.getAttribute('aria-label') || '',
            role: el.getAttribute('role') || '',
            disabled: el.disabled || false,
            visible: el.offsetParent !== null,
            bounds: el.getBoundingClientRect()
        })
        """)
