"""
Decision Engine - AI-powered task planning and execution
"""

import json
from typing import Dict, Any, List, Optional
from dataclasses import dataclass


@dataclass
class PlanStep:
    """Represents a single step in a plan"""
    action: str
    params: Dict[str, Any]
    description: str
    priority: int = 0


@dataclass
class Plan:
    """Represents a complete execution plan"""
    task: str
    steps: List[PlanStep]
    reasoning: str


class DecisionEngine:
    """
    AI-powered decision engine for planning browser interactions.
    Uses AI models to understand tasks and create execution plans.
    """

    def __init__(self, model: str = "gpt-4"):
        self.model = model
        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        return """You are an AI browser automation expert. Your job is to analyze web pages and create step-by-step plans to accomplish tasks.

When given a task and page state, you should:
1. Analyze the current page structure
2. Identify relevant elements
3. Create a sequence of actions to accomplish the task
4. Handle potential issues (CAPTCHAs, dynamic content, etc.)

Available actions:
- navigate: Go to a URL
- click: Click an element (by selector, text, or description)
- fill: Fill an input field
- type: Type text
- press: Press a keyboard key
- scroll: Scroll the page
- wait: Wait for a specified time
- extract: Extract content from the page

Always respond with a JSON plan in this format:
{
    "reasoning": "Brief explanation of your approach",
    "steps": [
        {
            "action": "action_name",
            "params": {"param1": "value1"},
            "description": "What this step does",
            "priority": 1
        }
    ]
}

Be specific with selectors when possible. Use human-readable descriptions for elements.
Consider timing and loading states. Add wait steps when needed.
"""

    async def create_plan(self, task: str, page_state: Dict[str, Any]) -> Plan:
        """Create an execution plan for a task"""
        # In a real implementation, this would call an AI model
        # For now, we'll use a simple rule-based approach

        prompt = f"""
Task: {task}

Current Page State:
- URL: {page_state.get('url', 'Unknown')}
- Title: {page_state.get('title', 'Unknown')}
- Interactive Elements: {json.dumps(page_state.get('interactive_elements', [])[:20], indent=2)}
- Headings: {json.dumps(page_state.get('headings', []), indent=2)}

Create a plan to accomplish this task.
"""

        # Simple rule-based planning (replace with AI model call)
        plan = self._create_simple_plan(task, page_state)

        return plan

    def _create_simple_plan(self, task: str, page_state: Dict[str, Any]) -> Plan:
        """Create a simple rule-based plan"""
        task_lower = task.lower()
        steps = []

        # Search-related tasks
        if "search" in task_lower or "find" in task_lower or "look" in task_lower:
            # Find search input
            search_inputs = [
                el for el in page_state.get("interactive_elements", [])
                if el.get("type") == "input" and (
                    "search" in el.get("name", "").lower() or
                    "search" in el.get("placeholder", "").lower() or
                    "query" in el.get("name", "").lower() or
                    "q" == el.get("name", "").lower()
                )
            ]

            if search_inputs:
                # Extract search query
                query = self._extract_search_query(task)

                steps.append(PlanStep(
                    action="click",
                    params={"selector": f"input[name='{search_inputs[0].get('name', '')}']"},
                    description="Click on the search input field",
                    priority=1
                ))

                steps.append(PlanStep(
                    action="fill",
                    params={
                        "selector": f"input[name='{search_inputs[0].get('name', '')}']",
                        "text": query
                    },
                    description=f"Type '{query}' into the search field",
                    priority=2
                ))

                steps.append(PlanStep(
                    action="press",
                    params={"key": "Enter"},
                    description="Press Enter to submit the search",
                    priority=3
                ))

                steps.append(PlanStep(
                    action="wait",
                    params={"seconds": 2},
                    description="Wait for search results to load",
                    priority=4
                ))

        # Click-related tasks
        elif "click" in task_lower or "press" in task_lower or "tap" in task_lower:
            target = self._extract_click_target(task)

            steps.append(PlanStep(
                action="click",
                params={"selector": target, "description": target},
                description=f"Click on '{target}'",
                priority=1
            ))

            steps.append(PlanStep(
                action="wait",
                params={"seconds": 1},
                description="Wait for action to complete",
                priority=2
            ))

        # Navigation tasks
        elif "go to" in task_lower or "navigate" in task_lower or "open" in task_lower:
            url = self._extract_url(task)

            steps.append(PlanStep(
                action="navigate",
                params={"url": url},
                description=f"Navigate to {url}",
                priority=1
            ))

        # Form filling tasks
        elif "fill" in task_lower or "enter" in task_lower or "type" in task_lower:
            # This would need more sophisticated parsing
            steps.append(PlanStep(
                action="wait",
                params={"seconds": 1},
                description="Analyze form fields",
                priority=1
            ))

        # Default: just wait and observe
        else:
            steps.append(PlanStep(
                action="wait",
                params={"seconds": 2},
                description="Observe current page state",
                priority=1
            ))

        return Plan(
            task=task,
            steps=steps,
            reasoning=f"Simple plan for: {task}"
        )

    def _extract_search_query(self, task: str) -> str:
        """Extract search query from task description"""
        # Simple extraction - in reality, use NLP
        keywords = ["search for", "find", "look for", "search", "query"]
        query = task

        for keyword in keywords:
            if keyword in task.lower():
                query = task[task.lower().index(keyword) + len(keyword):].strip()
                break

        # Remove common words
        remove_words = ["on the page", "on this page", "here", "please", "can you"]
        for word in remove_words:
            query = query.replace(word, "").strip()

        return query

    def _extract_click_target(self, task: str) -> str:
        """Extract what to click from task description"""
        keywords = ["click on", "click the", "press", "tap on", "tap the"]
        target = task

        for keyword in keywords:
            if keyword in task.lower():
                target = task[task.lower().index(keyword) + len(keyword):].strip()
                break

        return target

    def _extract_url(self, task: str) -> str:
        """Extract URL from task description"""
        import re

        # Try to find URL in task
        url_pattern = r'https?://[^\s]+'
        urls = re.findall(url_pattern, task)

        if urls:
            return urls[0]

        # Try to construct from domain
        domain_pattern = r'[\w-]+\.[\w.]+'
        domains = re.findall(domain_pattern, task)

        if domains:
            return f"https://{domains[0]}"

        return "https://google.com"

    async def analyze_page_for_task(self, page_state: Dict[str, Any], task: str) -> Dict[str, Any]:
        """Analyze page to determine if task can be accomplished"""
        analysis = {
            "can_complete": True,
            "missing_elements": [],
            "suggestions": []
        }

        # Check if required elements exist
        task_lower = task.lower()

        if "search" in task_lower:
            has_search = any(
                "search" in el.get("name", "").lower() or
                "search" in el.get("placeholder", "").lower()
                for el in page_state.get("interactive_elements", [])
            )

            if not has_search:
                analysis["can_complete"] = False
                analysis["missing_elements"].append("search input")
                analysis["suggestions"].append("Look for a search icon or menu")

        if "login" in task_lower or "sign in" in task_lower:
            has_login = any(
                "login" in el.get("text", "").lower() or
                "sign in" in el.get("text", "").lower()
                for el in page_state.get("interactive_elements", [])
            )

            if not has_login:
                analysis["can_complete"] = False
                analysis["missing_elements"].append("login button/link")
                analysis["suggestions"].append("Look for account or user menu")

        return analysis
