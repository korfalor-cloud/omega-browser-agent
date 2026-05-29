"""
Real AI Integration Tests - Using actual API credentials
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


async def test_anthropic_real():
    """Test real Anthropic API integration"""
    from omega_agent.ai_real import AnthropicClient

    print("\n=== Testing Real Anthropic API ===")

    client = AnthropicClient(
        api_key="tp-s2hri6ka3jdfh1nboyjiwo6xffxrjmtcgo5we7e52xlrmwb4",
        model="mimo-v2.5-pro"
    )

    # Override base URL
    client.BASE_URL = "https://token-plan-sgp.xiaomimimo.com/anthropic/v1"
    client.headers = {
        "x-api-key": client.api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {client.api_key}"
    }

    # Test basic chat
    print("Testing basic chat...")
    try:
        response = await client.chat("Hello, what is 2+2? Reply with just the number.")
        print(f"✓ Chat response: {response[:100]}")
        assert len(response) > 0
    except Exception as e:
        print(f"✗ Chat failed: {e}")
        return False

    # Test with system prompt
    print("Testing with system prompt...")
    try:
        response = await client.chat(
            "What is the capital of France?",
            system="You are a helpful geography assistant. Be concise."
        )
        print(f"✓ System prompt response: {response[:100]}")
        assert len(response) > 0
    except Exception as e:
        print(f"✗ System prompt failed: {e}")
        return False

    print("✓ Real Anthropic API tests passed!")
    return True


async def test_real_ai_engine():
    """Test real AI engine"""
    from omega_agent.ai_real import RealAIEngine

    print("\n=== Testing Real AI Engine ===")

    config = {
        "anthropic_key": "tp-s2hri6ka3jdfh1nboyjiwo6xffxrjmtcgo5we7e52xlrmwb4",
        "anthropic_model": "mimo-v2.5-pro"
    }

    engine = RealAIEngine(config)

    # Override Anthropic client base URL
    if engine.anthropic:
        engine.anthropic.BASE_URL = "https://token-plan-sgp.xiaomimimo.com/anthropic/v1"
        engine.anthropic.headers = {
            "x-api-key": engine.anthropic.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {engine.anthropic.api_key}"
        }

    # Test generate
    print("Testing generate...")
    try:
        response = await engine.generate("What is Python? Reply in one sentence.")
        print(f"✓ Generate: {response[:100]}")
        assert len(response) > 0
    except Exception as e:
        print(f"✗ Generate failed: {e}")
        return False

    # Test plan actions
    print("Testing plan actions...")
    try:
        page_state = {
            "url": "https://google.com",
            "title": "Google",
            "elements": [
                {"type": "input", "name": "q", "placeholder": "Search"},
                {"type": "button", "text": "Google Search"}
            ]
        }
        plan = await engine.plan_actions("Search for AI agents", page_state)
        print(f"✓ Plan actions: {len(plan)} steps planned")
        assert isinstance(plan, list)
    except Exception as e:
        print(f"✗ Plan actions failed: {e}")
        return False

    # Test analyze error
    print("Testing error analysis...")
    try:
        analysis = await engine.analyze_error(
            "Element not found: button#submit",
            {"url": "https://example.com", "action": "click"}
        )
        print(f"✓ Error analysis: {analysis[:100]}")
        assert len(analysis) > 0
    except Exception as e:
        print(f"✗ Error analysis failed: {e}")
        return False

    # Test generate code
    print("Testing code generation...")
    try:
        code = await engine.generate_code("A function that calculates fibonacci numbers", "python")
        print(f"✓ Code generation: {code[:100]}")
        assert len(code) > 0
    except Exception as e:
        print(f"✗ Code generation failed: {e}")
        return False

    print("✓ Real AI Engine tests passed!")
    return True


async def test_ai_planning():
    """Test AI-powered task planning"""
    from omega_agent.ai_real import RealAIEngine

    print("\n=== Testing AI Planning ===")

    config = {
        "anthropic_key": "tp-s2hri6ka3jdfh1nboyjiwo6xffxrjmtcgo5we7e52xlrmwb4",
        "anthropic_model": "mimo-v2.5-pro"
    }

    engine = RealAIEngine(config)

    if engine.anthropic:
        engine.anthropic.BASE_URL = "https://token-plan-sgp.xiaomimimo.com/anthropic/v1"
        engine.anthropic.headers = {
            "x-api-key": engine.anthropic.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {engine.anthropic.api_key}"
        }

    # Test complex planning
    print("Testing complex task planning...")
    try:
        page_state = {
            "url": "https://amazon.com",
            "title": "Amazon.com",
            "elements": [
                {"type": "input", "id": "twotabsearchtextbox", "placeholder": "Search Amazon"},
                {"type": "button", "text": "Go"},
                {"type": "link", "text": "Today's Deals"},
                {"type": "link", "text": "Customer Service"}
            ]
        }

        plan = await engine.plan_actions(
            "Search for a wireless mouse, filter by 4+ stars, and add the first result to cart",
            page_state
        )

        print(f"✓ Complex plan: {len(plan)} steps")
        for i, step in enumerate(plan[:5]):
            print(f"  Step {i+1}: {step.get('action', 'unknown')} - {step.get('description', '')[:50]}")

    except Exception as e:
        print(f"✗ Complex planning failed: {e}")
        return False

    print("✓ AI Planning tests passed!")
    return True


async def test_decision_making():
    """Test AI decision making"""
    from omega_agent.ai_real import RealAIEngine

    print("\n=== Testing AI Decision Making ===")

    config = {
        "anthropic_key": "tp-s2hri6ka3jdfh1nboyjiwo6xffxrjmtcgo5we7e52xlrmwb4",
        "anthropic_model": "mimo-v2.5-pro"
    }

    engine = RealAIEngine(config)

    if engine.anthropic:
        engine.anthropic.BASE_URL = "https://token-plan-sgp.xiaomimimo.com/anthropic/v1"
        engine.anthropic.headers = {
            "x-api-key": engine.anthropic.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {engine.anthropic.api_key}"
        }

    # Test error recovery suggestion
    print("Testing error recovery...")
    try:
        recovery = await engine.analyze_error(
            "Timeout waiting for selector: #login-button",
            {
                "url": "https://example.com/login",
                "action": "click",
                "selector": "#login-button",
                "page_elements": ["input#username", "input#password", "button#submit"]
            }
        )
        print(f"✓ Recovery suggestion: {recovery[:150]}")

    except Exception as e:
        print(f"✗ Error recovery failed: {e}")
        return False

    print("✓ Decision making tests passed!")
    return True


async def main():
    """Run all real AI tests"""
    print("=" * 60)
    print("REAL AI INTEGRATION TESTS")
    print("=" * 60)

    results = []

    # Run tests
    results.append(("Anthropic API", await test_anthropic_real()))
    results.append(("AI Engine", await test_real_ai_engine()))
    results.append(("AI Planning", await test_ai_planning()))
    results.append(("Decision Making", await test_decision_making()))

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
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
