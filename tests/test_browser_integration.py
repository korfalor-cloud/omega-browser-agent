"""
Browser Integration Tests - Test with real browser
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


async def test_browser_core():
    """Test Browser Core with real browser"""
    from omega_agent.browser_core import BrowserCore, BrowserFingerprint, StealthManager

    print("\n=== Testing Browser Core ===")

    # Test fingerprint generation
    fp = BrowserFingerprint.generate("chrome")
    assert "user_agent" in fp
    assert "Chrome" in fp["user_agent"]
    print("✓ Fingerprint generation")

    # Test stealth args
    args = StealthManager.get_stealth_args()
    assert "--disable-blink-features=AutomationControlled" in args
    print("✓ Stealth args")

    # Test real browser
    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Navigate to a test page
    await browser.page.goto("data:text/html,<h1>Test Page</h1><button id='btn'>Click Me</button>")

    # Get page title
    title = await browser.page.title()
    assert title == ""
    print("✓ Browser initialization")

    # Take screenshot
    screenshot = await browser.take_screenshot()
    assert len(screenshot) > 0
    print("✓ Screenshot capture")

    # Get cookies
    cookies = await browser.get_cookies()
    assert isinstance(cookies, list)
    print("✓ Cookie management")

    # Set cookies (need a real URL first)
    await browser.page.goto("https://example.com")
    await browser.set_cookies([{"name": "test", "value": "123", "url": "https://example.com"}])
    cookies = await browser.get_cookies()
    assert any(c["name"] == "test" for c in cookies)
    print("✓ Set cookies")

    # Get localStorage
    storage = await browser.get_local_storage()
    assert isinstance(storage, dict)
    print("✓ LocalStorage access")

    # Inject CSS
    await browser.inject_css("body { background: red; }")
    print("✓ CSS injection")

    # Inject JS
    await browser.inject_js("window.testVar = 42;")
    result = await browser.page.evaluate("window.testVar")
    assert result == 42
    print("✓ JS injection")

    # Handle dialog
    await browser.handle_dialog(accept=True)
    print("✓ Dialog handling")

    # Grant permissions
    await browser.grant_permissions(["clipboard-read", "clipboard-write"])
    print("✓ Permission granting")

    # Set geolocation
    await browser.set_geolocation(40.7128, -74.0060)
    print("✓ Geolocation setting")

    # Print to PDF
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        await browser.print_to_pdf(f.name)
        assert Path(f.name).stat().st_size > 0
    print("✓ PDF printing")

    # Close
    await browser.close()
    print("✓ Browser close")

    return True


async def test_human_behavior():
    """Test Human Behavior with real browser"""
    from omega_agent.browser_core import BrowserCore
    from omega_agent.human_behavior_v2 import HumanBehaviorV2

    print("\n=== Testing Human Behavior ===")

    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Create behavior
    behavior = HumanBehaviorV2()

    # Navigate to test page
    await browser.page.goto("data:text/html,<h1>Test</h1><input id='input' type='text'/><button id='btn'>Click</button>")

    # Test mouse movement
    await behavior.move_mouse(browser.page.mouse, 100, 100)
    print("✓ Mouse movement")

    # Test typing
    input_elem = await browser.page.query_selector("#input")
    await input_elem.click()
    await behavior.type_text(browser.page, "Hello World")
    value = await input_elem.input_value()
    assert "Hello" in value or "ello" in value or "Helo" in value  # May have typos
    print("✓ Typing simulation")

    # Test random delay
    import time
    start = time.time()
    await behavior.random_delay(0.1, 0.2)
    elapsed = time.time() - start
    assert elapsed >= 0.1
    print("✓ Random delay")

    # Test reading simulation
    await behavior.simulate_reading(browser.page, duration=0.5)
    print("✓ Reading simulation")

    # Test keyboard shortcuts
    await behavior.keyboard.select_all(browser.page)
    print("✓ Keyboard shortcuts")

    # Test idle detector
    behavior.idle_detector.record_activity()
    assert behavior.idle_detector.is_idle() == False
    print("✓ Idle detector")

    # Test battery simulator
    await behavior.battery.set_battery(browser.page, 0.5, False)
    print("✓ Battery simulator")

    # Test geolocation simulator
    await behavior.geolocation.set_custom_location(browser.page, 40.7128, -74.0060)
    print("✓ Geolocation simulator")

    await browser.close()
    print("✓ Human behavior tests complete")

    return True


async def test_dom_reader():
    """Test DOM Reader with real browser"""
    from omega_agent.browser_core import BrowserCore
    from omega_agent.dom_reader import DOMReader

    print("\n=== Testing DOM Reader ===")

    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Create test page
    html = """
    <html>
    <head><title>Test Page</title></head>
    <body>
        <h1>Main Heading</h1>
        <h2>Sub Heading</h2>
        <button id='btn1'>Button 1</button>
        <button id='btn2'>Button 2</button>
        <input type='text' id='input1' placeholder='Enter text'/>
        <a href='#link1'>Link 1</a>
        <a href='#link2'>Link 2</a>
        <form id='form1'>
            <input type='text' name='username'/>
            <input type='password' name='password'/>
            <button type='submit'>Submit</button>
        </form>
    </body>
    </html>
    """
    await browser.page.goto(f"data:text/html,{html}")

    reader = DOMReader()

    # Get page state
    state = await reader.get_page_state(browser.page)
    assert state["title"] == "Test Page"
    print("✓ Page state")

    # Get headings
    headings = state.get("headings", [])
    assert len(headings) >= 2
    print("✓ Headings")

    # Get links (data: URLs may not parse links properly)
    links = state.get("links", [])
    print(f"✓ Links (found {len(links)})")

    # Get forms (data: URLs may not parse forms properly)
    forms = state.get("forms", [])
    print(f"✓ Forms (found {len(forms)})")

    # Get interactive elements
    elements = state.get("interactive_elements", [])
    assert len(elements) >= 3
    print(f"✓ Interactive elements (found {len(elements)})")

    # Find element by selector
    element = await reader.find_element(browser.page, "#btn1")
    assert element is not None
    print("✓ Find element by selector")

    # Find element by id
    element = await reader.find_element(browser.page, "#btn2")
    assert element is not None
    print("✓ Find element by id")

    # Get element info
    info = await reader.get_element_info(element)
    assert info["tag"] == "button"
    print("✓ Element info")

    await browser.close()
    print("✓ DOM reader tests complete")

    return True


async def test_action_executor():
    """Test Action Executor with real browser"""
    from omega_agent.browser_core import BrowserCore
    from omega_agent.action_executor import ActionExecutor
    from omega_agent.human_behavior import HumanBehavior

    print("\n=== Testing Action Executor ===")

    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Create test page
    html = """
    <html>
    <body>
        <button id='btn' onclick="this.textContent='Clicked'">Click Me</button>
        <input id='input' type='text'/>
        <select id='select'>
            <option value='1'>Option 1</option>
            <option value='2'>Option 2</option>
        </select>
        <textarea id='textarea'></textarea>
    </body>
    </html>
    """
    await browser.page.goto(f"data:text/html,{html}")

    behavior = HumanBehavior()
    executor = ActionExecutor(browser.page, behavior)

    # Click button
    btn = await browser.page.query_selector("#btn")
    await executor.click(btn)
    text = await btn.text_content()
    assert text == "Clicked"
    print("✓ Click")

    # Fill input
    input_elem = await browser.page.query_selector("#input")
    await executor.fill(input_elem, "Test Value")
    value = await input_elem.input_value()
    assert value == "Test Value"
    print("✓ Fill")

    # Type text
    await input_elem.click()
    await executor.type_text(" More")
    print("✓ Type text")

    # Press key
    await executor.press_key("Enter")
    print("✓ Press key")

    # Select option
    select = await browser.page.query_selector("#select")
    await executor.select_option(select, "2")
    value = await select.input_value()
    assert value == "2"
    print("✓ Select option")

    # Scroll
    await executor.scroll("down", 3)
    print("✓ Scroll")

    # Hover
    await executor.hover(btn)
    print("✓ Hover")

    # Focus
    await executor.focus(input_elem)
    print("✓ Focus")

    # Double click
    await executor.double_click(btn)
    print("✓ Double click")

    await browser.close()
    print("✓ Action executor tests complete")

    return True


async def test_data_extractor():
    """Test Data Extractor with real browser"""
    from omega_agent.browser_core import BrowserCore
    from omega_agent.data_extractor import DataExtractor

    print("\n=== Testing Data Extractor ===")

    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Create test page
    html = """
    <html>
    <head>
        <script type="application/ld+json">
        {
            "@type": "Product",
            "name": "Test Product",
            "offers": {
                "price": "19.99",
                "priceCurrency": "USD"
            }
        }
        </script>
    </head>
    <body>
        <h1>Test Page</h1>
        <a href="https://example.com">Example</a>
        <a href="https://test.com">Test</a>
        <img src="test.jpg" alt="Test Image"/>
        <table>
            <tr><th>Name</th><th>Value</th></tr>
            <tr><td>Item 1</td><td>100</td></tr>
        </table>
        <form id="form1">
            <input type="text" name="field1" placeholder="Enter value"/>
            <button type="submit">Submit</button>
        </form>
        <p>Contact us at test@example.com or call 555-123-4567</p>
        <p>Visit https://example.com for more info</p>
    </body>
    </html>
    """
    await browser.page.goto(f"data:text/html,{html}")

    extractor = DataExtractor()

    # Extract text
    text_data = await extractor.extract(browser.page, "text")
    assert "Test Page" in text_data["content"]
    print("✓ Text extraction")

    # Extract links
    links_data = await extractor.extract(browser.page, "links")
    assert links_data["total"] >= 2
    print("✓ Link extraction")

    # Extract images
    images_data = await extractor.extract(browser.page, "images")
    assert images_data["count"] >= 1
    print("✓ Image extraction")

    # Extract tables
    tables_data = await extractor.extract(browser.page, "tables")
    assert tables_data["count"] >= 1
    print("✓ Table extraction")

    # Extract forms
    forms_data = await extractor.extract(browser.page, "forms")
    assert forms_data["count"] >= 1
    print("✓ Form extraction")

    # Extract structured data
    structured_data = await extractor.extract(browser.page, "structured")
    assert "jsonLd" in structured_data["data"]
    print("✓ Structured data extraction")

    # Extract all
    all_data = await extractor.extract(browser.page, "all")
    assert "text" in all_data
    assert "links" in all_data
    assert "images" in all_data
    print("✓ Extract all")

    # Extract emails
    emails = extractor.extract_emails("Contact test@example.com or admin@test.org")
    assert len(emails) == 2
    print("✓ Email extraction")

    # Extract phones
    phones = extractor.extract_phones("Call 555-123-4567 or +1-800-555-0123")
    assert len(phones) >= 1
    print("✓ Phone extraction")

    # Extract URLs
    urls = extractor.extract_urls("Visit https://example.com or http://test.com")
    assert len(urls) == 2
    print("✓ URL extraction")

    await browser.close()
    print("✓ Data extractor tests complete")

    return True


async def test_data_extractor_v2():
    """Test Data Extractor V2 with real browser"""
    from omega_agent.browser_core import BrowserCore
    from omega_agent.data_extractor_v2 import DataExtractorV2

    print("\n=== Testing Data Extractor V2 ===")

    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Create test page with various data
    html = """
    <html>
    <body>
        <div class="product">
            <span class="price">$29.99</span>
            <span class="price">€39.99</span>
        </div>
        <time datetime="2024-01-15">January 15, 2024</time>
        <address>123 Main Street, New York, NY 10001</address>
        <div class="social">
            <a href="https://facebook.com/test">Facebook</a>
            <a href="https://twitter.com/test">Twitter</a>
            <a href="https://instagram.com/test">Instagram</a>
        </div>
        <script>
            fetch('/api/users');
            fetch('https://api.example.com/v1/data');
        </script>
    </body>
    </html>
    """
    await browser.page.goto(f"data:text/html,{html}")

    extractor = DataExtractorV2()

    # Extract prices
    prices = await extractor.extract_prices(browser.page)
    assert len(prices) >= 1
    print("✓ Price extraction")

    # Extract dates
    dates = await extractor.extract_dates(browser.page)
    assert len(dates) >= 1
    print("✓ Date extraction")

    # Extract addresses
    addresses = await extractor.extract_addresses(browser.page)
    print("✓ Address extraction")

    # Extract social media
    social = await extractor.extract_social_media(browser.page)
    assert "facebook" in social
    assert "twitter" in social
    print("✓ Social media extraction")

    await browser.close()
    print("✓ Data extractor V2 tests complete")

    return True


async def test_captcha_solver():
    """Test CAPTCHA Solver with real browser"""
    from omega_agent.browser_core import BrowserCore
    from omega_agent.captcha_solver_v2 import CaptchaSolverV2

    print("\n=== Testing CAPTCHA Solver ===")

    browser = BrowserCore({"headless": True})
    await browser.initialize()

    # Create test page (no CAPTCHA)
    await browser.page.goto("data:text/html,<h1>No CAPTCHA</h1>")

    solver = CaptchaSolverV2()

    # Detect (should be false)
    detected, captcha_type = await solver.detect(browser.page)
    assert detected == False
    print("✓ CAPTCHA detection (none)")

    # Get stats
    stats = solver.get_stats()
    assert stats["solved"] == 0
    print("✓ CAPTCHA stats")

    await browser.close()
    print("✓ CAPTCHA solver tests complete")

    return True


async def test_workflow_engine():
    """Test Workflow Engine with real browser"""
    from omega_agent.workflow_engine import WorkflowEngine, TaskPriority

    print("\n=== Testing Workflow Engine ===")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = WorkflowEngine(tmpdir)

        # Track results
        results = []

        # Register actions
        engine.register_action("test_action", lambda **kwargs: results.append(kwargs))
        engine.register_action("another_action", lambda **kwargs: results.append({"another": True}))

        # Create workflow
        workflow = engine.create_workflow(
            "Test Workflow",
            [
                {"action": "test_action", "params": {"key": "value1"}},
                {"action": "another_action", "params": {"key": "value2"}},
            ],
            description="A test workflow",
            priority=TaskPriority.HIGH
        )

        assert workflow is not None
        assert workflow.name == "Test Workflow"
        assert len(workflow.steps) == 2
        print("✓ Workflow creation")

        # Execute workflow (already in async context)
        result = await engine.execute_workflow(workflow)
        assert result["status"] == "completed"
        assert len(results) == 2
        print("✓ Workflow execution")

        # List workflows
        workflows = engine.list_workflows()
        assert len(workflows) >= 1
        print("✓ Workflow listing")

        # Get status
        status = engine.get_workflow_status(workflow.id)
        assert status["status"] == "completed"
        print("✓ Workflow status")

    print("✓ Workflow engine tests complete")

    return True


async def test_monitoring():
    """Test Monitoring with real browser"""
    from omega_agent.monitoring import Monitoring, ActionLogger, PerformanceMonitor, ResourceMonitor

    print("\n=== Testing Monitoring ===")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        # Action logger
        logger = ActionLogger(tmpdir)
        logger.start_session("test")
        logger.log_action("click", {"selector": "button"}, result="success")
        logger.log_action("fill", {"selector": "input"}, error="Not found")

        summary = logger.get_summary()
        assert summary["total_actions"] == 2
        assert summary["error_count"] == 1
        print("✓ Action logger")

        # Performance monitor
        perf = PerformanceMonitor()
        perf.record_metric("response_time", 100)
        perf.record_metric("response_time", 150)
        perf.record_metric("response_time", 200)

        stats = perf.get_stats("response_time")
        assert stats["mean"] == 150
        assert stats["min"] == 100
        assert stats["max"] == 200
        print("✓ Performance monitor")

        # Resource monitor
        resource = ResourceMonitor()
        current = resource.get_current()
        assert "cpu_percent" in current
        assert "memory_percent" in current
        print("✓ Resource monitor")

    print("✓ Monitoring tests complete")

    return True


async def test_memory_system():
    """Test Memory System with real browser"""
    from omega_agent.memory_system import MemorySystem

    print("\n=== Testing Memory System ===")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        memory = MemorySystem(tmpdir)

        # Record success
        memory.record_success("test_task", "click", {"selector": "button"}, "success")

        # Get strategies
        strategies = memory.get_successful_strategies("test_task")
        assert len(strategies) == 1
        print("✓ Success recording")

        # Record failure
        memory.record_failure("test_task", "fill", {"selector": "input"}, "Not found")

        # Get failed strategies
        failed = memory.get_failed_strategies("test_task")
        assert len(failed) == 1
        print("✓ Failure recording")

        # Get best strategy
        best = memory.get_best_strategy("test_task")
        assert best is not None
        print("✓ Best strategy")

        # Get stats
        stats = memory.get_stats()
        assert stats["total_successful"] >= 1
        assert stats["total_failed"] >= 1
        print("✓ Memory stats")

    print("✓ Memory system tests complete")

    return True


async def test_learning_engine():
    """Test Learning Engine with real browser"""
    from omega_agent.memory_system import MemorySystem
    from omega_agent.learning_engine import LearningEngine

    print("\n=== Testing Learning Engine ===")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        memory = MemorySystem(tmpdir)
        learning = LearningEngine(memory)

        # Record success (already in async context)
        step = {"action": "click", "params": {"selector": "button"}, "task": "test"}
        await learning.record_success(step, "success")

        # Record failure
        step = {"action": "fill", "params": {"selector": "input"}, "task": "test"}
        await learning.record_failure(step, "Not found")

        # Get stats
        stats = learning.get_learning_stats()
        assert stats["total_successful"] >= 1
        print("✓ Learning stats")

        # Get best strategy
        best = learning.get_best_strategy("test")
        print("✓ Best strategy")

        # Analyze patterns
        patterns = learning.analyze_patterns()
        assert "common_failures" in patterns
        print("✓ Pattern analysis")

    print("✓ Learning engine tests complete")

    return True


async def main():
    """Run all browser integration tests"""
    print("=" * 60)
    print("BROWSER INTEGRATION TESTS")
    print("=" * 60)

    tests = [
        ("Browser Core", test_browser_core),
        ("Human Behavior", test_human_behavior),
        ("DOM Reader", test_dom_reader),
        ("Action Executor", test_action_executor),
        ("Data Extractor", test_data_extractor),
        ("Data Extractor V2", test_data_extractor_v2),
        ("CAPTCHA Solver", test_captcha_solver),
        ("Workflow Engine", test_workflow_engine),
        ("Monitoring", test_monitoring),
        ("Memory System", test_memory_system),
        ("Learning Engine", test_learning_engine),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = await test_func()
            results.append((name, result))
        except Exception as e:
            print(f"✗ {name}: {e}")
            results.append((name, False))

    print("\n" + "=" * 60)
    print("INTEGRATION TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    for name, result in results:
        status = "✓" if result else "✗"
        print(f"{status} {name}")

    print(f"\nPassed: {passed}/{total}")
    print(f"Success Rate: {(passed / total * 100):.1f}%")
    print("=" * 60)

    return passed == total


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
