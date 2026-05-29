"""
AI Engine - Complete AI-powered decision making and task execution
"""

import asyncio
import json
import re
from typing import Optional, Dict, Any, List, Tuple, Callable
from dataclasses import dataclass, field
from enum import Enum
from abc import ABC, abstractmethod


class TaskStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class TaskStep:
    """Represents a single step in a task"""
    id: str
    action: str
    params: Dict[str, Any]
    description: str
    status: TaskStatus = TaskStatus.PENDING
    priority: int = 0
    confidence: float = 0.5
    risk: float = 0.5
    dependencies: List[str] = field(default_factory=list)
    result: Any = None
    error: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 3


@dataclass
class Task:
    """Represents a complete task"""
    id: str
    description: str
    steps: List[TaskStep]
    status: TaskStatus = TaskStatus.PENDING
    goal: str = ""
    context: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PageState:
    """Represents the current state of a page"""
    url: str
    title: str
    content: str
    interactive_elements: List[Dict[str, Any]]
    headings: List[Dict[str, str]]
    links: List[Dict[str, str]]
    forms: List[Dict[str, Any]]
    accessibility_tree: Dict[str, Any]
    screenshots: List[bytes] = field(default_factory=list)
    console_logs: List[str] = field(default_factory=list)
    network_logs: List[Dict[str, Any]] = field(default_factory=list)


class AIModel(ABC):
    """Base class for AI models"""

    @abstractmethod
    async def generate(self, prompt: str, **kwargs) -> str:
        pass

    @abstractmethod
    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        pass


class OpenAIModel(AIModel):
    """OpenAI GPT model integration"""

    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str, **kwargs) -> str:
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=self.api_key)

            response = await client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                **kwargs
            )

            return response.choices[0].message.content
        except Exception as e:
            print(f"OpenAI generate error: {e}")
            return ""

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        try:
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
        except Exception as e:
            print(f"OpenAI analyze_image error: {e}")
            return ""


class AnthropicModel(AIModel):
    """Anthropic Claude model integration"""

    def __init__(self, api_key: str, model: str = "claude-3-opus-20240229"):
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str, **kwargs) -> str:
        try:
            import anthropic
            client = anthropic.AsyncAnthropic(api_key=self.api_key)

            response = await client.messages.create(
                model=self.model,
                max_tokens=kwargs.get("max_tokens", 4096),
                messages=[{"role": "user", "content": prompt}]
            )

            return response.content[0].text
        except Exception as e:
            print(f"Anthropic generate error: {e}")
            return ""

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        try:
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
        except Exception as e:
            print(f"Anthropic analyze_image error: {e}")
            return ""


class ModelManager:
    """Manage multiple AI models with fallback"""

    def __init__(self):
        self.models: Dict[str, AIModel] = {}
        self.primary_model: Optional[str] = None
        self.fallback_order: List[str] = []

    def add_model(self, name: str, model: AIModel, is_primary: bool = False):
        """Add an AI model"""
        self.models[name] = model
        if is_primary or not self.primary_model:
            self.primary_model = name
        if name not in self.fallback_order:
            self.fallback_order.append(name)

    async def generate(self, prompt: str, **kwargs) -> str:
        """Generate text with fallback"""
        for model_name in self.fallback_order:
            model = self.models.get(model_name)
            if model:
                try:
                    result = await model.generate(prompt, **kwargs)
                    if result:
                        return result
                except Exception as e:
                    print(f"Model {model_name} failed: {e}")
                    continue

        return ""

    async def analyze_image(self, image_base64: str, prompt: str) -> str:
        """Analyze image with fallback"""
        for model_name in self.fallback_order:
            model = self.models.get(model_name)
            if model:
                try:
                    result = await model.analyze_image(image_base64, prompt)
                    if result:
                        return result
                except Exception as e:
                    print(f"Model {model_name} failed: {e}")
                    continue

        return ""


