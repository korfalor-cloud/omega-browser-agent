"""
Test Omega Browser Agent Installation
"""

import asyncio
import sys


async def test_imports():
    """Test that all modules can be imported"""
    print("Testing imports...")

    try:
        from omega_agent import OmegaBrowserAgent
        print("✓ OmegaBrowserAgent imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import OmegaBrowserAgent: {e}")
        return False

    try:
        from omega_agent import DOMReader
        print("✓ DOMReader imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import DOMReader: {e}")
        return False

    try:
        from omega_agent import ActionExecutor
        print("✓ ActionExecutor imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import ActionExecutor: {e}")
        return False

    try:
        from omega_agent import DecisionEngine
        print("✓ DecisionEngine imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import DecisionEngine: {e}")
        return False

    try:
        from omega_agent import MemorySystem
        print("✓ MemorySystem imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import MemorySystem: {e}")
        return False

    try:
        from omega_agent import CaptchaSolver
        print("✓ CaptchaSolver imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import CaptchaSolver: {e}")
        return False

    try:
        from omega_agent import HumanBehavior
        print("✓ HumanBehavior imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import HumanBehavior: {e}")
        return False

    try:
        from omega_agent import DataExtractor
        print("✓ DataExtractor imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import DataExtractor: {e}")
        return False

    try:
        from omega_agent import LearningEngine
        print("✓ LearningEngine imported successfully")
    except ImportError as e:
        print(f"✗ Failed to import LearningEngine: {e}")
        return False

    return True


async def test_agent_initialization():
    """Test that the agent can be initialized"""
    print("\nTesting agent initialization...")

    try:
        from omega_agent import OmegaBrowserAgent

        agent = OmegaBrowserAgent()
        print("✓ Agent created successfully")

        # Note: We don't actually initialize the browser in this test
        # as it requires Playwright to be installed
        print("✓ Agent initialization test passed (browser not started)")

        return True

    except Exception as e:
        print(f"✗ Agent initialization failed: {e}")
        return False


async def test_memory_system():
    """Test memory system"""
    print("\nTesting memory system...")

    try:
        from omega_agent import MemorySystem

        memory = MemorySystem()

        # Test recording
        memory.record_success(
            task="test task",
            action="click",
            params={"selector": "button"},
            result="success"
        )

        # Test retrieval
        strategies = memory.get_successful_strategies("test task")
        assert len(strategies) > 0, "No strategies recorded"

        print("✓ Memory system working correctly")

        # Cleanup
        memory.clear_memory()

        return True

    except Exception as e:
        print(f"✗ Memory system test failed: {e}")
        return False


async def main():
    """Run all tests"""
    print("=" * 50)
    print("Omega Browser Agent - Installation Test")
    print("=" * 50)

    results = []

    # Run tests
    results.append(await test_imports())
    results.append(await test_agent_initialization())
    results.append(await test_memory_system())

    # Summary
    print("\n" + "=" * 50)
    print("Test Summary")
    print("=" * 50)

    passed = sum(results)
    total = len(results)

    print(f"Passed: {passed}/{total}")

    if all(results):
        print("\n✓ All tests passed! Installation is correct.")
        print("\nNext steps:")
        print("1. Install Playwright: playwright install chromium")
        print("2. Run an example: python main.py")
        return 0
    else:
        print("\n✗ Some tests failed. Please check the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
