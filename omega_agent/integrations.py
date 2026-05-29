"""
Integrations - Complete integration with external services
"""

import asyncio
import json
import smtplib
import sqlite3
from typing import Optional, Dict, Any, List, Callable
from pathlib import Path
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import aiohttp


class AntiCaptchaAPI:
    """Anti-Captcha API integration"""

    BASE_URL = "https://api.anti-captcha.com"

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def solve_recaptcha_v2(
        self,
        website_url: str,
        website_key: str,
        is_invisible: bool = False
    ) -> Optional[str]:
        """Solve reCAPTCHA v2"""
        async with aiohttp.ClientSession() as session:
            # Create task
            task_data = {
                "clientKey": self.api_key,
                "task": {
                    "type": "RecaptchaV2TaskProxyless",
                    "websiteURL": website_url,
                    "websiteKey": website_key,
                    "isInvisible": is_invisible,
                }
            }

            async with session.post(f"{self.BASE_URL}/createTask", json=task_data) as resp:
                result = await resp.json()
                if result.get("errorId"):
                    return None
                task_id = result.get("taskId")

            # Wait for solution
            for _ in range(60):
                await asyncio.sleep(5)

                check_data = {
                    "clientKey": self.api_key,
                    "taskId": task_id
                }

                async with session.post(f"{self.BASE_URL}/getTaskResult", json=check_data) as resp:
                    result = await resp.json()

                    if result.get("status") == "ready":
                        return result.get("solution", {}).get("gRecaptchaResponse")

        return None

    async def solve_hcaptcha(
        self,
        website_url: str,
        website_key: str
    ) -> Optional[str]:
        """Solve hCaptcha"""
        async with aiohttp.ClientSession() as session:
            task_data = {
                "clientKey": self.api_key,
                "task": {
                    "type": "HCaptchaTaskProxyless",
                    "websiteURL": website_url,
                    "websiteKey": website_key,
                }
            }

            async with session.post(f"{self.BASE_URL}/createTask", json=task_data) as resp:
                result = await resp.json()
                if result.get("errorId"):
                    return None
                task_id = result.get("taskId")

            for _ in range(60):
                await asyncio.sleep(5)

                check_data = {
                    "clientKey": self.api_key,
                    "taskId": task_id
                }

                async with session.post(f"{self.BASE_URL}/getTaskResult", json=check_data) as resp:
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
                    "body": image_base64,
                }
            }

            async with session.post(f"{self.BASE_URL}/createTask", json=task_data) as resp:
                result = await resp.json()
                if result.get("errorId"):
                    return None
                task_id = result.get("taskId")

            for _ in range(30):
                await asyncio.sleep(3)

                check_data = {
                    "clientKey": self.api_key,
                    "taskId": task_id
                }

                async with session.post(f"{self.BASE_URL}/getTaskResult", json=check_data) as resp:
                    result = await resp.json()

                    if result.get("status") == "ready":
                        return result.get("solution", {}).get("text")

        return None