class ContextManager:
    """Manage conversation and page context"""

    def __init__(self, max_history: int = 10):
        self.max_history = max_history
        self.history: List[Dict[str, Any]] = []
        self.page_context: Dict[str, Any] = {}
        self.task_context: Dict[str, Any] = {}

    def add_interaction(self, role: str, content: str, metadata: Optional[Dict] = None):
        """Add an interaction to history"""
        self.history.append({
            "role": role,
            "content": content,
            "metadata": metadata or {}
        })

        # Trim history
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]

    def update_page_context(self, page_state: PageState):
        """Update page context"""
        self.page_context = {
            "url": page_state.url,
            "title": page_state.title,
            "element_count": len(page_state.interactive_elements),
            "form_count": len(page_state.forms),
            "link_count": len(page_state.links),
        }

    def update_task_context(self, task: Task):
        """Update task context"""
        self.task_context = {
            "task_id": task.id,
            "description": task.description,
            "goal": task.goal,
            "steps_completed": sum(1 for s in task.steps if s.status == TaskStatus.COMPLETED),
            "steps_remaining": sum(1 for s in task.steps if s.status == TaskStatus.PENDING),
        }

    def get_context_summary(self) -> str:
        """Get a summary of current context"""
        return f"""
Page Context:
- URL: {self.page_context.get('url', 'Unknown')}
- Title: {self.page_context.get('title', 'Unknown')}
- Elements: {self.page_context.get('element_count', 0)}

Task Context:
- Task: {self.task_context.get('description', 'None')}
- Goal: {self.task_context.get('goal', 'None')}
- Progress: {self.task_context.get('steps_completed', 0)}/{self.task_context.get('steps_completed', 0) + self.task_context.get('steps_remaining', 0)}

Recent History:
{self._format_history()}
"""

    def _format_history(self) -> str:
        """Format recent history"""
        if not self.history:
            return "No history"

        lines = []
        for entry in self.history[-5:]:
            lines.append(f"- {entry['role']}: {entry['content'][:100]}...")

        return "\n".join(lines)


class GoalDecomposer:
    """Decompose complex goals into actionable steps"""

    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager

    async def decompose(self, goal: str, page_state: PageState) -> List[TaskStep]:
        """Decompose a goal into steps"""
        prompt = f"""
You are an AI browser automation expert. Decompose the following goal into specific, actionable steps.

Goal: {goal}

Current Page State:
- URL: {page_state.url}
- Title: {page_state.title}
- Available Elements: {json.dumps(page_state.interactive_elements[:20], indent=2)}

Create a step-by-step plan to accomplish this goal. Each step should be:
1. Specific and actionable
2. Have clear success criteria
3. Consider potential failures

Return a JSON array of steps:
[
    {{
        "id": "step_1",
        "action": "click|fill|navigate|scroll|wait|extract|type|press",
        "params": {{"selector": "...", "text": "...", "url": "..."}},
        "description": "What this step does",
        "priority": 1,
        "confidence": 0.8,
        "risk": 0.2
    }}
]
"""

        response = await self.model_manager.generate(prompt)

        try:
            steps_data = json.loads(response)
            steps = []

            for i, step in enumerate(steps_data):
                steps.append(TaskStep(
                    id=step.get("id", f"step_{i+1}"),
                    action=step.get("action", "wait"),
                    params=step.get("params", {}),
                    description=step.get("description", ""),
                    priority=step.get("priority", i),
                    confidence=step.get("confidence", 0.5),
                    risk=step.get("risk", 0.5),
                ))

            return steps
        except Exception as e:
            print(f"Goal decomposition failed: {e}")
            return [TaskStep(
                id="step_1",
                action="wait",
                params={"seconds": 1},
                description=f"Attempt to: {goal}",
                priority=0,
                confidence=0.3,
                risk=0.7,
            )]


class ConfidenceScorer:
    """Score confidence of actions"""

    def __init__(self):
        self.history: List[Tuple[str, float, bool]] = []  # (action, predicted, actual)

    def score(self, action: str, params: Dict[str, Any], page_state: PageState) -> float:
        """Score confidence for an action"""
        base_confidence = 0.5

        # Adjust based on action type
        if action == "click":
            selector = params.get("selector", "")
            if selector:
                # Check if element exists
                element_exists = any(
                    el.get("selector") == selector or
                    selector in el.get("text", "")
                    for el in page_state.interactive_elements
                )
                if element_exists:
                    base_confidence += 0.3

        elif action == "fill":
            selector = params.get("selector", "")
            if selector:
                element_exists = any(
                    el.get("selector") == selector
                    for el in page_state.interactive_elements
                )
                if element_exists:
                    base_confidence += 0.3

        elif action == "navigate":
            url = params.get("url", "")
            if url.startswith("http"):
                base_confidence += 0.4

        # Adjust based on historical success
        historical_success = self._get_historical_success(action)
        base_confidence = (base_confidence + historical_success) / 2

        return min(1.0, max(0.0, base_confidence))

    def record_outcome(self, action: str, predicted_confidence: float, success: bool):
        """Record action outcome for learning"""
        self.history.append((action, predicted_confidence, success))

    def _get_historical_success(self, action: str) -> float:
        """Get historical success rate for action"""
        relevant = [(p, s) for a, p, s in self.history if a == action]
        if not relevant:
            return 0.5

        successes = sum(1 for _, s in relevant if s)
        return successes / len(relevant)

    def get_confidence(self, action: str) -> float:
        """Get confidence for an action based on history"""
        relevant = [(p, s) for a, p, s in self.history if a == action]
        if not relevant:
            return 0.5

        # Calculate based on predicted vs actual
        correct = sum(1 for p, s in relevant if (p >= 0.5) == s)
        return correct / len(relevant)


