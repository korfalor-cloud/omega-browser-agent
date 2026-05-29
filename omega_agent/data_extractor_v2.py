"""
Data Extractor V2 - Complete data extraction with all types
"""

import asyncio
import re
import json
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime
from playwright.async_api import Page, ElementHandle
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse


class PriceExtractor:
    """Extract prices from web pages"""

    PRICE_PATTERNS = [
        r'\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # $1,234.56
        r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\s*(?:USD|EUR|GBP|CAD|AUD)',  # 1234.56 USD
        r'(?:USD|EUR|GBP|CAD|AUD)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # USD 1234.56
        r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\s*(?:dollars|euros|pounds)',  # 1234.56 dollars
        r'€\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # €1,234.56
        r'£\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # £1,234.56
        r'¥\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # ¥1,234.56
    ]

    PRICE_SELECTORS = [
        "[class*='price']",
        "[class*='Price']",
        "[data-price]",
        "[itemprop='price']",
        ".product-price",
        ".sale-price",
        ".current-price",
        ".regular-price",
    ]

    async def extract_from_page(self, page: Page) -> List[Dict[str, Any]]:
        """Extract all prices from page"""
        prices = []

        # Extract from structured data
        structured_prices = await page.evaluate("""
        () => {
            const prices = [];

            // JSON-LD
            document.querySelectorAll('script[type="application/ld+json"]').forEach(script => {
                try {
                    const data = JSON.parse(script.textContent);
                    if (data.offers) {
                        const offers = Array.isArray(data.offers) ? data.offers : [data.offers];
                        offers.forEach(offer => {
                            if (offer.price) {
                                prices.push({
                                    value: parseFloat(offer.price),
                                    currency: offer.priceCurrency || 'USD',
                                    source: 'json-ld'
                                });
                            }
                        });
                    }
                } catch (e) {}
            });

            // Microdata
            document.querySelectorAll('[itemprop="price"]').forEach(el => {
                const content = el.content || el.textContent;
                const value = parseFloat(content.replace(/[^0-9.]/g, ''));
                if (!isNaN(value)) {
                    prices.push({
                        value: value,
                        currency: el.closest('[itemtype]')?.querySelector('[itemprop="priceCurrency"]')?.content || 'USD',
                        source: 'microdata'
                    });
                }
            });

            return prices;
        }
        """)

        prices.extend(structured_prices)

        # Extract from price elements
        for selector in self.PRICE_SELECTORS:
            elements = await page.query_selector_all(selector)
            for element in elements:
                text = await element.text_content()
                if text:
                    extracted = self._extract_price_from_text(text)
                    if extracted:
                        prices.append({
                            "value": extracted["value"],
                            "currency": extracted["currency"],
                            "source": "element",
                            "text": text.strip()
                        })

        return self._deduplicate_prices(prices)

    def _extract_price_from_text(self, text: str) -> Optional[Dict[str, Any]]:
        """Extract price from text"""
        for pattern in self.PRICE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                value = float(match.group(1).replace(',', ''))
                currency = self._detect_currency(text)
                return {"value": value, "currency": currency}
        return None

    def _detect_currency(self, text: str) -> str:
        """Detect currency from text"""
        if '$' in text:
            return 'USD'
        elif '€' in text:
            return 'EUR'
        elif '£' in text:
            return 'GBP'
        elif '¥' in text:
            return 'JPY'
        elif 'USD' in text:
            return 'USD'
        elif 'EUR' in text:
            return 'EUR'
        elif 'GBP' in text:
            return 'GBP'
        return 'USD'

    def _deduplicate_prices(self, prices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate prices"""
        seen = set()
        unique = []
        for price in prices:
            key = f"{price['value']}_{price['currency']}"
            if key not in seen:
                seen.add(key)
                unique.append(price)
        return unique


class DateExtractor:
    """Extract dates from web pages"""

    DATE_PATTERNS = [
        r'(\d{4}-\d{2}-\d{2})',  # 2024-01-15
        r'(\d{2}/\d{2}/\d{4})',  # 01/15/2024
        r'(\d{2}\.\d{2}\.\d{4})',  # 01.15.2024
        r'(\w+ \d{1,2},? \d{4})',  # January 15, 2024
        r'(\d{1,2} \w+ \d{4})',  # 15 January 2024
        r'(\d{1,2}\w{2} \w+ \d{4})',  # 15th January 2024
        r'(\d{4})',  # 2024
    ]

    DATE_SELECTORS = [
        "time",
        "[datetime]",
        "[class*='date']",
        "[class*='Date']",
        "[itemprop='datePublished']",
        "[itemprop='dateModified']",
        ".published-date",
        ".post-date",
        ".article-date",
    ]

    async def extract_from_page(self, page: Page) -> List[Dict[str, Any]]:
        """Extract all dates from page"""
        dates = []

        # Extract from structured data
        structured_dates = await page.evaluate("""
        () => {
            const dates = [];

            // time elements
            document.querySelectorAll('time').forEach(el => {
                const datetime = el.getAttribute('datetime');
                const text = el.textContent.trim();
                if (datetime) {
                    dates.push({
                        value: datetime,
                        text: text,
                        source: 'time-element'
                    });
                }
            });

            // JSON-LD
            document.querySelectorAll('script[type="application/ld+json"]').forEach(script => {
                try {
                    const data = JSON.parse(script.textContent);
                    if (data.datePublished) {
                        dates.push({
                            value: data.datePublished,
                            text: 'Published',
                            source: 'json-ld'
                        });
                    }
                    if (data.dateModified) {
                        dates.push({
                            value: data.dateModified,
                            text: 'Modified',
                            source: 'json-ld'
                        });
                    }
                } catch (e) {}
            });

            return dates;
        }
        """)

        dates.extend(structured_dates)

        # Extract from date elements
        for selector in self.DATE_SELECTORS:
            elements = await page.query_selector_all(selector)
            for element in elements:
                text = await element.text_content()
                datetime_attr = await element.get_attribute("datetime")

                if datetime_attr:
                    dates.append({
                        "value": datetime_attr,
                        "text": text.strip() if text else "",
                        "source": "attribute"
                    })
                elif text:
                    extracted = self._extract_date_from_text(text)
                    if extracted:
                        dates.append({
                            "value": extracted,
                            "text": text.strip(),
                            "source": "text"
                        })

        return dates

    def _extract_date_from_text(self, text: str) -> Optional[str]:
        """Extract date from text"""
        for pattern in self.DATE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None

    def parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string to datetime"""
        formats = [
            "%Y-%m-%d",
            "%m/%d/%Y",
            "%d.%m.%Y",
            "%B %d, %Y",
            "%B %d %Y",
            "%d %B %Y",
            "%b %d, %Y",
            "%b %d %Y",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        return None


class AddressExtractor:
    """Extract addresses from web pages"""

    ADDRESS_PATTERNS = [
        r'\d+\s+[\w\s]+(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Court|Ct|Circle|Cir|Place|Pl)',
        r'(?:P\.?O\.?\s*Box|Post\s*Office\s*Box)\s+\d+',
        r'\d{5}(?:-\d{4})?',  # ZIP codes
    ]

    ADDRESS_SELECTORS = [
        "[class*='address']",
        "[class*='Address']",
        "[itemprop='address']",
        ".location",
        ".contact-address",
    ]

    async def extract_from_page(self, page: Page) -> List[Dict[str, Any]]:
        """Extract addresses from page"""
        addresses = []

        # Extract from structured data
        structured_addresses = await page.evaluate("""
        () => {
            const addresses = [];

            // JSON-LD
            document.querySelectorAll('script[type="application/ld+json"]').forEach(script => {
                try {
                    const data = JSON.parse(script.textContent);
                    if (data.address) {
                        const addr = typeof data.address === 'string' ?
                            { streetAddress: data.address } : data.address;
                        addresses.push({
                            ...addr,
                            source: 'json-ld'
                        });
                    }
                } catch (e) {}
            });

            // Microdata
            document.querySelectorAll('[itemprop="address"]').forEach(el => {
                const address = {};
                el.querySelectorAll('[itemprop]').forEach(prop => {
                    const name = prop.getAttribute('itemprop');
                    const value = prop.content || prop.textContent.trim();
                    address[name] = value;
                });
                if (Object.keys(address).length > 0) {
                    addresses.push({ ...address, source: 'microdata' });
                }
            });

            return addresses;
        }
        """)

        addresses.extend(structured_addresses)

        # Extract from address elements
        for selector in self.ADDRESS_SELECTORS:
            elements = await page.query_selector_all(selector)
            for element in elements:
                text = await element.text_content()
                if text:
                    address = self._parse_address(text)
                    if address:
                        addresses.append({**address, "source": "element"})

        return addresses

    def _parse_address(self, text: str) -> Optional[Dict[str, str]]:
        """Parse address from text"""
        # Try to extract structured parts
        parts = {}

        # Street
        street_match = re.search(r'\d+\s+[\w\s]+(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd)', text)
        if street_match:
            parts["street"] = street_match.group(0).strip()

        # City, State ZIP
        city_match = re.search(r'([A-Za-z\s]+),\s*([A-Z]{2})\s*(\d{5})', text)
        if city_match:
            parts["city"] = city_match.group(1).strip()
            parts["state"] = city_match.group(2)
            parts["zip"] = city_match.group(3)

        # ZIP only
        if "zip" not in parts:
            zip_match = re.search(r'\d{5}(?:-\d{4})?', text)
            if zip_match:
                parts["zip"] = zip_match.group(0)

        return parts if parts else None


class SocialMediaExtractor:
    """Extract social media links"""

    SOCIAL_PATTERNS = {
        "facebook": r'(?:https?://)?(?:www\.)?facebook\.com/[\w.]+',
        "twitter": r'(?:https?://)?(?:www\.)?twitter\.com/[\w]+',
        "instagram": r'(?:https?://)?(?:www\.)?instagram\.com/[\w.]+',
        "linkedin": r'(?:https?://)?(?:www\.)?linkedin\.com/(?:in|company)/[\w-]+',
        "youtube": r'(?:https?://)?(?:www\.)?youtube\.com/(?:c/|channel/|user/)?[\w-]+',
        "tiktok": r'(?:https?://)?(?:www\.)?tiktok\.com/@[\w.]+',
        "pinterest": r'(?:https?://)?(?:www\.)?pinterest\.com/[\w/]+',
        "reddit": r'(?:https?://)?(?:www\.)?reddit\.com/(?:u|user)/[\w-]+',
        "github": r'(?:https?://)?(?:www\.)?github\.com/[\w-]+',
        "discord": r'(?:https?://)?discord\.(?:gg|com/invite)/[\w-]+',
    }

    async def extract_from_page(self, page: Page) -> Dict[str, List[str]]:
        """Extract all social media links from page"""
        social_links = {platform: [] for platform in self.SOCIAL_PATTERNS}

        # Get all links
        links = await page.evaluate("""
        () => {
            const links = [];
            document.querySelectorAll('a[href]').forEach(a => {
                links.push({
                    href: a.href,
                    text: a.textContent.trim(),
                    ariaLabel: a.getAttribute('aria-label') || ''
                });
            });
            return links;
        }
        """)

        # Match against patterns
        for link in links:
            href = link.get("href", "")
            for platform, pattern in self.SOCIAL_PATTERNS.items():
                if re.search(pattern, href, re.IGNORECASE):
                    if href not in social_links[platform]:
                        social_links[platform].append(href)

        # Remove empty platforms
        return {k: v for k, v in social_links.items() if v}


class APIEndpointDiscovery:
    """Discover API endpoints from page"""

    async def discover(self, page: Page) -> List[Dict[str, Any]]:
        """Discover API endpoints"""
        endpoints = []

        # Monitor network requests
        api_requests = []

        def on_request(request):
            url = request.url
            if self._is_api_endpoint(url):
                api_requests.append({
                    "url": url,
                    "method": request.method,
                    "headers": dict(request.headers),
                    "resource_type": request.resource_type,
                })

        page.on("request", on_request)

        # Also discover from page source
        source_endpoints = await page.evaluate("""
        () => {
            const endpoints = [];

            // Find API URLs in scripts
            document.querySelectorAll('script').forEach(script => {
                const text = script.textContent;
                const patterns = [
                    /['"](\/api\/[^'"]+)['"]/g,
                    /['"](https?:\/\/[^'"]*api[^'"]*)['"]/g,
                    /fetch\(['"]([^'"]+)['"]/g,
                    /axios\.(?:get|post|put|delete)\(['"]([^'"]+)['"]/g,
                ];

                patterns.forEach(pattern => {
                    let match;
                    while ((match = pattern.exec(text)) !== null) {
                        endpoints.push({
                            url: match[1],
                            source: 'script'
                        });
                    }
                });
            });

            // Find API URLs in data attributes
            document.querySelectorAll('[data-api], [data-url], [data-endpoint]').forEach(el => {
                const url = el.getAttribute('data-api') ||
                           el.getAttribute('data-url') ||
                           el.getAttribute('data-endpoint');
                if (url) {
                    endpoints.push({
                        url: url,
                        source: 'data-attribute'
                    });
                }
            });

            return endpoints;
        }
        """)

        endpoints.extend(source_endpoints)

        # Add discovered network requests
        endpoints.extend(api_requests)

        return self._deduplicate_endpoints(endpoints)

    def _is_api_endpoint(self, url: str) -> bool:
        """Check if URL looks like an API endpoint"""
        api_indicators = [
            "/api/",
            "/v1/",
            "/v2/",
            "/v3/",
            ".json",
            ".xml",
            "/graphql",
            "/rest/",
            "/service/",
        ]

        return any(indicator in url.lower() for indicator in api_indicators)

    def _deduplicate_endpoints(self, endpoints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate endpoints"""
        seen = set()
        unique = []
        for endpoint in endpoints:
            url = endpoint.get("url", "")
            if url not in seen:
                seen.add(url)
                unique.append(endpoint)
        return unique


class InfiniteScrollHandler:
    """Handle infinite scroll pages"""

    def __init__(self, max_scrolls: int = 50, scroll_delay: float = 1.0):
        self.max_scrolls = max_scrolls
        self.scroll_delay = scroll_delay

    async def scroll_to_bottom(self, page: Page) -> int:
        """Scroll to bottom of infinite scroll page"""
        scroll_count = 0
        last_height = 0

        while scroll_count < self.max_scrolls:
            # Get current height
            current_height = await page.evaluate("document.body.scrollHeight")

            # Scroll down
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(self.scroll_delay)

            # Check if we've reached the bottom
            new_height = await page.evaluate("document.body.scrollHeight")

            if new_height == current_height:
                # Try one more time
                await asyncio.sleep(self.scroll_delay * 2)
                new_height = await page.evaluate("document.body.scrollHeight")

                if new_height == current_height:
                    break

            last_height = new_height
            scroll_count += 1

        return scroll_count

    async def scroll_and_collect(
        self,
        page: Page,
        collector: callable,
        check_interval: float = 1.0
    ) -> List[Any]:
        """Scroll and collect items"""
        items = []
        seen_items = set()
        scroll_count = 0
        no_new_items_count = 0

        while scroll_count < self.max_scrolls:
            # Collect items
            new_items = await collector()

            # Filter duplicates
            unique_new = []
            for item in new_items:
                item_key = str(item)
                if item_key not in seen_items:
                    seen_items.add(item_key)
                    unique_new.append(item)

            if unique_new:
                items.extend(unique_new)
                no_new_items_count = 0
            else:
                no_new_items_count += 1

            # Stop if no new items for several scrolls
            if no_new_items_count >= 3:
                break

            # Scroll
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(check_interval)
            scroll_count += 1

        return items

    async def scroll_to_element(
        self,
        page: Page,
        selector: str,
        max_scrolls: int = 20
    ) -> bool:
        """Scroll until an element is visible"""
        for _ in range(max_scrolls):
            element = await page.query_selector(selector)
            if element:
                is_visible = await element.is_visible()
                if is_visible:
                    return True

            await page.evaluate("window.scrollBy(0, 300)")
            await asyncio.sleep(0.5)

        return False


class PaginationHandler:
    """Handle paginated content"""

    def __init__(self, max_pages: int = 100):
        self.max_pages = max_pages

    async def get_pagination_info(self, page: Page) -> Dict[str, Any]:
        """Get pagination information"""
        return await page.evaluate("""
        () => {
            const info = {
                currentPage: 1,
                totalPages: 1,
                hasNext: false,
                hasPrev: false,
                nextUrl: null,
                prevUrl: null,
                pageUrls: []
            };

            // Find pagination elements
            const pagination = document.querySelector(
                '.pagination, [class*="pagination"], nav[aria-label*="pagination"]'
            );

            if (pagination) {
                // Current page
                const current = pagination.querySelector('.active, [aria-current="page"], .current');
                if (current) {
                    info.currentPage = parseInt(current.textContent) || 1;
                }

                // Total pages
                const pageNumbers = pagination.querySelectorAll('a, button, li');
                let maxPage = 1;
                pageNumbers.forEach(el => {
                    const num = parseInt(el.textContent);
                    if (!isNaN(num) && num > maxPage) {
                        maxPage = num;
                    }
                });
                info.totalPages = maxPage;

                // Next/Prev links
                const next = pagination.querySelector(
                    'a[rel="next"], [class*="next"], [aria-label="Next"]'
                );
                if (next) {
                    info.hasNext = true;
                    info.nextUrl = next.href;
                }

                const prev = pagination.querySelector(
                    'a[rel="prev"], [class*="prev"], [aria-label="Previous"]'
                );
                if (prev) {
                    info.hasPrev = true;
                    info.prevUrl = prev.href;
                }

                // All page URLs
                pagination.querySelectorAll('a').forEach(a => {
                    const num = parseInt(a.textContent);
                    if (!isNaN(num)) {
                        info.pageUrls.push({
                            page: num,
                            url: a.href
                        });
                    }
                });
            }

            return info;
        }
        """)

    async def go_to_page(self, page: Page, page_number: int) -> bool:
        """Navigate to specific page"""
        # Try clicking page number
        pagination_links = await page.query_selector_all(
            '.pagination a, [class*="pagination"] a'
        )

        for link in pagination_links:
            text = await link.text_content()
            if text and text.strip() == str(page_number):
                await link.click()
                await asyncio.sleep(2)
                return True

        # Try URL parameter
        current_url = page.url
        if "page=" in current_url:
            new_url = re.sub(r'page=\d+', f'page={page_number}', current_url)
        elif "?" in current_url:
            new_url = f"{current_url}&page={page_number}"
        else:
            new_url = f"{current_url}?page={page_number}"

        await page.goto(new_url)
        await asyncio.sleep(2)
        return True

    async def next_page(self, page: Page) -> bool:
        """Go to next page"""
        info = await self.get_pagination_info(page)

        if info.get("nextUrl"):
            await page.goto(info["nextUrl"])
            await asyncio.sleep(2)
            return True

        if info.get("hasNext"):
            next_btn = await page.query_selector(
                'a[rel="next"], [class*="next"], [aria-label="Next"]'
            )
            if next_btn:
                await next_btn.click()
                await asyncio.sleep(2)
                return True

        return False

    async def prev_page(self, page: Page) -> bool:
        """Go to previous page"""
        info = await self.get_pagination_info(page)

        if info.get("prevUrl"):
            await page.goto(info["prevUrl"])
            await asyncio.sleep(2)
            return True

        if info.get("hasPrev"):
            prev_btn = await page.query_selector(
                'a[rel="prev"], [class*="prev"], [aria-label="Previous"]'
            )
            if prev_btn:
                await prev_btn.click()
                await asyncio.sleep(2)
                return True

        return False

    async def collect_all_pages(
        self,
        page: Page,
        collector: callable,
        max_pages: Optional[int] = None
    ) -> List[Any]:
        """Collect items from all pages"""
        all_items = []
        current_page = 1
        max_p = max_pages or self.max_pages

        while current_page <= max_p:
            # Collect from current page
            items = await collector()
            all_items.extend(items)

            # Go to next page
            has_next = await self.next_page(page)
            if not has_next:
                break

            current_page += 1
            await asyncio.sleep(1)

        return all_items


class DataExtractorV2:
    """
    Complete data extractor with all features
    """

    def __init__(self):
        self.price_extractor = PriceExtractor()
        self.date_extractor = DateExtractor()
        self.address_extractor = AddressExtractor()
        self.social_extractor = SocialMediaExtractor()
        self.api_discovery = APIEndpointDiscovery()
        self.infinite_scroll = InfiniteScrollHandler()
        self.pagination = PaginationHandler()

    async def extract_prices(self, page: Page) -> List[Dict[str, Any]]:
        """Extract prices from page"""
        return await self.price_extractor.extract_from_page(page)

    async def extract_dates(self, page: Page) -> List[Dict[str, Any]]:
        """Extract dates from page"""
        return await self.date_extractor.extract_from_page(page)

    async def extract_addresses(self, page: Page) -> List[Dict[str, Any]]:
        """Extract addresses from page"""
        return await self.address_extractor.extract_from_page(page)

    async def extract_social_media(self, page: Page) -> Dict[str, List[str]]:
        """Extract social media links"""
        return await self.social_extractor.extract_from_page(page)

    async def discover_api_endpoints(self, page: Page) -> List[Dict[str, Any]]:
        """Discover API endpoints"""
        return await self.api_discovery.discover(page)

    async def handle_infinite_scroll(self, page: Page, collector: callable) -> List[Any]:
        """Handle infinite scroll and collect items"""
        return await self.infinite_scroll.scroll_and_collect(page, collector)

    async def handle_pagination(self, page: Page, collector: callable) -> List[Any]:
        """Handle pagination and collect items"""
        return await self.pagination.collect_all_pages(page, collector)

    async def extract_all(self, page: Page) -> Dict[str, Any]:
        """Extract all available data"""
        return {
            "prices": await self.extract_prices(page),
            "dates": await self.extract_dates(page),
            "addresses": await self.extract_addresses(page),
            "social_media": await self.extract_social_media(page),
            "api_endpoints": await self.discover_api_endpoints(page),
        }