class OpenAIIntegration:
    """OpenAI API integration"""

    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str, **kwargs) -> str:
        """Generate text"""
        import openai
        client = openai.AsyncOpenAI(api_key=self.api_key)

        response = await client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            **kwargs
        )

        return response.choices[0].message.content

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        """Analyze image with vision"""
        import openai
        client = openai.AsyncOpenAI(api_key=self.api_key)

        response = await client.chat.completions.create(
            model="gpt-4-vision-preview",
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_base64}"}
                    }
                ]
            }]
        )

        return response.choices[0].message.content

    async def function_call(self, prompt: str, functions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Use function calling"""
        import openai
        client = openai.AsyncOpenAI(api_key=self.api_key)

        response = await client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            functions=functions,
            function_call="auto"
        )

        message = response.choices[0].message
        if message.function_call:
            return json.loads(message.function_call.arguments)
        return {}


class AnthropicIntegration:
    """Anthropic Claude API integration"""

    def __init__(self, api_key: str, model: str = "claude-3-opus-20240229"):
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str, **kwargs) -> str:
        """Generate text"""
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=self.api_key)

        response = await client.messages.create(
            model=self.model,
            max_tokens=kwargs.get("max_tokens", 4096),
            messages=[{"role": "user", "content": prompt}]
        )

        return response.content[0].text

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        """Analyze image"""
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=self.api_key)

        response = await client.messages.create(
            model=self.model,
            max_tokens=4096,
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
                    {"type": "text", "text": prompt}
                ]
            }]
        )

        return response.content[0].text


class GoogleCloudVision:
    """Google Cloud Vision API integration"""

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def detect_text(self, image_base64: str) -> List[str]:
        """Detect text in image"""
        url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"

        payload = {
            "requests": [{
                "image": {"content": image_base64},
                "features": [{"type": "TEXT_DETECTION"}]
            }]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as resp:
                result = await resp.json()
                texts = result.get("responses", [{}])[0].get("textAnnotations", [])
                return [t.get("description", "") for t in texts]

    async def detect_labels(self, image_base64: str) -> List[Dict[str, Any]]:
        """Detect labels in image"""
        url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"

        payload = {
            "requests": [{
                "image": {"content": image_base64},
                "features": [{"type": "LABEL_DETECTION", "maxResults": 10}]
            }]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as resp:
                result = await resp.json()
                labels = result.get("responses", [{}])[0].get("labelAnnotations", [])
                return [
                    {"description": l.get("description"), "score": l.get("score")}
                    for l in labels
                ]

    async def detect_objects(self, image_base64: str) -> List[Dict[str, Any]]:
        """Detect objects in image"""
        url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"

        payload = {
            "requests": [{
                "image": {"content": image_base64},
                "features": [{"type": "OBJECT_LOCALIZATION"}]
            }]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as resp:
                result = await resp.json()
                objects = result.get("responses", [{}])[0].get("localizedObjectAnnotations", [])
                return [
                    {
                        "name": o.get("name"),
                        "score": o.get("score"),
                        "bounds": o.get("boundingPoly", {}).get("normalizedVertices")
                    }
                    for o in objects
                ]


class AWSTextract:
    """AWS Textract integration"""

    def __init__(self, access_key: str, secret_key: str, region: str = "us-east-1"):
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region

    async def analyze_document(self, image_base64: str) -> Dict[str, Any]:
        """Analyze document"""
        import boto3
        import base64

        client = boto3.client(
            "textract",
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region
        )

        image_bytes = base64.b64decode(image_base64)

        response = client.detect_document_detection(
            Document={"Bytes": image_bytes}
        )

        return {
            "blocks": response.get("Blocks", []),
            "text": self._extract_text(response),
        }

    def _extract_text(self, response: Dict) -> str:
        """Extract text from response"""
        lines = []
        for block in response.get("Blocks", []):
            if block.get("BlockType") == "LINE":
                lines.append(block.get("Text", ""))
        return "\n".join(lines)


class SeleniumGridIntegration:
    """Selenium Grid integration for distributed execution"""

    def __init__(self, grid_url: str):
        self.grid_url = grid_url

    async def get_nodes(self) -> List[Dict[str, Any]]:
        """Get available nodes"""
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{self.grid_url}/status") as resp:
                data = await resp.json()
                return data.get("value", {}).get("nodes", [])

    async def get_sessions(self) -> List[Dict[str, Any]]:
        """Get active sessions"""
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{self.grid_url}/sessions") as resp:
                data = await resp.json()
                return data.get("value", [])


class PuppeteerIntegration:
    """Puppeteer integration (Node.js bridge)"""

    def __init__(self, node_path: str = "node"):
        self.node_path = node_path

    async def execute_script(self, script: str, **kwargs) -> Any:
        """Execute a Puppeteer script"""
        import subprocess
        import tempfile

        # Write script to temp file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".js", delete=False) as f:
            f.write(script)
            script_path = f.name

        try:
            # Execute script
            result = subprocess.run(
                [self.node_path, script_path],
                capture_output=True,
                text=True,
                timeout=60
            )

            if result.returncode == 0:
                try:
                    return json.loads(result.stdout)
                except json.JSONDecodeError:
                    return result.stdout
            else:
                raise Exception(f"Script failed: {result.stderr}")
        finally:
            os.unlink(script_path)


class ZapierIntegration:
    """Zapier webhook integration"""

    def __init__(self):
        self.webhooks: Dict[str, str] = {}

    def register_webhook(self, name: str, url: str):
        """Register a Zapier webhook"""
        self.webhooks[name] = url

    async def trigger(self, name: str, data: Dict[str, Any]) -> bool:
        """Trigger a Zapier webhook"""
        if name not in self.webhooks:
            return False

        async with aiohttp.ClientSession() as session:
            async with session.post(self.webhooks[name], json=data) as resp:
                return resp.status == 200


class SlackNotifier:
    """Slack notification integration"""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    async def send_message(
        self,
        text: str,
        channel: Optional[str] = None,
        username: str = "Omega Bot",
        icon_emoji: str = ":robot_face:"
    ):
        """Send a Slack message"""
        payload = {
            "text": text,
            "username": username,
            "icon_emoji": icon_emoji,
        }

        if channel:
            payload["channel"] = channel

        async with aiohttp.ClientSession() as session:
            async with session.post(self.webhook_url, json=payload) as resp:
                return resp.status == 200

    async def send_notification(self, title: str, message: str, color: str = "#36a64f"):
        """Send a formatted notification"""
        payload = {
            "attachments": [{
                "color": color,
                "title": title,
                "text": message,
                "ts": int(datetime.now().timestamp())
            }]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(self.webhook_url, json=payload) as resp:
                return resp.status == 200


class EmailNotifier:
    """Email notification integration"""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        username: str,
        password: str,
        from_email: str
    ):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_email = from_email

    async def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html: bool = False
    ):
        """Send an email"""
        msg = MIMEMultipart()
        msg["From"] = self.from_email
        msg["To"] = to_email
        msg["Subject"] = subject

        content_type = "html" if html else "plain"
        msg.attach(MIMEText(body, content_type))

        # Send email in thread to avoid blocking
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._send, msg)

    def _send(self, msg: MIMEMultipart):
        """Send email synchronously"""
        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)


class DatabaseStorage:
    """SQLite database storage"""

    def __init__(self, db_path: str = ".omega_data.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Create tables
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS extractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT,
            type TEXT,
            data TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT,
            params TEXT,
            result TEXT,
            error TEXT,
            duration REAL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS workflows (
            id TEXT PRIMARY KEY,
            name TEXT,
            status TEXT,
            data TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)

        conn.commit()
        conn.close()

    def save_extraction(self, url: str, extraction_type: str, data: Any):
        """Save extracted data"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO extractions (url, type, data) VALUES (?, ?, ?)",
            (url, extraction_type, json.dumps(data, default=str))
        )

        conn.commit()
        conn.close()

    def get_extractions(
        self,
        url: Optional[str] = None,
        extraction_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get extracted data"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        query = "SELECT * FROM extractions WHERE 1=1"
        params = []

        if url:
            query += " AND url = ?"
            params.append(url)
        if extraction_type:
            query += " AND type = ?"
            params.append(extraction_type)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        cursor.execute(query, params)
        rows = cursor.fetchall()

        conn.close()

        return [
            {
                "id": row[0],
                "url": row[1],
                "type": row[2],
                "data": json.loads(row[3]),
                "timestamp": row[4],
            }
            for row in rows
        ]

    def save_action(self, action: str, params: Dict, result: Any, error: Optional[str] = None, duration: float = 0):
        """Save action log"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO actions (action, params, result, error, duration) VALUES (?, ?, ?, ?, ?)",
            (action, json.dumps(params), json.dumps(result, default=str), error, duration)
        )

        conn.commit()
        conn.close()

    def save_workflow(self, workflow_id: str, name: str, status: str, data: Dict):
        """Save workflow"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            "INSERT OR REPLACE INTO workflows (id, name, status, data) VALUES (?, ?, ?, ?)",
            (workflow_id, name, status, json.dumps(data, default=str))
        )

        conn.commit()
        conn.close()