class RiskAssessor:
    """Assess risk of actions"""

    HIGH_RISK_ACTIONS = {"delete", "submit", "purchase", "confirm", "send"}
    MEDIUM_RISK_ACTIONS = {"click", "fill", "navigate", "press"}

    def assess(self, action: str, params: Dict[str, Any], page_state: PageState) -> float:
        """Assess risk level (0-1)"""
        risk = 0.3  # Base risk

        # Action type risk
        if action in self.HIGH_RISK_ACTIONS:
            risk += 0.4
        elif action in self.MEDIUM_RISK_ACTIONS:
            risk += 0.2

        # URL risk (external sites)
        url = page_state.url
        if any(domain in url for domain in ["bank", "payment", "checkout", "login"]):
            risk += 0.3

        # Form submission risk
        if action == "submit":
            risk += 0.3

        return min(1.0, max(0.0, risk))


class ErrorRecovery:
    """Handle and recover from errors"""

    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager
        self.error_history: List[Dict[str, Any]] = []

    async def recover(self, error: Exception, step: TaskStep, page_state: PageState) -> Optional[TaskStep]:
        """Attempt to recover from an error"""
        self.error_history.append({
            "step": step.id,
            "action": step.action,
            "error": str(error),
            "params": step.params,
        })

        # Try simple recovery strategies
        recovery_step = self._try_simple_recovery(error, step)

        if recovery_step:
            return recovery_step

        # Try AI-powered recovery
        return await self._try_ai_recovery(error, step, page_state)

    def _try_simple_recovery(self, error: Exception, step: TaskStep) -> Optional[TaskStep]:
        """Try simple recovery strategies"""
        error_str = str(error).lower()

        # Element not found
        if "not found" in error_str or "no element" in error_str:
            # Try waiting and retrying
            return TaskStep(
                id=f"{step.id}_recovery",
                action="wait",
                params={"seconds": 2},
                description=f"Wait before retrying {step.description}",
                priority=step.priority,
            )

        # Timeout
        if "timeout" in error_str:
            # Try scrolling to element
            return TaskStep(
                id=f"{step.id}_recovery",
                action="scroll",
                params={"direction": "down", "amount": 3},
                description=f"Scroll to find element for {step.description}",
                priority=step.priority,
            )

        # Navigation error
        if "navigation" in error_str or "net::" in error_str:
            # Try refreshing
            return TaskStep(
                id=f"{step.id}_recovery",
                action="navigate",
                params={"url": "reload"},
                description="Refresh page",
                priority=step.priority,
            )

        return None

    async def _try_ai_recovery(
        self,
        error: Exception,
        step: TaskStep,
        page_state: PageState
    ) -> Optional[TaskStep]:
        """Try AI-powered recovery"""
        prompt = f"""
A browser automation step failed. Suggest an alternative approach.

Failed Step: {json.dumps({
    "action": step.action,
    "params": step.params,
    "description": step.description
})}

Error: {str(error)}

Current Page:
- URL: {page_state.url}
- Title: {page_state.title}
- Available Elements: {json.dumps(page_state.interactive_elements[:10], indent=2)}

Suggest an alternative step as JSON:
{{
    "action": "alternative_action",
    "params": {{"param1": "value1"}},
    "description": "What this alternative does"
}}
"""

        response = await self.model_manager.generate(prompt)

        try:
            alt_data = json.loads(response)
            return TaskStep(
                id=f"{step.id}_ai_recovery",
                action=alt_data.get("action", step.action),
                params=alt_data.get("params", step.params),
                description=alt_data.get("description", f"Alternative for {step.description}"),
                priority=step.priority,
            )
        except:
            return None


