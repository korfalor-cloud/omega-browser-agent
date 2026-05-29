"""
Real AI Integration - Actual API calls to OpenAI, Anthropic, etc.
"""

import asyncio
import json
import base64
from typing import Optional, Dict, Any, List
import aiohttp


class OpenAIClient:
    """Real OpenAI API client"""

    BASE_URL = "https://api.openai.com/v1"

    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

    async def chat(self, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
        """Send chat request"""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/chat/completions",
                headers=self.headers,
                json={
                    "model": self.model,
                    "messages": messages,
                    "max_tokens": max_tokens
                }
            ) as resp:
                result = await resp.json()
                return result["choices"][0]["message"]["content"]

    async def vision(self, image_base64: str, prompt: str) -> str:
        """Analyze image with vision model"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/chat/completions",
                headers=self.headers,
                json={
                    "model": "gpt-4-vision-preview",
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{image_base64}"}
                            }
                        ]
                    }],
                    "max_tokens": 1024
                }
            ) as resp:
                result = await resp.json()
                return result["choices"][0]["message"]["content"]

    async def function_call(self, prompt: str, functions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Make function call"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/chat/completions",
                headers=self.headers,
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "functions": functions,
                    "function_call": "auto"
                }
            ) as resp:
                result = await resp.json()
                message = result["choices"][0]["message"]
                if message.get("function_call"):
                    return json.loads(message["function_call"]["arguments"])
                return {}

    async def embeddings(self, text: str) -> List[float]:
        """Get text embeddings"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/embeddings",
                headers=self.headers,
                json={
                    "model": "text-embedding-ada-002",
                    "input": text
                }
            ) as resp:
                result = await resp.json()
                return result["data"][0]["embedding"]


