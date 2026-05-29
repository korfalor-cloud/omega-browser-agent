# User Guides

Practical guides for using the Omega Browser Agent effectively.

## Table of Contents

- [Getting Started](#getting-started)
- [Browser Automation Guide](#browser-automation-guide)
- [CAPTCHA Solving Guide](#captcha-solving-guide)
- [AI Integration Guide](#ai-integration-guide)
- [Workflow Automation Guide](#workflow-automation-guide)
- [Monitoring Guide](#monitoring-guide)
- [Advanced Features Guide](#advanced-features-guide)

## Getting Started

### Prerequisites

- Python 3.8+
- A terminal with `pip` available

### Step 1: Install

```bash
cd omega-browser-agent
pip install -r requirements.txt
playwright install chromium
```

### Step 2: Configure

Copy the example environment file and fill in your API keys:

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Required for AI task execution
OPENAI_API_KEY=sk-...

# Optional: for CAPTCHA solving
CAPTCHA_API_KEY=your_2captcha_key

# Browser settings
HEADLESS=false
```

### Step 3: Verify Installation

```bash
python test_installation.py
```

### Step 4: Run Your First Script

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com")
        title = await agent.get_page_title()
        print(f"Page title: {title}")

asyncio.run(main())
```

### Step 5: Use the CLI

```bash
# Interactive browsing
omega-agent browse https://example.com

# Search the web
omega-agent search "Python tutorials"

# Extract data
omega-agent extract https://news.ycombinator.com --type links
```

---

## Browser Automation Guide

### Navigation

```python
async with OmegaBrowserAgent() as agent:
    # Navigate to a URL
    await agent.goto("https://example.com")

    # Get current URL and title
    url = await agent.get_page_url()
    title = await agent.get_page_title()

    # Get raw HTML
    html = await agent.get_page_content()
```

### Clicking Elements

The agent finds elements using multiple strategies. You can pass a CSS selector, visible text, ARIA label, or placeholder:

```python
# By CSS selector
await agent.click("button#submit")

# By visible text
await agent.click("Sign In")

# By ARIA label
await agent.click("[aria-label='Close dialog']")

# By partial text match
await agent.click("Get Started")
```

If the element is not found by any strategy, an `Exception` is raised.

### Typing and Form Filling

```python
# Fill a field (clicks first, then types with human-like speed)
await agent.fill("input[name='email']", "user@example.com")

# Type into the currently focused element
await agent.type("Hello, world!")

# Press keyboard keys
await agent.press("Enter")
await agent.press("Tab")
await agent.press("Escape")
```

### Scrolling

```python
# Scroll down (default: 3 ticks)
await agent.scroll("down")

# Scroll up
await agent.scroll("up", amount=5)

# Scroll horizontally
await agent.scroll("right")
```

### Waiting for Elements

```python
# Wait up to 15 seconds for an element to appear
await agent.wait_for_element(".results-container", timeout=15000)
```

### Screenshots

```python
# Take a screenshot and save to file
await agent.take_screenshot("screenshot.png")

# Take a screenshot and get bytes
image_bytes = await agent.take_screenshot()
```

### Human-Like Behavior

Every interaction automatically includes human-like behavior:
- Mouse movements follow bezier curves with variable speed
- Typing has 50-150ms delays between keystrokes with a 2% chance of typos
- Random delays are inserted between actions
- Scroll amounts are randomized

You can also explicitly use the behavior module:

```python
from omega_agent import HumanBehavior

behavior = HumanBehavior()
await behavior.simulate_reading(agent.page, duration=3.0)
await behavior.hover_randomly(agent.page)
```

---

## CAPTCHA Solving Guide

### Automatic Detection and Solving

CAPTCHAs are automatically detected and solved after every navigation and click:

```python
async with OmegaBrowserAgent(config={"captcha_api_key": "YOUR_KEY"}) as agent:
    await agent.goto("https://site-with-captcha.com")
    # Agent automatically detects and attempts to solve any CAPTCHA
```

### Supported CAPTCHA Types

| Type | Detection | Auto-Solve |
|------|-----------|------------|
| reCAPTCHA v2 | Yes | API + checkbox fallback |
| reCAPTCHA v3 | Yes | API |
| hCaptcha | Yes | API + checkbox fallback |
| Cloudflare Challenge | Yes | Wait + retry |
| Image CAPTCHA | Yes | Vision AI + API |
| Text CAPTCHA | Yes | Vision AI |

### Solving Strategy Order

1. **External API** -- Sends challenge to 2Captcha or Anti-Captcha (requires API key)
2. **Vision AI** -- Screenshots the CAPTCHA and sends to GPT-4V or Claude (requires AI API key)
3. **Checkbox Fallback** -- Clicks the checkbox directly (works sometimes)
4. **Human-in-the-Loop** -- Pauses execution for manual solving

### Manual CAPTCHA Solving

```python
async with OmegaBrowserAgent() as agent:
    await agent.goto("https://site-with-captcha.com")

    # Check if CAPTCHA is present
    if await agent.captcha_solver.detect(agent.page):
        # Get the CAPTCHA image
        image = await agent.captcha_solver.get_captcha_image(agent.page)
        # Save it for manual inspection
        with open("captcha.png", "wb") as f:
            f.write(image)

        # Wait for user to solve it manually (up to 2 minutes)
        solved = await agent.captcha_solver.wait_for_captcha_solved(agent.page, timeout=120)
        if not solved:
            print("CAPTCHA was not solved in time")
```

### Using CAPTCHA API Services

```python
# Set your API key
config = {"captcha_api_key": "your_2captcha_api_key"}

async with OmegaBrowserAgent(config=config) as agent:
    await agent.goto("https://protected-site.com")
    # Solving is automatic
```

---

## AI Integration Guide

### Setting Up AI

```python
config = {
    "ai_model": "gpt-4",
}

agent = OmegaBrowserAgent(config=config)
```

Or set API keys in your environment:

```bash
export OPENAI_API_KEY=sk-...
export ANTHROPIC_API_KEY=sk-ant-...
```

### Task Execution

The simplest way to use AI is `execute_task()`:

```python
async with OmegaBrowserAgent() as agent:
    await agent.goto("https://amazon.com")
    result = await agent.execute_task("Search for wireless headphones under $50")
    print(result)
```

The agent will:
1. Read the current page state (elements, headings, forms)
2. Use the AI to decompose the task into steps
3. Execute each step with human-like behavior
4. Learn from successes and failures

### Advanced AI Engine

For more control, use the `AIEngine` directly:

```python
from omega_agent import AIEngine

ai = AIEngine({
    "openai_api_key": "sk-...",
    "anthropic_api_key": "sk-ant-...",
})

# Create a plan
page_state = await dom_reader.get_page_state(page)
task = await ai.create_plan("Fill out the contact form", page_state)

# Check confidence and risk for each step
for step in task.steps:
    print(f"Step: {step.description}")
    print(f"  Confidence: {step.confidence}")
    print(f"  Risk: {step.risk}")
```

### Visual Understanding

Use vision AI to analyze screenshots:

```python
ai = AIEngine({"openai_api_key": "sk-..."})

# Take a screenshot
screenshot = await agent.take_screenshot()
import base64
screenshot_b64 = base64.b64encode(screenshot).decode()

# Analyze it
description = await ai.analyze_page_visually(
    screenshot_b64,
    "What form fields are visible on this page?"
)
print(description)
```

### Chain-of-Thought Reasoning

```python
reasoning = await ai.reason_about_situation(
    "The login form is not submitting. What could be wrong?",
    {"url": page.url, "elements": interactive_elements}
)
print(reasoning)
```

### Multi-Model Fallback

The `ModelManager` tries models in order:

```python
from omega_agent import ModelManager, OpenAIModel, AnthropicModel

manager = ModelManager()
manager.add_model("openai", OpenAIModel("sk-...", "gpt-4"), is_primary=True)
manager.add_model("anthropic", AnthropicModel("sk-ant-...", "claude-3-opus"))

# Tries OpenAI first, falls back to Anthropic
result = await manager.generate("Explain this page")
```

---

## Workflow Automation Guide

### Creating a Workflow

```python
from omega_agent import WorkflowEngine

engine = WorkflowEngine()

workflow = engine.create_workflow(
    name="Daily News Scraping",
    description="Extract top headlines from news sites",
    steps=[
        {
            "action": "navigate",
            "params": {"url": "https://news.ycombinator.com"}
        },
        {
            "action": "extract",
            "params": {"content_type": "links"}
        },
        {
            "action": "navigate",
            "params": {"url": "https://reddit.com/r/programming"}
        },
        {
            "action": "extract",
            "params": {"content_type": "links"}
        }
    ]
)
```

### Registering Action Handlers

Before executing workflows, register handlers for each action:

```python
async def handle_navigate(url):
    await agent.goto(url)

async def handle_extract(content_type):
    return await agent.extract_content(content_type)

engine.register_action("navigate", handle_navigate)
engine.register_action("extract", handle_extract)
```

### Executing Workflows

```python
result = await engine.execute_workflow(workflow)
print(f"Status: {result['status']}")
print(f"Duration: {result['duration']}s")
```

### Conditional Steps

Steps can have conditions that are evaluated before execution:

```python
steps = [
    {"action": "extract", "params": {"content_type": "text"}},
    {
        "action": "click",
        "params": {"selector": ".next-page"},
        "condition": "has_more_pages == true"
    }
]
```

The `ConditionalEngine` supports operators: `==`, `!=`, `>`, `<`, `>=`, `<=`, `contains`, `starts_with`, `ends_with`, `matches`, `in`, `not_in`, `is_empty`, `is_not_empty`.

### Loop Steps

```python
steps = [
    {
        "action": "extract",
        "params": {"content_type": "links"},
        "loop_condition": "page_count < 5",
        "loop_max": 10
    }
]
```

### Workflow Variables

```python
workflow = engine.create_workflow(
    name="Search and Extract",
    steps=[
        {"action": "navigate", "params": {"url": "{{base_url}}"}},
        {"action": "fill", "params": {"selector": "input[name='q']", "text": "{{query}}"}},
        {"action": "press", "params": {"key": "Enter"}},
        {"action": "extract", "params": {"content_type": "all"}}
    ],
    variables={
        "base_url": "https://google.com",
        "query": "Python automation"
    }
)
```

### Templates

Save workflows as reusable templates:

```python
# Save
engine.template_manager.save_template("daily_scrape", workflow)

# Load with different variables
new_workflow = engine.template_manager.load_template("daily_scrape", {
    "base_url": "https://bing.com",
    "query": "machine learning"
})
```

### Webhooks

```python
engine.webhook_manager.register_webhook("my_hook", "https://hooks.example.com/notify", [
    "workflow_start",
    "workflow_complete",
    "workflow_failure"
])
```

### Recording Workflows

Record your actions and replay them:

```python
engine.recorder.start_recording()
# ... perform actions ...
workflow = engine.recorder.stop_recording()
# Save the workflow for later replay
```

---

## Monitoring Guide

### Starting the Monitoring System

```python
from omega_agent import Monitoring

monitoring = Monitoring({
    "log_dir": ".omega_logs",
    "enable_dashboard": True,
    "dashboard_port": 8080
})

await monitoring.start()
```

### Action Logging

```python
monitoring.action_logger.start_session("my_session")
monitoring.action_logger.log_action(
    action="click",
    params={"selector": "#submit"},
    result="success",
    duration=0.35
)

# Get summary
summary = monitoring.action_logger.get_summary()
print(f"Total actions: {summary['total_actions']}")
print(f"Errors: {summary['error_count']}")

# Export session
monitoring.action_logger.export_session("session_log.json")
```

### Performance Metrics

```python
monitoring.performance_monitor.start_timer("page_load")
await agent.goto("https://example.com")
duration = monitoring.performance_monitor.stop_timer("page_load")

# Get statistics
stats = monitoring.performance_monitor.get_stats("page_load")
print(f"Mean: {stats['mean']:.2f}s")
print(f"P95: {stats['p95']:.2f}s")
```

### Resource Monitoring

```python
# Start background monitoring
await monitoring.resource_monitor.start()

# Get current usage
resources = monitoring.resource_monitor.get_current()
print(f"CPU: {resources['cpu_percent']}%")
print(f"Memory: {resources['memory_percent']}%")
print(f"Disk: {resources['disk_percent']}%")
```

### Network Monitoring

```python
# Logs all requests and responses automatically
summary = monitoring.network_monitor.get_summary()
print(f"Total requests: {summary['total_requests']}")
print(f"Status codes: {summary['status_counts']}")
```

### Live DOM Inspector

```python
# Inspect an element
info = await monitoring.dom_inspector.inspect_element(agent.page, "#my-element")
print(f"Tag: {info['tag']}")
print(f"Bounds: {info['bounds']}")

# Highlight an element on the page
await monitoring.dom_inspector.highlight_element(agent.page, ".important")

# Get the full DOM tree
tree = await monitoring.dom_inspector.get_element_tree(agent.page, max_depth=3)
```

### Debug Mode

```python
monitoring.debug_mode.enable()
monitoring.debug_mode.step_mode = True  # Pause after each step

# Add breakpoints
from omega_agent.monitoring import Breakpoint
bp = Breakpoint(condition="step_number == 5")
monitoring.debug_mode.add_breakpoint(bp)

# Resume execution
monitoring.debug_mode.resume()
monitoring.debug_mode.continue_execution()
```

### Video Recording

```python
# Start recording in the background
import asyncio
asyncio.create_task(monitoring.video_recorder.start_recording(agent.page, fps=10))

# ... perform actions ...

# Stop and save
path = await monitoring.video_recorder.stop_recording("my_session")
print(f"Frames saved to: {path}")
```

### Web Dashboard

Access the dashboard at `http://localhost:8080` when `enable_dashboard` is `True`. It shows:
- CPU, memory, and disk usage
- Active workflows with status
- Recent log entries
- Auto-refreshes every 5 seconds

### Prometheus Metrics

The Docker Compose setup includes Prometheus. Configure scrape targets in `monitoring/prometheus.yml`.

---

## Advanced Features Guide

### Browser Fingerprinting

Each session generates a unique fingerprint:

```python
from omega_agent import BrowserFingerprint

fingerprint = BrowserFingerprint.generate("chrome")
print(fingerprint["user_agent"])
print(fingerprint["screen_resolution"])
print(fingerprint["webgl_renderer"])
```

### Proxy Rotation

```python
from omega_agent import ProxyManager

proxy_mgr = ProxyManager()
proxy_mgr.add_proxy("http://proxy1:8080", "user", "pass")
proxy_mgr.add_proxy("http://proxy2:8080")
proxy_mgr.add_proxies_from_file("proxies.txt")  # Format: ip:port:user:pass

proxy = proxy_mgr.get_next_proxy()  # Round-robin
proxy = proxy_mgr.get_random_proxy()

# Mark proxy status
proxy_mgr.mark_success(proxy)
proxy_mgr.mark_failed(proxy)
```

### Session Persistence

```python
from omega_agent import SessionManager

session_mgr = SessionManager()

# Save session (cookies, localStorage, etc.)
await session_mgr.save_session_state(context, "my_session")

# List saved sessions
sessions = session_mgr.list_sessions()

# Load session on next run
state = session_mgr.load_session("my_session")
# Pass to BrowserCore config: {"session": "my_session"}
```

### Multi-Tab Management

```python
from omega_agent import TabManager

tab_mgr = TabManager(context)
tab1 = await tab_mgr.open_tab("https://example.com", name="main")
tab2 = await tab_mgr.open_tab("https://google.com", name="search")

await tab_mgr.switch_tab("main")
page = tab_mgr.get_active_page()

await tab_mgr.close_tab("search")
```

### Network Throttling

```python
from omega_agent import NetworkThrottler

# Emulate slow connection
await NetworkThrottler.apply(page, "slow_3g")

# Go offline
await NetworkThrottler.go_offline(page)

# Restore
await NetworkThrottler.go_online(page)
```

Available profiles: `fast_3g`, `slow_3g`, `offline`, `dsl`, `cable`, `4g`, `wifi`

### Mobile Emulation

```python
from omega_agent import MobileEmulator

device = MobileEmulator.get_device("iphone_14")
print(device["viewport"])  # {"width": 390, "height": 844}

# Available devices: iphone_14, iphone_14_pro_max, pixel_7, galaxy_s23, ipad_pro
```

### Resource Blocking

```python
# Block images and fonts
await browser_core.block_resources(["image", "font"])

# Block ads
await browser_core.block_urls(["doubleclick.net", "googlesyndication.com"])
```

### Cookie and Storage Management

```python
# Cookies
cookies = await browser_core.get_cookies()
await browser_core.set_cookies([{"name": "session", "value": "abc123", "domain": ".example.com"}])
await browser_core.clear_cookies()

# localStorage
storage = await browser_core.get_local_storage()
await browser_core.set_local_storage({"key": "value"})
await browser_core.clear_local_storage()
```

### Geolocation

```python
await browser_core.set_geolocation(40.7128, -74.0060, accuracy=50)
await browser_core.grant_permissions(["geolocation"])
```

### Request Interception

```python
async def log_request(request):
    print(f"{request.method} {request.url}")

await browser_core.intercept_requests(log_request)

async def log_response(response):
    print(f"{response.status} {response.url}")

await browser_core.intercept_responses(log_response)
```

### Custom CSS and JavaScript Injection

```python
await browser_core.inject_css("body { background: red !important; }")
await browser_core.inject_js("console.log('Injected!')")
```

### Configuration System

```python
from omega_agent.config import OmegaConfig, load_config

# Auto-discover config file
config = load_config()

# Explicit file
config = OmegaConfig(config_file="my_config.yaml")

# Access values with dot notation
timeout = config.get("agent.timeout")
model = config.get("ai.model")

# Set values
config.set("ai.temperature", 0.5)

# Watch for changes
unsubscribe = config.watch(lambda cfg: print("Config changed!"))

# Save to file
config.save("current_config.json")

# Reload from disk
config.reload()
```

### Database Storage

```python
from omega_agent import DatabaseStorage

db = DatabaseStorage("my_data.db")

# Store extracted data
db.save_extraction("https://example.com", "links", {"links": [...]})

# Query extractions
results = db.get_extractions(url="https://example.com")

# Store action logs
db.save_action("click", {"selector": "#btn"}, "success", duration=0.3)
```

### Slack Notifications

```python
from omega_agent import SlackNotifier

slack = SlackNotifier("https://hooks.slack.com/services/...")
await slack.send_message("Task completed successfully!")
await slack.send_notification("Extraction Done", "Found 150 links", color="#36a64f")
```

### Email Notifications

```python
from omega_agent import EmailNotifier

email = EmailNotifier("smtp.gmail.com", 587, "user@gmail.com", "app-password", "user@gmail.com")
await email.send_email("admin@example.com", "Task Report", "All tasks completed.")
```