class VisualUnderstanding:
    """Understand page visually using vision AI"""

    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager

    async def analyze_screenshot(self, screenshot_base64: str, question: str) -> str:
        """Analyze a screenshot with a question"""
        prompt = f"""
Analyze this screenshot and answer the following question:

{question}

Describe what you see in detail, including:
1. Main content and layout
2. Interactive elements (buttons, inputs, links)
3. Any popups, modals, or overlays
4. Text content
5. Visual hierarchy
"""

        return await self.model_manager.analyze_image(screenshot_base64, prompt)

    async def find_element_by_description(
        self,
        screenshot_base64: str,
        description: str,
        page_state: PageState
    ) -> Optional[Dict[str, Any]]:
        """Find an element by visual description"""
        prompt = f"""
I need to find a UI element described as: "{description}"

Based on this screenshot, identify which element matches this description.

Available elements on the page:
{json.dumps(page_state.interactive_elements[:20], indent=2)}

Return the matching element as JSON:
{{
    "found": true,
    "element": {{...}},
    "confidence": 0.9,
    "reasoning": "Why this element matches"
}}

Or if not found:
{{
    "found": false,
    "suggestion": "Try looking for..."
}}
"""

        response = await self.model_manager.analyze_image(screenshot_base64, prompt)

        try:
            result = json.loads(response)
            if result.get("found"):
                return result.get("element")
        except:
            pass

        return None

    async def describe_page(self, screenshot_base64: str) -> str:
        """Get a description of the page"""
        return await self.analyze_screenshot(
            screenshot_base64,
            "Describe this web page in detail. What is it about? What can you do on it?"
        )

    async def identify_form_fields(self, screenshot_base64: str) -> List[Dict[str, Any]]:
        """Identify form fields visually"""
        prompt = """
Identify all form fields in this screenshot.

For each field, provide:
1. Field type (text, email, password, select, checkbox, etc.)
2. Label or placeholder text
3. Approximate position on screen
4. Whether it appears required

Return as JSON array:
[
    {
        "type": "text",
        "label": "Email Address",
        "position": {"x": 100, "y": 200},
        "required": true
    }
]
"""

        response = await self.model_manager.analyze_image(screenshot_base64, prompt)

        try:
            return json.loads(response)
        except:
            return []


class SuccessPredictor:
    """Predict success of actions"""

    def __init__(self):
        self.patterns: Dict[str, List[Tuple[Dict, bool]]] = {}

    def predict(self, action: str, params: Dict[str, Any], page_state: PageState) -> float:
        """Predict success probability"""
        # Check historical patterns
        key = f"{action}:{json.dumps(params, sort_keys=True)}"

        if key in self.patterns:
            outcomes = self.patterns[key]
            if outcomes:
                successes = sum(1 for _, success in outcomes if success)
                return successes / len(outcomes)

        # Default prediction based on action type
        base_predictions = {
            "click": 0.7,
            "fill": 0.8,
            "navigate": 0.9,
            "scroll": 0.95,
            "wait": 0.99,
            "extract": 0.85,
            "type": 0.8,
            "press": 0.9,
        }

        return base_predictions.get(action, 0.5)

    def record_outcome(self, action: str, params: Dict[str, Any], success: bool):
        """Record action outcome"""
        key = f"{action}:{json.dumps(params, sort_keys=True)}"

        if key not in self.patterns:
            self.patterns[key] = []

        self.patterns[key].append((params, success))


class TaskDelegator:
    """Delegate tasks to sub-agents"""

    def __init__(self):
        self.sub_agents: Dict[str, Any] = {}

    async def delegate(self, task: TaskStep, context: Dict[str, Any]) -> Any:
        """Delegate a task to a sub-agent"""
        # This would spawn a sub-agent for complex tasks
        # For now, return None to indicate main agent should handle it
        return None


