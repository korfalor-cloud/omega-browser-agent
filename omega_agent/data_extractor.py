"""
Data Extractor - Extracts and structures data from web pages
"""

import re
import json
from typing import Dict, Any, List, Optional
from playwright.async_api import Page
from bs4 import BeautifulSoup


class DataExtractor:
    """
    Extracts and structures data from web pages.
    Supports multiple extraction strategies for different content types.
    """

    def __init__(self):
        self.extractors = {
            "text": self._extract_text,
            "links": self._extract_links,
            "images": self._extract_images,
            "tables": self._extract_tables,
            "forms": self._extract_forms,
            "structured": self._extract_structured,
            "all": self._extract_all,
        }

    async def extract(self, page: Page, content_type: str = "all") -> Dict[str, Any]:
        """Extract content from the page"""
        extractor = self.extractors.get(content_type, self._extract_all)
        return await extractor(page)

    async def _extract_text(self, page: Page) -> Dict[str, Any]:
        """Extract text content from the page"""
        content = await page.content()
        soup = BeautifulSoup(content, "lxml")

        # Remove script and style elements
        for element in soup(["script", "style", "nav", "footer", "header"]):
            element.decompose()

        # Get main content
        main_content = soup.find("main") or soup.find("article") or soup.find("body")

        if main_content:
            text = main_content.get_text(separator="\n", strip=True)
        else:
            text = soup.get_text(separator="\n", strip=True)

        # Clean up text
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        clean_text = "\n".join(lines)

        return {
            "type": "text",
            "content": clean_text[:10000],  # Limit size
            "word_count": len(clean_text.split()),
            "line_count": len(lines)
        }

    async def _extract_links(self, page: Page) -> Dict[str, Any]:
        """Extract all links from the page"""
        links = await page.evaluate("""
        () => {
            const links = [];
            document.querySelectorAll('a[href]').forEach(a => {
                if (a.href && !a.href.startsWith('javascript:')) {
                    links.push({
                        text: a.textContent?.trim() || '',
                        href: a.href,
                        title: a.title || '',
                        target: a.target || '_self',
                        rel: a.rel || ''
                    });
                }
            });
            return links;
        }
        """)

        # Categorize links
        internal_links = []
        external_links = []

        current_domain = await page.evaluate("() => window.location.hostname")

        for link in links:
            if current_domain in link.get("href", ""):
                internal_links.append(link)
            else:
                external_links.append(link)

        return {
            "type": "links",
            "total": len(links),
            "internal": internal_links,
            "external": external_links,
            "all": links
        }

    async def _extract_images(self, page: Page) -> Dict[str, Any]:
        """Extract all images from the page"""
        images = await page.evaluate("""
        () => {
            const images = [];
            document.querySelectorAll('img').forEach(img => {
                if (img.src) {
                    images.push({
                        src: img.src,
                        alt: img.alt || '',
                        title: img.title || '',
                        width: img.naturalWidth,
                        height: img.naturalHeight,
                        loading: img.loading || 'eager'
                    });
                }
            });
            return images;
        }
        """)

        return {
            "type": "images",
            "count": len(images),
            "images": images
        }

    async def _extract_tables(self, page: Page) -> Dict[str, Any]:
        """Extract tables from the page"""
        tables = await page.evaluate("""
        () => {
            const tables = [];
            document.querySelectorAll('table').forEach(table => {
                const headers = [];
                const rows = [];

                // Get headers
                table.querySelectorAll('th').forEach(th => {
                    headers.push(th.textContent?.trim() || '');
                });

                // Get rows
                table.querySelectorAll('tbody tr, tr').forEach(tr => {
                    const row = [];
                    tr.querySelectorAll('td, th').forEach(cell => {
                        row.push(cell.textContent?.trim() || '');
                    });
                    if (row.length > 0) {
                        rows.push(row);
                    }
                });

                if (rows.length > 0) {
                    tables.push({
                        headers: headers,
                        rows: rows,
                        caption: table.querySelector('caption')?.textContent?.trim() || ''
                    });
                }
            });
            return tables;
        }
        """)

        return {
            "type": "tables",
            "count": len(tables),
            "tables": tables
        }

    async def _extract_forms(self, page: Page) -> Dict[str, Any]:
        """Extract forms and their fields"""
        forms = await page.evaluate("""
        () => {
            const forms = [];
            document.querySelectorAll('form').forEach(form => {
                const fields = [];

                form.querySelectorAll('input, textarea, select').forEach(field => {
                    fields.push({
                        type: field.type || 'text',
                        name: field.name || '',
                        id: field.id || '',
                        placeholder: field.placeholder || '',
                        value: field.value || '',
                        required: field.required || false,
                        options: field.tagName === 'SELECT' ?
                            Array.from(field.options).map(opt => ({
                                value: opt.value,
                                text: opt.textContent?.trim()
                            })) : []
                    });
                });

                forms.push({
                    id: form.id || '',
                    name: form.name || '',
                    action: form.action || '',
                    method: form.method || 'get',
                    fields: fields
                });
            });
            return forms;
        }
        """)

        return {
            "type": "forms",
            "count": len(forms),
            "forms": forms
        }

    async def _extract_structured(self, page: Page) -> Dict[str, Any]:
        """Extract structured data (JSON-LD, microdata, etc.)"""
        structured = await page.evaluate("""
        () => {
            const data = {};

            // JSON-LD
            const jsonLdScripts = document.querySelectorAll('script[type="application/ld+json"]');
            if (jsonLdScripts.length > 0) {
                data.jsonLd = [];
                jsonLdScripts.forEach(script => {
                    try {
                        data.jsonLd.push(JSON.parse(script.textContent));
                    } catch (e) {}
                });
            }

            // Open Graph
            const ogTags = document.querySelectorAll('meta[property^="og:"]');
            if (ogTags.length > 0) {
                data.openGraph = {};
                ogTags.forEach(tag => {
                    const property = tag.getAttribute('property').replace('og:', '');
                    data.openGraph[property] = tag.content;
                });
            }

            // Twitter Card
            const twitterTags = document.querySelectorAll('meta[name^="twitter:"]');
            if (twitterTags.length > 0) {
                data.twitterCard = {};
                twitterTags.forEach(tag => {
                    const name = tag.getAttribute('name').replace('twitter:', '');
                    data.twitterCard[name] = tag.content;
                });
            }

            // Microdata
            const microdata = document.querySelectorAll('[itemscope]');
            if (microdata.length > 0) {
                data.microdata = [];
                microdata.forEach(item => {
                    const itemType = item.getAttribute('itemtype');
                    const properties = {};
                    item.querySelectorAll('[itemprop]').forEach(prop => {
                        const name = prop.getAttribute('itemprop');
                        const value = prop.content || prop.textContent?.trim();
                        properties[name] = value;
                    });
                    data.microdata.push({ type: itemType, properties });
                });
            }

            return data;
        }
        """)

        return {
            "type": "structured",
            "data": structured
        }

    async def _extract_all(self, page: Page) -> Dict[str, Any]:
        """Extract all types of content"""
        return {
            "url": page.url,
            "title": await page.title(),
            "text": await self._extract_text(page),
            "links": await self._extract_links(page),
            "images": await self._extract_images(page),
            "tables": await self._extract_tables(page),
            "forms": await self._extract_forms(page),
            "structured": await self._extract_structured(page),
        }

    async def extract_specific(self, page: Page, selector: str) -> Dict[str, Any]:
        """Extract content from specific elements matching selector"""
        elements = await page.query_selector_all(selector)

        results = []
        for element in elements:
            text = await element.text_content()
            html = await element.inner_html()

            results.append({
                "text": text.strip() if text else "",
                "html": html
            })

        return {
            "type": "specific",
            "selector": selector,
            "count": len(results),
            "elements": results
        }

    async def extract_by_xpath(self, page: Page, xpath: str) -> Dict[str, Any]:
        """Extract content using XPath"""
        elements = await page.evaluate(f"""
        () => {{
            const results = [];
            const xpath = '{xpath}';
            const iterator = document.evaluate(
                xpath,
                document,
                null,
                XPathResult.ORDERED_NODE_SNAPSHOT_TYPE,
                null
            );

            for (let i = 0; i < iterator.snapshotLength; i++) {{
                const node = iterator.snapshotItem(i);
                results.push({{
                    text: node.textContent?.trim() || '',
                    html: node.innerHTML || '',
                    tag: node.tagName?.toLowerCase() || ''
                }});
            }}

            return results;
        }}
        """)

        return {
            "type": "xpath",
            "xpath": xpath,
            "count": len(elements),
            "elements": elements
        }

    def clean_text(self, text: str) -> str:
        """Clean extracted text"""
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)

        # Remove special characters
        text = re.sub(r'[^\w\s\.\,\!\?\-\:\;\(\)]', '', text)

        return text.strip()

    def extract_emails(self, text: str) -> List[str]:
        """Extract email addresses from text"""
        pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        return re.findall(pattern, text)

    def extract_phones(self, text: str) -> List[str]:
        """Extract phone numbers from text"""
        patterns = [
            r'\+?1?\s*\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}',
            r'\+[0-9]{1,3}[-.\s]?[0-9]{4,14}'
        ]

        phones = []
        for pattern in patterns:
            phones.extend(re.findall(pattern, text))

        return list(set(phones))

    def extract_urls(self, text: str) -> List[str]:
        """Extract URLs from text"""
        pattern = r'https?://[^\s<>"]+|www\.[^\s<>"]+'
        return re.findall(pattern, text)