class CloudStorage:
    """Cloud storage integration (S3, GCS, Azure)"""

    def __init__(
        self,
        provider: str = "s3",
        bucket: str = "",
        access_key: str = "",
        secret_key: str = "",
        region: str = "us-east-1"
    ):
        self.provider = provider
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region

    async def upload(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Upload data to cloud storage"""
        if self.provider == "s3":
            return await self._upload_s3(key, data, content_type)
        elif self.provider == "gcs":
            return await self._upload_gcs(key, data, content_type)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

    async def download(self, key: str) -> bytes:
        """Download data from cloud storage"""
        if self.provider == "s3":
            return await self._download_s3(key)
        elif self.provider == "gcs":
            return await self._download_gcs(key)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

    async def _upload_s3(self, key: str, data: bytes, content_type: str) -> str:
        """Upload to S3"""
        import boto3

        s3 = boto3.client(
            "s3",
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region
        )

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: s3.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type
            )
        )

        return f"s3://{self.bucket}/{key}"

    async def _download_s3(self, key: str) -> bytes:
        """Download from S3"""
        import boto3

        s3 = boto3.client(
            "s3",
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: s3.get_object(Bucket=self.bucket, Key=key)
        )

        return response["Body"].read()

    async def _upload_gcs(self, key: str, data: bytes, content_type: str) -> str:
        """Upload to GCS"""
        from google.cloud import storage

        client = storage.Client()
        bucket = client.bucket(self.bucket)
        blob = bucket.blob(key)

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: blob.upload_from_string(data, content_type=content_type))

        return f"gs://{self.bucket}/{key}"

    async def _download_gcs(self, key: str) -> bytes:
        """Download from GCS"""
        from google.cloud import storage

        client = storage.Client()
        bucket = client.bucket(self.bucket)
        blob = bucket.blob(key)

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, blob.download_as_bytes)


class BrowserExtensionBridge:
    """Bridge to communicate with browser extensions"""

    def __init__(self):
        self.extension_id: Optional[str] = None
        self.message_handlers: Dict[str, Callable] = {}

    async def connect(self, page, extension_id: str):
        """Connect to a browser extension"""
        self.extension_id = extension_id

        # Inject message bridge
        await page.evaluate("""
        () => {
            window.__omega_extension_bridge = {
                send: function(message) {
                    return new Promise((resolve) => {
                        const event = new CustomEvent('omega_extension_message', {
                            detail: message
                        });
                        document.dispatchEvent(event);

                        // Listen for response
                        const handler = (e) => {
                            resolve(e.detail);
                            document.removeEventListener('omega_extension_response', handler);
                        };
                        document.addEventListener('omega_extension_response', handler);
                    });
                }
            };
        }
        """)

    async def send_message(self, page, message: Dict[str, Any]) -> Any:
        """Send message to extension"""
        return await page.evaluate(f"""
        () => window.__omega_extension_bridge.send({json.dumps(message)})
        """)

    def register_handler(self, message_type: str, handler: Callable):
        """Register message handler"""
        self.message_handlers[message_type] = handler


class Integrations:
    """
    Complete integration system
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

        # Initialize integrations based on config
        self.anti_captcha: Optional[AntiCaptchaAPI] = None
        self.openai: Optional[OpenAIIntegration] = None
        self.anthropic: Optional[AnthropicIntegration] = None
        self.google_vision: Optional[GoogleCloudVision] = None
        self.aws_textract: Optional[AWSTextract] = None
        self.selenium_grid: Optional[SeleniumGridIntegration] = None
        self.puppeteer: Optional[PuppeteerIntegration] = None
        self.zapier: Optional[ZapierIntegration] = None
        self.slack: Optional[SlackNotifier] = None
        self.email: Optional[EmailNotifier] = None
        self.database: Optional[DatabaseStorage] = None
        self.cloud_storage: Optional[CloudStorage] = None
        self.extension_bridge: Optional[BrowserExtensionBridge] = None

        self._init_integrations()

    def _init_integrations(self):
        """Initialize configured integrations"""
        if self.config.get("anti_captcha_key"):
            self.anti_captcha = AntiCaptchaAPI(self.config["anti_captcha_key"])

        if self.config.get("openai_api_key"):
            self.openai = OpenAIIntegration(
                self.config["openai_api_key"],
                self.config.get("openai_model", "gpt-4")
            )

        if self.config.get("anthropic_api_key"):
            self.anthropic = AnthropicIntegration(
                self.config["anthropic_api_key"],
                self.config.get("anthropic_model", "claude-3-opus-20240229")
            )

        if self.config.get("google_vision_key"):
            self.google_vision = GoogleCloudVision(self.config["google_vision_key"])

        if self.config.get("aws_access_key"):
            self.aws_textract = AWSTextract(
                self.config["aws_access_key"],
                self.config.get("aws_secret_key", ""),
                self.config.get("aws_region", "us-east-1")
            )

        if self.config.get("selenium_grid_url"):
            self.selenium_grid = SeleniumGridIntegration(self.config["selenium_grid_url"])

        if self.config.get("slack_webhook"):
            self.slack = SlackNotifier(self.config["slack_webhook"])

        if self.config.get("smtp_host"):
            self.email = EmailNotifier(
                self.config["smtp_host"],
                self.config.get("smtp_port", 587),
                self.config.get("smtp_user", ""),
                self.config.get("smtp_pass", ""),
                self.config.get("smtp_from", "")
            )

        if self.config.get("enable_database", True):
            self.database = DatabaseStorage(self.config.get("db_path", ".omega_data.db"))

        if self.config.get("cloud_provider"):
            self.cloud_storage = CloudStorage(
                self.config["cloud_provider"],
                self.config.get("cloud_bucket", ""),
                self.config.get("cloud_access_key", ""),
                self.config.get("cloud_secret_key", ""),
                self.config.get("cloud_region", "us-east-1")
            )

        self.zapier = ZapierIntegration()
        self.puppeteer = PuppeteerIntegration()
        self.extension_bridge = BrowserExtensionBridge()
