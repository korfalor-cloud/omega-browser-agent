"""
CLI Interface for Omega Browser Agent
"""

import asyncio
import argparse
import json
from typing import Optional

from .agent import OmegaBrowserAgent


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Omega Browser Agent - AI-powered browser automation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  omega-agent browse https://example.com
  omega-agent search "AI agents" --engine google
  omega-agent extract https://news.ycombinator.com --type links
  omega-agent task "Find the latest news" --url https://news.google.com
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Browse command
    browse_parser = subparsers.add_parser("browse", help="Browse a website interactively")
    browse_parser.add_argument("url", help="URL to browse")
    browse_parser.add_argument("--headless", action="store_true", help="Run in headless mode")

    # Search command
    search_parser = subparsers.add_parser("search", help="Search for something")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument("--engine", default="google", choices=["google", "bing", "duckduckgo"],
                              help="Search engine to use")
    search_parser.add_argument("--headless", action="store_true", help="Run in headless mode")

    # Extract command
    extract_parser = subparsers.add_parser("extract", help="Extract data from a page")
    extract_parser.add_argument("url", help="URL to extract from")
    extract_parser.add_argument("--type", default="all",
                               choices=["text", "links", "images", "tables", "forms", "structured", "all"],
                               help="Type of content to extract")
    extract_parser.add_argument("--output", help="Output file path (JSON)")
    extract_parser.add_argument("--headless", action="store_true", help="Run in headless mode")

    # Task command
    task_parser = subparsers.add_parser("task", help="Execute a high-level task")
    task_parser.add_argument("description", help="Task description")
    task_parser.add_argument("--url", help="Starting URL")
    task_parser.add_argument("--headless", action="store_true", help="Run in headless mode")

    args = parser.parse_args()

    if args.command:
        asyncio.run(run_command(args))
    else:
        parser.print_help()


async def run_command(args):
    """Execute the specified command"""
    if args.command == "browse":
        await browse_command(args)
    elif args.command == "search":
        await search_command(args)
    elif args.command == "extract":
        await extract_command(args)
    elif args.command == "task":
        await task_command(args)


async def browse_command(args):
    """Interactive browsing session"""
    print(f"Opening {args.url}...")

    async with OmegaBrowserAgent() as agent:
        await agent.initialize(headless=args.headless)
        await agent.goto(args.url)

        print(f"Page title: {await agent.get_page_title()}")
        print(f"URL: {await agent.get_page_url()}")
        print("\nCommands: click, fill, scroll, extract, back, forward, quit")

        while True:
            try:
                command = input("\n> ").strip()

                if not command:
                    continue

                parts = command.split(maxsplit=1)
                action = parts[0].lower()
                param = parts[1] if len(parts) > 1 else ""

                if action == "quit" or action == "exit":
                    break
                elif action == "click":
                    await agent.click(param)
                    print(f"Clicked: {param}")
                elif action == "fill":
                    if " " in param:
                        selector, text = param.split(maxsplit=1)
                        await agent.fill(selector, text)
                        print(f"Filled {selector} with: {text}")
                    else:
                        print("Usage: fill <selector> <text>")
                elif action == "scroll":
                    direction = param if param in ["up", "down", "left", "right"] else "down"
                    await agent.scroll(direction)
                    print(f"Scrolled {direction}")
                elif action == "extract":
                    content_type = param if param else "all"
                    data = await agent.extract_content(content_type)
                    print(json.dumps(data, indent=2)[:2000])
                elif action == "back":
                    await agent.page.go_back()
                    print("Navigated back")
                elif action == "forward":
                    await agent.page.go_forward()
                    print("Navigated forward")
                elif action == "title":
                    print(await agent.get_page_title())
                elif action == "url":
                    print(await agent.get_page_url())
                elif action == "screenshot":
                    path = param if param else "screenshot.png"
                    await agent.take_screenshot(path)
                    print(f"Screenshot saved to: {path}")
                else:
                    print(f"Unknown command: {action}")

            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Error: {e}")


async def search_command(args):
    """Search using a search engine"""
    print(f"Searching for: {args.query}")

    async with OmegaBrowserAgent() as agent:
        await agent.initialize(headless=args.headless)

        # Navigate to search engine
        search_urls = {
            "google": "https://www.google.com",
            "bing": "https://www.bing.com",
            "duckduckgo": "https://duckduckgo.com"
        }

        await agent.goto(search_urls[args.engine])

        # Perform search
        if args.engine == "google":
            await agent.fill("textarea[name='q']", args.query)
        elif args.engine == "bing":
            await agent.fill("input[name='q']", args.query)
        elif args.engine == "duckduckgo":
            await agent.fill("input[name='q']", args.query)

        await agent.press("Enter")
        await asyncio.sleep(2)

        # Extract results
        data = await agent.extract_content("links")

        print(f"\nFound {data.get('total', 0)} links:")
        for i, link in enumerate(data.get("internal", [])[:10], 1):
            print(f"{i}. {link.get('text', 'No text')[:60]}")
            print(f"   {link.get('href', '')}")


async def extract_command(args):
    """Extract data from a page"""
    print(f"Extracting from: {args.url}")

    async with OmegaBrowserAgent() as agent:
        await agent.initialize(headless=args.headless)
        await agent.goto(args.url)

        # Extract content
        data = await agent.extract_content(args.type)

        # Output
        if args.output:
            with open(args.output, "w") as f:
                json.dump(data, f, indent=2)
            print(f"Data saved to: {args.output}")
        else:
            print(json.dumps(data, indent=2)[:5000])


async def task_command(args):
    """Execute a high-level task"""
    print(f"Executing task: {args.description}")

    async with OmegaBrowserAgent() as agent:
        await agent.initialize(headless=args.headless)

        if args.url:
            await agent.goto(args.url)

        # Execute task
        result = await agent.execute_task(args.description)

        print(f"\nTask completed:")
        print(f"  Steps executed: {result.get('steps_executed', 0)}")
        print(f"  Successful: {result.get('successful', 0)}")

        print("\nResults:")
        for i, step_result in enumerate(result.get("results", []), 1):
            status = "✓" if step_result.get("success") else "✗"
            print(f"  {i}. {status} {step_result.get('step', {}).get('description', 'Unknown')}")

            if not step_result.get("success"):
                print(f"     Error: {step_result.get('error', 'Unknown error')}")


if __name__ == "__main__":
    main()
