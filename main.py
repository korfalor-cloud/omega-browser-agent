"""
Omega Browser Agent - Example Usage
"""

import asyncio
from omega_agent import OmegaBrowserAgent


async def example_search():
    """Example: Search Google for something"""
    async with OmegaBrowserAgent() as agent:
        # Navigate to Google
        await agent.goto("https://www.google.com")

        # Search for something
        await agent.fill("textarea[name='q']", "AI browser automation")
        await agent.press("Enter")

        # Wait for results
        await asyncio.sleep(2)

        # Extract results
        content = await agent.extract_content("links")
        print(f"Found {content.get('total', 0)} links")

        # Click first result
        await agent.click("h3")


async def example_form_filling():
    """Example: Fill out a form"""
    async with OmegaBrowserAgent() as agent:
        # Navigate to a form page
        await agent.goto("https://example.com/contact")

        # Fill form fields
        await agent.fill("input[name='name']", "John Doe")
        await agent.fill("input[name='email']", "john@example.com")
        await agent.fill("textarea[name='message']", "Hello, this is a test message.")

        # Submit form
        await agent.click("button[type='submit']")


async def example_data_extraction():
    """Example: Extract data from a page"""
    async with OmegaBrowserAgent() as agent:
        # Navigate to a page
        await agent.goto("https://news.ycombinator.com")

        # Extract all content
        data = await agent.extract_content("all")

        # Print summary
        print(f"Title: {data.get('title')}")
        print(f"Links: {data.get('links', {}).get('total', 0)}")
        print(f"Images: {data.get('images', {}).get('count', 0)}")


async def example_task_execution():
    """Example: Execute a high-level task"""
    async with OmegaBrowserAgent() as agent:
        # Navigate to a site
        await agent.goto("https://www.reddit.com")

        # Execute a task using AI planning
        result = await agent.execute_task("Find the top post on the front page")

        print(f"Task completed: {result.get('successful', 0)}/{result.get('steps_executed', 0)} steps")


async def example_with_captcha_handling():
    """Example: Handle CAPTCHAs"""
    config = {
        "captcha_api_key": "YOUR_2CAPTCHA_API_KEY"  # Optional
    }

    async with OmegaBrowserAgent(config=config) as agent:
        # Navigate to a site with CAPTCHA
        await agent.goto("https://example.com/login")

        # The agent will automatically detect and attempt to solve CAPTCHAs
        # If automatic solving fails, it can pause for manual solving

        # Fill login form
        await agent.fill("input[name='username']", "myuser")
        await agent.fill("input[name='password']", "mypass")
        await agent.click("button[type='submit']")


async def example_learning():
    """Example: Agent learns from interactions"""
    async with OmegaBrowserAgent() as agent:
        # First attempt - agent learns the site structure
        await agent.goto("https://example.com")
        await agent.click("Some Button")

        # Check learning stats
        stats = agent.learning_engine.get_learning_stats()
        print(f"Learning stats: {stats}")

        # Next time, agent will use learned patterns
        await agent.goto("https://example.com")
        best_strategy = agent.learning_engine.get_best_strategy("click Some Button")
        print(f"Best strategy: {best_strategy}")


async def main():
    """Run examples"""
    print("Omega Browser Agent Examples")
    print("=" * 50)

    # Choose which example to run
    examples = {
        "1": ("Google Search", example_search),
        "2": ("Form Filling", example_form_filling),
        "3": ("Data Extraction", example_data_extraction),
        "4": ("Task Execution", example_task_execution),
        "5": ("CAPTCHA Handling", example_with_captcha_handling),
        "6": ("Learning", example_learning),
    }

    print("\nAvailable examples:")
    for key, (name, _) in examples.items():
        print(f"  {key}. {name}")

    choice = input("\nSelect example (1-6): ").strip()

    if choice in examples:
        name, func = examples[choice]
        print(f"\nRunning: {name}")
        print("-" * 50)
        await func()
    else:
        print("Invalid choice. Running data extraction example...")
        await example_data_extraction()


if __name__ == "__main__":
    asyncio.run(main())
