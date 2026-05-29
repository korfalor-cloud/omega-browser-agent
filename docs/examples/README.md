# Examples

Working examples for the Omega Browser Agent.

## Table of Contents

- [Basic Usage](#basic-usage)
- [Advanced Examples](#advanced-examples)
- [Integration Examples](#integration-examples)
- [Real-World Use Cases](#real-world-use-cases)
- [Best Practices](#best-practices)
- [Troubleshooting](#troubleshooting)

## Basic Usage

### Hello World

The simplest possible example -- open a page and print its title.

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

### Google Search

Navigate to Google, type a query, and extract the results.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://www.google.com")
        await agent.fill("textarea[name='q']", "AI browser automation")
        await agent.press("Enter")
        await asyncio.sleep(2)

        content = await agent.extract_content("links")
        print(f"Found {content.get('total', 0)} links")

        for link in content.get("internal", [])[:5]:
            print(f"  {link['text'][:60]}")
            print(f"  {link['href']}")

asyncio.run(main())
```

### Form Filling

Fill out a contact form with multiple fields.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com/contact")

        await agent.fill("input[name='name']", "Jane Doe")
        await agent.fill("input[name='email']", "jane@example.com")
        await agent.fill("input[name='phone']", "+1-555-0123")
        await agent.fill("textarea[name='message']", "Hello, I have a question about your product.")

        # Select from dropdown
        await agent.action_executor.select_option(
            await agent.dom_reader.find_element(agent.page, "select[name='subject']"),
            "support"
        )

        # Submit
        await agent.click("button[type='submit']")

asyncio.run(main())
```

### Data Extraction

Extract all content types from a page.

```python
import asyncio
import json
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://news.ycombinator.com")

        # Extract everything
        data = await agent.extract_content("all")

        print(f"Title: {data['title']}")
        print(f"Links: {data['links']['total']}")
        print(f"Images: {data['images']['count']}")
        print(f"Tables: {data['tables']['count']}")
        print(f"Forms: {data['forms']['count']}")

        # Extract just links
        links = await agent.extract_content("links")
        for link in links.get("internal", [])[:10]:
            print(f"  {link['text'][:50]} -> {link['href']}")

        # Save to file
        with open("extracted_data.json", "w") as f:
            json.dump(data, f, indent=2)

asyncio.run(main())
```

### Screenshots

Take screenshots at various points during automation.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com")
        await agent.take_screenshot("01_initial.png")

        await agent.click("More Information")
        await agent.take_screenshot("02_after_click.png")

        # Get screenshot as bytes (e.g., for sending to AI)
        image_bytes = await agent.take_screenshot()
        print(f"Screenshot size: {len(image_bytes)} bytes")

asyncio.run(main())
```

---

## Advanced Examples

### AI-Powered Task Execution

Let the agent plan and execute a complex task.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://www.reddit.com")

        result = await agent.execute_task("Find the top post on the front page and extract its title and score")

        print(f"Task: {result['task']}")
        print(f"Steps executed: {result['steps_executed']}")
        print(f"Successful: {result['successful']}")

        for step_result in result['results']:
            status = "OK" if step_result['success'] else "FAIL"
            print(f"  [{status}] {step_result.get('step', {}).get('description', 'N/A')}")

asyncio.run(main())
```

### Headless Mode with Configuration

Run in headless mode with custom configuration for production use.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    config = {
        "ai_model": "gpt-4",
        "captcha_api_key": "YOUR_KEY",
    }

    async with OmegaBrowserAgent(config=config) as agent:
        await agent.initialize(headless=True)
        await agent.goto("https://example.com")

        # Agent runs without a visible browser window
        data = await agent.extract_content("all")
        print(f"Extracted {len(data.get('text', {}).get('content', ''))} chars")

asyncio.run(main())
```

### Self-Learning Pattern

Run the same task multiple times and observe the agent improving.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    agent = OmegaBrowserAgent()
    await agent.initialize()

    # First visit -- agent learns the site structure
    await agent.goto("https://example.com")
    await agent.click("Some Button")
    stats = agent.learning_engine.get_learning_stats()
    print(f"After first visit: {stats}")

    # Second visit -- agent uses learned patterns
    await agent.goto("https://example.com")
    best = agent.learning_engine.get_best_strategy("click Some Button")
    print(f"Best strategy: {best}")

    # Check learning progress
    patterns = agent.learning_engine.analyze_patterns()
    print(f"Success factors: {patterns['success_factors']}")
    print(f"Domain expertise: {patterns['domain_expertise']}")

    await agent.close()

asyncio.run(main())
```

### Custom DOM Extraction

Extract specific elements using CSS selectors or XPath.

```python
import asyncio
from omega_agent import OmegaBrowserAgent
from omega_agent import DataExtractor

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com")

        extractor = DataExtractor()

        # Extract by CSS selector
        results = await extractor.extract_specific(agent.page, "article h2")
        for item in results['elements']:
            print(f"  {item['text']}")

        # Extract by XPath
        results = await extractor.extract_by_xpath(agent.page, "//div[@class='price']")
        for item in results['elements']:
            print(f"  {item['text']}")

        # Extract emails from page text
        text_data = await extractor.extract(agent.page, "text")
        emails = extractor.extract_emails(text_data['content'])
        print(f"Found emails: {emails}")

        # Extract phone numbers
        phones = extractor.extract_phones(text_data['content'])
        print(f"Found phones: {phones}")

asyncio.run(main())
```

### Browser Core with Stealth and Proxies

Use `BrowserCore` directly for maximum control.

```python
import asyncio
from omega_agent import BrowserCore

async def main():
    config = {
        "browser": "chrome",
        "headless": True,
    }

    core = BrowserCore(config)

    # Add proxies
    core.proxy_manager.add_proxy("http://proxy1:8080", "user", "pass")
    core.proxy_manager.add_proxy("http://proxy2:8080")

    await core.initialize()

    # The browser has a unique fingerprint, stealth scripts, and proxy rotation
    fingerprint = core.get_fingerprint()
    print(f"User Agent: {fingerprint['user_agent']}")
    print(f"Screen: {fingerprint['screen_resolution']}")

    # Navigate and extract
    await core.page.goto("https://httpbin.org/ip")
    content = await core.page.content()
    print(content[:500])

    # Set cookies
    await core.set_cookies([{"name": "test", "value": "123", "domain": ".example.com"}])

    # Save session for next time
    config["save_session"] = "my_session"
    await core.close()

asyncio.run(main())
```

### Multi-Tab Automation

Work with multiple tabs simultaneously.

```python
import asyncio
from omega_agent import BrowserCore, TabManager

async def main():
    core = BrowserCore({"browser": "chrome"})
    await core.initialize()

    tab_mgr = TabManager(core.context)

    # Open tabs
    await tab_mgr.open_tab("https://example.com", name="site1")
    await tab_mgr.open_tab("https://httpbin.org", name="api")

    # Switch between tabs
    await tab_mgr.switch_tab("site1")
    title1 = await tab_mgr.get_active_page().title()

    await tab_mgr.switch_tab("api")
    title2 = await tab_mgr.get_active_page().title()

    print(f"Tab 1: {title1}")
    print(f"Tab 2: {title2}")

    # List all tabs
    print(f"Open tabs: {tab_mgr.list_tabs()}")

    await core.close()

asyncio.run(main())
```

---

## Integration Examples

### With OpenAI GPT-4

```python
import asyncio
from omega_agent import AIEngine, DOMReader

async def main():
    ai = AIEngine({"openai_api_key": "sk-..."})

    # Use for page analysis
    from omega_agent.ai_engine import PageState
    page_state = PageState(
        url="https://example.com",
        title="Example",
        content="...",
        interactive_elements=[],
        headings=[],
        links=[],
        forms=[],
        accessibility_tree={}
    )

    task = await ai.create_plan("Find and click the login button", page_state)
    for step in task.steps:
        print(f"  {step.action}: {step.description} (confidence: {step.confidence})")

asyncio.run(main())
```

### With Anthropic Claude

```python
import asyncio
from omega_agent import AIEngine

async def main():
    ai = AIEngine({"anthropic_api_key": "sk-ant-..."})

    reasoning = await ai.reason_about_situation(
        "The page shows a CAPTCHA. What should I do?",
        {"url": "https://protected-site.com", "captcha_type": "recaptcha_v2"}
    )
    print(reasoning)

asyncio.run(main())
```

### With 2Captcha API

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    config = {"captcha_api_key": "YOUR_2CAPTCHA_KEY"}

    async with OmegaBrowserAgent(config=config) as agent:
        await agent.goto("https://protected-site.com")
        # CAPTCHA is automatically detected and solved
        await agent.fill("input[name='username']", "myuser")
        await agent.fill("input[name='password']", "mypass")
        await agent.click("button[type='submit']")

asyncio.run(main())
```

### With Slack Notifications

```python
import asyncio
from omega_agent import OmegaBrowserAgent, SlackNotifier

async def main():
    slack = SlackNotifier("https://hooks.slack.com/services/...")

    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com")
        data = await agent.extract_content("links")

        await slack.send_notification(
            "Extraction Complete",
            f"Found {data['total']} links on example.com",
            color="#36a64f"
        )

asyncio.run(main())
```

### With Database Storage

```python
import asyncio
from omega_agent import OmegaBrowserAgent, DatabaseStorage

async def main():
    db = DatabaseStorage("scraping_results.db")

    urls = ["https://example.com", "https://httpbin.org"]

    async with OmegaBrowserAgent() as agent:
        for url in urls:
            await agent.goto(url)
            data = await agent.extract_content("all")
            db.save_extraction(url, "all", data)
            db.save_action("extract", {"url": url}, "success")
            print(f"Saved data for {url}")

    # Query later
    results = db.get_extractions()
    for r in results:
        print(f"  {r['url']} at {r['timestamp']}")

asyncio.run(main())
```

### Docker Deployment

```bash
# Start all services
docker-compose up -d

# Run a task
docker-compose exec agent python -c "
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto('https://example.com')
        print(await agent.get_page_title())

asyncio.run(main())
"

# View logs
docker-compose logs -f agent

# Stop
docker-compose down
```

---

## Real-World Use Cases

### Price Monitoring

Track product prices across multiple sites.

```python
import asyncio
from omega_agent import OmegaBrowserAgent, DatabaseStorage

async def check_price(agent, url, selector):
    await agent.goto(url)
    element = await agent.dom_reader.find_element(agent.page, selector)
    if element:
        text = await element.text_content()
        return text.strip()
    return None

async def main():
    db = DatabaseStorage("prices.db")
    products = [
        {"url": "https://store1.com/widget", "selector": ".price"},
        {"url": "https://store2.com/widget", "selector": "[data-price]"},
    ]

    async with OmegaBrowserAgent() as agent:
        for product in products:
            price = await check_price(agent, product["url"], product["selector"])
            if price:
                db.save_action("price_check", product, price)
                print(f"{product['url']}: {price}")

asyncio.run(main())
```

### Form Submission Pipeline

Automate form submissions with validation.

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def submit_form(agent, data):
    await agent.goto("https://example.com/apply")

    await agent.fill("input[name='first_name']", data["first_name"])
    await agent.fill("input[name='last_name']", data["last_name"])
    await agent.fill("input[name='email']", data["email"])
    await agent.fill("textarea[name='cover_letter']", data["cover_letter"])

    # Upload resume
    upload = await agent.dom_reader.find_element(agent.page, "input[type='file']")
    if upload:
        await agent.action_executor.upload_file(upload, data["resume_path"])

    await agent.click("button[type='submit']")

    # Wait for confirmation
    await agent.wait_for_element(".success-message", timeout=10000)

async def main():
    applicants = [
        {"first_name": "Alice", "last_name": "Smith", "email": "alice@example.com",
         "cover_letter": "I am interested...", "resume_path": "/tmp/alice.pdf"},
    ]

    async with OmegaBrowserAgent() as agent:
        for applicant in applicants:
            try:
                await submit_form(agent, applicant)
                print(f"Submitted for {applicant['first_name']}")
            except Exception as e:
                print(f"Failed for {applicant['first_name']}: {e}")

asyncio.run(main())
```

### News Aggregation

Collect headlines from multiple news sources.

```python
import asyncio
import json
from omega_agent import OmegaBrowserAgent

async def main():
    sources = [
        ("https://news.ycombinator.com", "h3 a", "Hacker News"),
        ("https://reddit.com/r/programming", "h3", "Reddit Programming"),
    ]

    all_headlines = []

    async with OmegaBrowserAgent() as agent:
        for url, selector, source_name in sources:
            try:
                await agent.goto(url)
                await asyncio.sleep(2)

                elements = await agent.page.query_selector_all(selector)
                for el in elements[:10]:
                    text = await el.text_content()
                    if text:
                        all_headlines.append({
                            "source": source_name,
                            "headline": text.strip()
                        })
            except Exception as e:
                print(f"Error on {source_name}: {e}")

    print(f"Collected {len(all_headlines)} headlines:")
    for h in all_headlines[:20]:
        print(f"  [{h['source']}] {h['headline'][:60]}")

asyncio.run(main())
```

### Login and Session Management

Persist login sessions across runs.

```python
import asyncio
from omega_agent import BrowserCore, SessionManager

async def login(core):
    await core.page.goto("https://example.com/login")
    await core.page.fill("input[name='username']", "myuser")
    await core.page.fill("input[name='password']", "mypass")
    await core.page.click("button[type='submit']")
    await core.page.wait_for_load_state("networkidle")

async def main():
    config = {
        "session": "example_login",  # Restore this session
        "save_session": "example_login",  # Save on close
    }

    core = BrowserCore(config)
    await core.initialize()

    # Check if already logged in
    await core.page.goto("https://example.com/dashboard")
    if "login" in core.page.url:
        print("Not logged in, performing login...")
        await login(core)
    else:
        print("Session restored, already logged in!")

    # Continue with authenticated actions
    content = await core.page.content()
    print(f"Dashboard content length: {len(content)}")

    await core.close()

asyncio.run(main())
```

---

## Best Practices

### 1. Always Use Context Managers

```python
# Good
async with OmegaBrowserAgent() as agent:
    await agent.goto("https://example.com")

# Avoid
agent = OmegaBrowserAgent()
await agent.initialize()
try:
    await agent.goto("https://example.com")
finally:
    await agent.close()
```

### 2. Handle Errors Gracefully

```python
async with OmegaBrowserAgent() as agent:
    try:
        await agent.click("Maybe Exists")
    except Exception as e:
        print(f"Element not found: {e}")
        # Try alternative
        await agent.click("Alternative Button")
```

### 3. Use Appropriate Timeouts

```python
# Wait for dynamic content
await agent.wait_for_element(".results", timeout=15000)

# Add delays for slow sites
await asyncio.sleep(3)
```

### 4. Use Headless Mode in Production

```python
async with OmegaBrowserAgent() as agent:
    await agent.initialize(headless=True)
```

### 5. Configure Memory for Learning

```python
# The agent learns automatically when memory is enabled
# Memory is stored in .omega_memory/ by default
# Clear it if you want a fresh start
agent.memory.clear_memory()
```

### 6. Use Specific Content Types for Extraction

```python
# Faster than extracting everything
links = await agent.extract_content("links")
text = await agent.extract_content("text")
```

### 7. Use Workflows for Repeated Tasks

```python
engine = WorkflowEngine()
workflow = engine.create_workflow("Daily Scrape", steps=[...])
# Save as template for reuse
engine.template_manager.save_template("daily_scrape", workflow)
```

### 8. Monitor Resource Usage

```python
from omega_agent import Monitoring

monitoring = Monitoring()
await monitoring.start()

# Check resources periodically
resources = monitoring.resource_monitor.get_current()
if resources['memory_percent'] > 80:
    print("Warning: High memory usage")
```

### 9. Use Stealth for Protected Sites

The agent applies stealth by default, but for heavily protected sites:

```python
from omega_agent import BrowserCore, StealthManager

core = BrowserCore({"browser": "chrome"})
await core.initialize()
# Stealth scripts are automatically applied
# Additional: use proxies, rotate fingerprints
```

### 10. Save and Resume Sessions

```python
# First run: login and save session
config = {"save_session": "my_site"}
core = BrowserCore(config)
await core.initialize()
# ... login actions ...
await core.close()

# Later run: restore session
config = {"session": "my_site"}
core = BrowserCore(config)
await core.initialize()
# Already logged in
```

---

## Troubleshooting

### "Agent not initialized" Error

You must call `initialize()` or use `async with` before calling any other method.

```python
# Wrong
agent = OmegaBrowserAgent()
await agent.goto("https://example.com")  # RuntimeError

# Correct
async with OmegaBrowserAgent() as agent:
    await agent.goto("https://example.com")
```

### Element Not Found

The agent uses multiple strategies to find elements. If it still fails:

1. Check the selector -- use browser DevTools to verify
2. Wait for the element to appear:
   ```python
   await agent.wait_for_element(".my-element", timeout=15000)
   ```
3. Try different selector strategies:
   ```python
   # By text
   await agent.click("Sign In")
   # By ARIA label
   await agent.click("[aria-label='Sign In']")
   # By placeholder
   await agent.fill("Email address", "user@example.com")
   ```

### CAPTCHA Not Being Solved

1. Ensure you have a valid API key in config
2. Check if the CAPTCHA type is supported
3. Try the human-in-the-loop fallback:
   ```python
   solved = await agent.captcha_solver.wait_for_captcha_solved(agent.page, timeout=120)
   ```

### Browser Crashes or Hangs

1. Increase shared memory for Docker:
   ```yaml
   shm_size: "2gb"
   ```
2. Run in headless mode to reduce resource usage
3. Block unnecessary resources:
   ```python
   await agent.page.route("**/*.{png,jpg,gif,svg,woff,woff2}", lambda route: route.abort())
   ```

### Detection by Websites

1. Ensure stealth mode is enabled (it is by default)
2. Use proxies:
   ```python
   core.proxy_manager.add_proxy("http://proxy:8080")
   ```
3. Use realistic human behavior:
   ```python
   from omega_agent import HumanBehavior
   behavior = HumanBehavior()
   await behavior.simulate_reading(agent.page, duration=2.0)
   ```

### Memory Growing Too Large

```python
# Check memory stats
stats = agent.memory.get_stats()
print(f"History size: {stats['history_size']}")

# Clear memory
agent.memory.clear_memory()
```

### Import Errors

Install all dependencies:

```bash
pip install -r requirements.txt
playwright install chromium
```

For AI features:

```bash
pip install -e ".[ai]"
```

### Docker Permission Errors

The Dockerfile creates a non-root `omega` user. If you need root access:

```bash
docker-compose exec --user root agent bash
```

### Async/Await Issues

All agent methods are async. Make sure to:

1. Use `async def` for your functions
2. Use `await` before every agent method call
3. Run with `asyncio.run(main())`