class ProgressTracker:
    """Track task progress"""

    def __init__(self):
        self.tasks: Dict[str, Task] = {}
        self.start_times: Dict[str, float] = {}
        self.end_times: Dict[str, float] = {}

    def start_task(self, task: Task):
        """Start tracking a task"""
        import time
        self.tasks[task.id] = task
        self.start_times[task.id] = time.time()
        task.status = TaskStatus.IN_PROGRESS

    def complete_task(self, task_id: str):
        """Mark task as completed"""
        import time
        if task_id in self.tasks:
            self.tasks[task_id].status = TaskStatus.COMPLETED
            self.end_times[task_id] = time.time()

    def fail_task(self, task_id: str, error: str):
        """Mark task as failed"""
        import time
        if task_id in self.tasks:
            self.tasks[task_id].status = TaskStatus.FAILED
            self.end_times[task_id] = time.time()

    def get_progress(self, task_id: str) -> Dict[str, Any]:
        """Get task progress"""
        if task_id not in self.tasks:
            return {}

        task = self.tasks[task_id]
        completed = sum(1 for s in task.steps if s.status == TaskStatus.COMPLETED)
        total = len(task.steps)

        return {
            "task_id": task_id,
            "status": task.status.value,
            "completed": completed,
            "total": total,
            "progress": completed / total if total > 0 else 0,
            "elapsed_time": self._get_elapsed_time(task_id),
        }

    def _get_elapsed_time(self, task_id: str) -> float:
        """Get elapsed time for task"""
        import time
        if task_id not in self.start_times:
            return 0

        end = self.end_times.get(task_id, time.time())
        return end - self.start_times[task_id]