class AnthropicClient:
    """Real Anthropic API client"""

    BASE_URL = "https://api.anthropic.com/v1"

    def __init__(self, api_key: str, model: str = "claude-3-opus-20240229"):
        self.api_key = api_key
        self.model = model
        self.headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }
        self._last_request_time = 0
        self._min_request_interval = 1.0  # Minimum 1 second between requests

    async def chat(self, prompt: str, system: str = "", max_tokens: int = 4096) -> str:
        """Send chat request with rate limit handling"""
        # Rate limiting
        import time
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self._min_request_interval:
            await asyncio.sleep(self._min_request_interval - elapsed)

        for attempt in range(3):  # Retry up to 3 times
            async with aiohttp.ClientSession() as session:
                payload = {
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}]
                }
                if system:
                    payload["system"] = system

                async with session.post(
                    f"{self.BASE_URL}/messages",
                    headers=self.headers,
                    json=payload
                ) as resp:
                    self._last_request_time = time.time()
                    result = await resp.json()

                    # Handle rate limit
                    if result.get("error", {}).get("code") == "429":
                        wait_time = (attempt + 1) * 5
                        await asyncio.sleep(wait_time)
                        continue

                    # Handle different response formats
                    content = result.get("content", [])
                    if isinstance(content, list):
                        for item in content:
                            if isinstance(item, dict):
                                if item.get("type") == "text" and item.get("text"):
                                    return item["text"]
                    elif isinstance(content, str):
                        return content
                    return ""

        return ""

    async def vision(self, image_base64: str, prompt: str) -> str:
        """Analyze image with vision model"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/messages",
                headers=self.headers,
                json={
                    "model": self.model,
                    "max_tokens": 1024,
                    "messages": [{
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": image_base64
                                }
                            },
                            {"type": "text", "text": prompt}
                        ]
                    }]
                }
            ) as resp:
                result = await resp.json()
                content = result.get("content", [])
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            return item.get("text", "")
                return ""


class GoogleVisionClient:
    """Real Google Cloud Vision API client"""

    BASE_URL = "https://vision.googleapis.com/v1"

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def detect_text(self, image_base64: str) -> List[str]:
        """Detect text in image"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/images:annotate?key={self.api_key}",
                json={
                    "requests": [{
                        "image": {"content": image_base64},
                        "features": [{"type": "TEXT_DETECTION"}]
                    }]
                }
            ) as resp:
                result = await resp.json()
                texts = result["responses"][0].get("textAnnotations", [])
                return [t.get("description", "") for t in texts]

    async def detect_labels(self, image_base64: str) -> List[Dict[str, Any]]:
        """Detect labels in image"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/images:annotate?key={self.api_key}",
                json={
                    "requests": [{
                        "image": {"content": image_base64},
                        "features": [{"type": "LABEL_DETECTION", "maxResults": 10}]
                    }]
                }
            ) as resp:
                result = await resp.json()
                labels = result["responses"][0].get("labelAnnotations", [])
                return [{"description": l["description"], "score": l["score"]} for l in labels]

    async def detect_objects(self, image_base64: str) -> List[Dict[str, Any]]:
        """Detect objects in image"""
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.BASE_URL}/images:annotate?key={self.api_key}",
                json={
                    "requests": [{
                        "image": {"content": image_base64},
                        "features": [{"type": "OBJECT_LOCALIZATION"}]
                    }]
                }
            ) as resp:
                result = await resp.json()
                objects = result["responses"][0].get("localizedObjectAnnotations", [])
                return [
                    {
                        "name": o["name"],
                        "score": o["score"],
                        "bounds": o["boundingPoly"]["normalizedVertices"]
                    }
                    for o in objects
                ]


class RealAIEngine:
    """Real AI engine with actual API integrations"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

        # Initialize clients
        self.openai = OpenAIClient(
            config.get("openai_key", ""),
            config.get("openai_model", "gpt-4")
        ) if config.get("openai_key") else None

        self.anthropic = AnthropicClient(
            config.get("anthropic_key", ""),
            config.get("anthropic_model", "claude-3-opus-20240229")
        ) if config.get("anthropic_key") else None

        self.google_vision = GoogleVisionClient(
            config.get("google_vision_key", "")
        ) if config.get("google_vision_key") else None

        # Default to available client
        self.default_client = self.openai or self.anthropic

    async def generate(self, prompt: str, system: str = "") -> str:
        """Generate text using available AI model"""
        if self.default_client:
            return await self.default_client.chat(prompt, system)
        raise ValueError("No AI client configured")

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        """Analyze image using vision model"""
        if self.openai:
            return await self.openai.vision(image_base64, prompt)
        if self.anthropic:
            return await self.anthropic.vision(image_base64, prompt)
        raise ValueError("No vision client configured")

    async def extract_text_from_image(self, image_base64: str) -> str:
        """Extract text from image using OCR"""
        if self.google_vision:
            texts = await self.google_vision.detect_text(image_base64)
            return " ".join(texts)

        # Fallback to vision model
        return await self.analyze_image(image_base64, "Extract all text from this image. Return ONLY the text, nothing else.")

    async def plan_actions(self, goal: str, page_state: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Plan actions to achieve a goal"""
        prompt = f"""
You are a browser automation expert. Plan actions to achieve this goal:

Goal: {goal}

Current Page State:
- URL: {page_state.get('url', 'Unknown')}
- Title: {page_state.get('title', 'Unknown')}
- Elements: {json.dumps(page_state.get('elements', [])[:10], indent=2)}

Return a JSON array of actions:
[
    {{"action": "click|fill|navigate|scroll|wait|extract", "params": {{}}, "description": "..."}}
]

Only return the JSON array, nothing else.
"""

        response = await self.generate(prompt)

        # Extract JSON
        try:
            # Try to find JSON array in response
            start = response.find('[')
            end = response.rfind(']') + 1
            if start >= 0 and end > start:
                return json.loads(response[start:end])
        except:
            pass

        return []

    async def understand_page(self, screenshot_base64: str) -> str:
        """Understand what's on the page"""
        return await self.analyze_image(
            screenshot_base64,
            "Describe this web page in detail. What is it about? What interactive elements are visible? What can a user do on this page?"
        )

    async def find_element_by_description(
        self,
        screenshot_base64: str,
        description: str,
        elements: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Find an element by visual description"""
        prompt = f"""
I need to find a UI element described as: "{description}"

Available elements on the page:
{json.dumps(elements[:15], indent=2)}

Based on this screenshot, which element matches the description?

Return JSON:
{{"found": true, "element_index": 0, "reasoning": "..."}}
or
{{"found": false, "suggestion": "..."}}
"""

        response = await self.analyze_image(screenshot_base64, prompt)

        try:
            result = json.loads(response)
            if result.get("found") and "element_index" in result:
                idx = result["element_index"]
                if 0 <= idx < len(elements):
                    return elements[idx]
        except:
            pass

        return None

    async def solve_captcha_with_vision(self, image_base64: str) -> Optional[str]:
        """Solve CAPTCHA using vision AI"""
        prompt = "What text do you see in this CAPTCHA image? Reply with ONLY the text characters, nothing else."

        text = await self.analyze_image(image_base64, prompt)

        # Clean up
        text = text.strip().replace(" ", "").replace("\n", "")
        return text if text else None

    async def generate_code(self, description: str, language: str = "python") -> str:
        """Generate code based on description"""
        prompt = f"""
Generate {language} code for the following:

{description}

Return ONLY the code, no explanations.
"""
        return await self.generate(prompt)

    async def analyze_error(self, error: str, context: Dict[str, Any]) -> str:
        """Analyze an error and suggest fix"""
        prompt = f"""
Analyze this error and suggest a fix:

Error: {error}

Context:
{json.dumps(context, indent=2)}

Provide a clear explanation and suggested fix.
"""
        return await self.generate(prompt)