class ChainOfThought:
    """Chain-of-thought reasoning"""

    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager

    async def reason(self, problem: str, context: Dict[str, Any]) -> str:
        """Perform chain-of-thought reasoning"""
        prompt = f"""
Think step-by-step to solve this problem.

Problem: {problem}

Context:
{json.dumps(context, indent=2)}

Let's think through this step by step:

1. First, understand what we're trying to accomplish
2. Consider the current state
3. Identify possible approaches
4. Evaluate each approach
5. Choose the best solution
6. Plan the implementation

Provide your reasoning and conclusion.
"""

        return await self.model_manager.generate(prompt)

    async def plan_actions(self, goal: str, page_state: PageState) -> List[Dict[str, Any]]:
        """Plan actions using chain-of-thought"""
        prompt = f"""
Goal: {goal}

Current Page:
- URL: {page_state.url}
- Title: {page_state.title}
- Elements: {json.dumps(page_state.interactive_elements[:15], indent=2)}

Think step-by-step about how to achieve this goal:

1. What needs to happen first?
2. What elements need to be interacted with?
3. What's the optimal sequence?
4. What could go wrong?

Then provide a JSON array of actions:
[
    {{"action": "...", "params": {{...}}, "reasoning": "why this step"}}
]
"""

        response = await self.model_manager.generate(prompt)

        try:
            # Extract JSON from response
            json_match = re.search(r'\[.*\]', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except:
            pass

        return []


class FewShotLearner:
    """Learn from few examples"""

    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager
        self.examples: List[Dict[str, Any]] = []

    def add_example(self, input_data: Dict[str, Any], output_data: Dict[str, Any]):
        """Add a training example"""
        self.examples.append({
            "input": input_data,
            "output": output_data
        })

    async def predict(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Predict based on few examples"""
        if not self.examples:
            return {}

        # Format examples
        examples_text = ""
        for i, ex in enumerate(self.examples[-5:], 1):
            examples_text += f"""
Example {i}:
Input: {json.dumps(ex['input'])}
Output: {json.dumps(ex['output'])}
"""

        prompt = f"""
Based on these examples, predict the output for the given input.

{examples_text}

New Input:
{json.dumps(input_data)}

Provide the predicted output as JSON.
"""

        response = await self.model_manager.generate(prompt)

        try:
            return json.loads(response)
        except:
            return {}


class MultiAgentCoordinator:
    """Coordinate multiple agents"""

    def __init__(self):
        self.agents: Dict[str, Any] = {}
        self.tasks: Dict[str, Task] = {}

    def register_agent(self, name: str, agent: Any):
        """Register an agent"""
        self.agents[name] = agent

    async def coordinate(self, task: Task) -> Dict[str, Any]:
        """Coordinate agents to complete a task"""
        results = {}

        # Simple coordination - assign steps to agents
        for step in task.steps:
            # Find best agent for this step
            agent_name = self._find_best_agent(step)

            if agent_name and agent_name in self.agents:
                agent = self.agents[agent_name]
                result = await self._execute_step(agent, step)
                results[step.id] = result

        return results

    def _find_best_agent(self, step: TaskStep) -> Optional[str]:
        """Find the best agent for a step"""
        # Simple matching based on action type
        action_to_agent = {
            "click": "interaction",
            "fill": "interaction",
            "navigate": "navigation",
            "extract": "extraction",
            "analyze": "analysis",
        }

        return action_to_agent.get(step.action, "default")

    async def _execute_step(self, agent: Any, step: TaskStep) -> Any:
        """Execute a step with an agent"""
        # This would call the agent's execute method
        return None


class AIEngine:
    """
    Complete AI engine with all features
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

        # Initialize model manager
        self.model_manager = ModelManager()

        # Add configured models
        if self.config.get("openai_api_key"):
            self.model_manager.add_model(
                "openai",
                OpenAIModel(self.config["openai_api_key"], self.config.get("openai_model", "gpt-4")),
                is_primary=True
            )

        if self.config.get("anthropic_api_key"):
            self.model_manager.add_model(
                "anthropic",
                AnthropicModel(self.config["anthropic_api_key"], self.config.get("anthropic_model", "claude-3-opus-20240229"))
            )

        # Initialize components
        self.context_manager = ContextManager()
        self.goal_decomposer = GoalDecomposer(self.model_manager)
        self.confidence_scorer = ConfidenceScorer()
        self.risk_assessor = RiskAssessor()
        self.error_recovery = ErrorRecovery(self.model_manager)
        self.visual_understanding = VisualUnderstanding(self.model_manager)
        self.success_predictor = SuccessPredictor()
        self.task_delegator = TaskDelegator()
        self.progress_tracker = ProgressTracker()
        self.chain_of_thought = ChainOfThought(self.model_manager)
        self.few_shot_learner = FewShotLearner(self.model_manager)
        self.multi_agent_coordinator = MultiAgentCoordinator()

    async def create_plan(self, goal: str, page_state: PageState) -> Task:
        """Create a plan to achieve a goal"""
        import time

        # Decompose goal into steps
        steps = await self.goal_decomposer.decompose(goal, page_state)

        # Score confidence and risk for each step
        for step in steps:
            step.confidence = self.confidence_scorer.score(step.action, step.params, page_state)
            step.risk = self.risk_assessor.assess(step.action, step.params, page_state)

        # Create task
        task = Task(
            id=f"task_{int(time.time())}",
            description=goal,
            steps=steps,
            goal=goal,
            context={
                "url": page_state.url,
                "title": page_state.title,
            }
        )

        return task

    async def execute_step(
        self,
        step: TaskStep,
        page_state: PageState,
        executor: Callable
    ) -> Tuple[bool, Any]:
        """Execute a single step"""
        # Predict success
        success_prob = self.success_predictor.predict(step.action, step.params, page_state)

        # Check confidence threshold
        min_confidence = self.config.get("min_confidence", 0.3)
        if step.confidence < min_confidence:
            return False, f"Confidence too low: {step.confidence}"

        # Check risk threshold
        max_risk = self.config.get("max_risk", 0.8)
        if step.risk > max_risk:
            return False, f"Risk too high: {step.risk}"

        # Execute
        try:
            result = await executor(step.action, step.params)
            self.success_predictor.record_outcome(step.action, step.params, True)
            self.confidence_scorer.record_outcome(step.action, step.confidence, True)
            return True, result
        except Exception as e:
            self.success_predictor.record_outcome(step.action, step.params, False)
            self.confidence_scorer.record_outcome(step.action, step.confidence, False)

            # Try error recovery
            recovery_step = await self.error_recovery.recover(e, step, page_state)
            if recovery_step:
                try:
                    result = await executor(recovery_step.action, recovery_step.params)
                    return True, result
                except:
                    pass

            return False, str(e)

    async def analyze_page_visually(self, screenshot_base64: str, question: str) -> str:
        """Analyze page visually"""
        return await self.visual_understanding.analyze_screenshot(screenshot_base64, question)

    async def reason_about_situation(self, problem: str, context: Dict[str, Any]) -> str:
        """Use chain-of-thought reasoning"""
        return await self.chain_of_thought.reason(problem, context)

    def get_progress(self, task_id: str) -> Dict[str, Any]:
        """Get task progress"""
        return self.progress_tracker.get_progress(task_id)

    def add_learning_example(self, input_data: Dict[str, Any], output_data: Dict[str, Any]):
        """Add a learning example"""
        self.few_shot_learner.add_example(input_data, output_data)
