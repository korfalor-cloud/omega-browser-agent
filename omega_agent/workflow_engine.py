"""
Workflow Engine - Complete workflow automation with scheduling, conditions, loops
"""

import asyncio
import json
import time
import uuid
from typing import Optional, Dict, Any, List, Callable, Awaitable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from datetime import datetime, timedelta
import heapq


class WorkflowStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(Enum):
    LOW = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class WorkflowStep:
    """Represents a single workflow step"""
    id: str
    action: str
    params: Dict[str, Any] = field(default_factory=dict)
    condition: Optional[str] = None
    loop_condition: Optional[str] = None
    loop_max: int = 100
    timeout: Optional[int] = None
    retry_count: int = 0
    max_retries: int = 3
    on_success: Optional[str] = None
    on_failure: Optional[str] = None
    on_timeout: Optional[str] = None
    status: WorkflowStatus = WorkflowStatus.PENDING
    result: Any = None
    error: Optional[str] = None


@dataclass
class Workflow:
    """Represents a complete workflow"""
    id: str
    name: str
    description: str = ""
    steps: List[WorkflowStep] = field(default_factory=list)
    variables: Dict[str, Any] = field(default_factory=dict)
    status: WorkflowStatus = WorkflowStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    timeout: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    triggers: List[Dict[str, Any]] = field(default_factory=list)
    callbacks: List[Callable] = field(default_factory=list)


class ConditionalEngine:
    """Evaluate conditions for workflow branching"""

    def __init__(self):
        self.operators = {
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
            ">": lambda a, b: a > b,
            "<": lambda a, b: a < b,
            ">=": lambda a, b: a >= b,
            "<=": lambda a, b: a <= b,
            "contains": lambda a, b: b in str(a),
            "not_contains": lambda a, b: b not in str(a),
            "starts_with": lambda a, b: str(a).startswith(b),
            "ends_with": lambda a, b: str(a).endswith(b),
            "matches": lambda a, b: bool(__import__('re').match(b, str(a))),
            "in": lambda a, b: a in b,
            "not_in": lambda a, b: a not in b,
            "is_empty": lambda a, _: not a,
            "is_not_empty": lambda a, _: bool(a),
        }

    def evaluate(self, condition: str, context: Dict[str, Any]) -> bool:
        """Evaluate a condition expression"""
        try:
            # Parse condition: "variable operator value"
            parts = condition.split(maxsplit=2)
            if len(parts) < 3:
                return bool(self._resolve_variable(parts[0], context))

            var_name, operator, value = parts

            # Resolve variable
            var_value = self._resolve_variable(var_name, context)

            # Resolve value
            resolved_value = self._resolve_value(value, context)

            # Evaluate
            if operator in self.operators:
                return self.operators[operator](var_value, resolved_value)

            return False
        except Exception as e:
            print(f"Condition evaluation error: {e}")
            return False

    def _resolve_variable(self, name: str, context: Dict[str, Any]) -> Any:
        """Resolve a variable name to its value"""
        # Handle nested access: obj.key.subkey
        parts = name.split(".")
        value = context

        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            else:
                return None

        return value

    def _resolve_value(self, value: str, context: Dict[str, Any]) -> Any:
        """Resolve a value (could be literal or variable)"""
        # Remove quotes
        if (value.startswith('"') and value.endswith('"')) or \
           (value.startswith("'") and value.endswith("'")):
            return value[1:-1]

        # Try as number
        try:
            return int(value)
        except ValueError:
            pass

        try:
            return float(value)
        except ValueError:
            pass

        # Try as boolean
        if value.lower() == "true":
            return True
        if value.lower() == "false":
            return False

        # Try as variable
        if value.startswith("$"):
            return self._resolve_variable(value[1:], context)

        return value


class LoopEngine:
    """Handle loop execution"""

    def __init__(self, conditional_engine: ConditionalEngine):
        self.conditional_engine = conditional_engine

    async def execute_loop(
        self,
        step: WorkflowStep,
        context: Dict[str, Any],
        executor: Callable
    ) -> List[Any]:
        """Execute a loop"""
        results = []
        iteration = 0

        while iteration < step.loop_max:
            # Check loop condition
            if step.loop_condition:
                if not self.conditional_engine.evaluate(step.loop_condition, context):
                    break

            # Execute step
            try:
                result = await executor(step.action, step.params)
                results.append(result)

                # Update context with result
                context["loop_result"] = result
                context["loop_iteration"] = iteration
            except Exception as e:
                results.append({"error": str(e)})

            iteration += 1

            # Small delay between iterations
            await asyncio.sleep(0.1)

        return results


class VariableManager:
    """Manage workflow variables"""

    def __init__(self):
        self.variables: Dict[str, Any] = {}
        self.secrets: Dict[str, str] = {}

    def set(self, name: str, value: Any):
        """Set a variable"""
        self.variables[name] = value

    def get(self, name: str, default: Any = None) -> Any:
        """Get a variable"""
        return self.variables.get(name, default)

    def set_secret(self, name: str, value: str):
        """Set a secret variable"""
        self.secrets[name] = value

    def get_secret(self, name: str) -> Optional[str]:
        """Get a secret variable"""
        return self.secrets.get(name)

    def resolve_template(self, template: str) -> str:
        """Resolve template variables like {{var_name}}"""
        import re

        def replace_var(match):
            var_name = match.group(1).strip()
            value = self.get(var_name, match.group(0))
            return str(value)

        return re.sub(r'\{\{(.+?)\}\}', replace_var, template)

    def merge(self, other: Dict[str, Any]):
        """Merge variables"""
        self.variables.update(other)

    def to_dict(self) -> Dict[str, Any]:
        """Export variables (excluding secrets)"""
        return self.variables.copy()

    def from_dict(self, data: Dict[str, Any]):
        """Import variables"""
        self.variables.update(data)


class TemplateManager:
    """Manage workflow templates"""

    def __init__(self, template_dir: str = ".omega_templates"):
        self.template_dir = Path(template_dir)
        self.template_dir.mkdir(exist_ok=True)
        self.templates: Dict[str, Dict[str, Any]] = {}

        self._load_templates()

    def _load_templates(self):
        """Load templates from disk"""
        for template_file in self.template_dir.glob("*.json"):
            try:
                with open(template_file, "r") as f:
                    template = json.load(f)
                    self.templates[template_file.stem] = template
            except Exception as e:
                print(f"Error loading template {template_file}: {e}")

    def save_template(self, name: str, workflow: Workflow):
        """Save a workflow as template"""
        template = {
            "name": workflow.name,
            "description": workflow.description,
            "steps": [
                {
                    "id": step.id,
                    "action": step.action,
                    "params": step.params,
                    "condition": step.condition,
                    "loop_condition": step.loop_condition,
                    "loop_max": step.loop_max,
                    "timeout": step.timeout,
                    "max_retries": step.max_retries,
                }
                for step in workflow.steps
            ],
            "variables": workflow.variables,
            "metadata": workflow.metadata,
        }

        template_path = self.template_dir / f"{name}.json"
        with open(template_path, "w") as f:
            json.dump(template, f, indent=2)

        self.templates[name] = template

    def load_template(self, name: str, variables: Optional[Dict[str, Any]] = None) -> Optional[Workflow]:
        """Load a template and create a workflow"""
        if name not in self.templates:
            return None

        template = self.templates[name]

        # Create workflow from template
        workflow = Workflow(
            id=str(uuid.uuid4()),
            name=template.get("name", name),
            description=template.get("description", ""),
            variables={**template.get("variables", {}), **(variables or {})},
            metadata=template.get("metadata", {}),
        )

        # Create steps
        for step_data in template.get("steps", []):
            step = WorkflowStep(
                id=step_data.get("id", str(uuid.uuid4())),
                action=step_data.get("action", ""),
                params=step_data.get("params", {}),
                condition=step_data.get("condition"),
                loop_condition=step_data.get("loop_condition"),
                loop_max=step_data.get("loop_max", 100),
                timeout=step_data.get("timeout"),
                max_retries=step_data.get("max_retries", 3),
            )
            workflow.steps.append(step)

        return workflow

    def list_templates(self) -> List[str]:
        """List available templates"""
        return list(self.templates.keys())

    def delete_template(self, name: str):
        """Delete a template"""
        template_path = self.template_dir / f"{name}.json"
        if template_path.exists():
            template_path.unlink()
        self.templates.pop(name, None)


class WorkflowQueue:
    """Priority queue for workflow execution"""

    def __init__(self, max_concurrent: int = 5):
        self.max_concurrent = max_concurrent
        self.queue: List[Tuple[int, str, Workflow]] = []
        self.running: Dict[str, Workflow] = {}
        self.completed: List[Workflow] = []
        self._counter = 0

    def enqueue(self, workflow: Workflow):
        """Add workflow to queue"""
        # Use negative priority for max-heap behavior
        priority = -workflow.priority.value
        heapq.heappush(self.queue, (priority, self._counter, workflow))
        self._counter += 1

    def dequeue(self) -> Optional[Workflow]:
        """Get next workflow from queue"""
        if not self.queue or len(self.running) >= self.max_concurrent:
            return None

        _, _, workflow = heapq.heappop(self.queue)
        self.running[workflow.id] = workflow
        return workflow

    def complete(self, workflow_id: str):
        """Mark workflow as completed"""
        if workflow_id in self.running:
            workflow = self.running.pop(workflow_id)
            self.completed.append(workflow)

    def get_status(self) -> Dict[str, Any]:
        """Get queue status"""
        return {
            "queued": len(self.queue),
            "running": len(self.running),
            "completed": len(self.completed),
            "max_concurrent": self.max_concurrent,
        }


class TimeoutHandler:
    """Handle workflow timeouts"""

    def __init__(self):
        self.timeouts: Dict[str, asyncio.Task] = {}

    async def start_timeout(self, workflow_id: str, timeout_seconds: int, callback: Callable):
        """Start a timeout for a workflow"""
        async def timeout_task():
            await asyncio.sleep(timeout_seconds)
            await callback(workflow_id)

        self.timeouts[workflow_id] = asyncio.create_task(timeout_task())

    def cancel_timeout(self, workflow_id: str):
        """Cancel a timeout"""
        if workflow_id in self.timeouts:
            self.timeouts[workflow_id].cancel()
            del self.timeouts[workflow_id]


class WebhookManager:
    """Manage webhook triggers"""

    def __init__(self):
        self.webhooks: Dict[str, Dict[str, Any]] = {}
        self.handlers: Dict[str, Callable] = {}

    def register_webhook(self, name: str, url: str, events: List[str]):
        """Register a webhook"""
        self.webhooks[name] = {
            "url": url,
            "events": events,
            "created_at": datetime.now().isoformat(),
        }

    def register_handler(self, event: str, handler: Callable):
        """Register an event handler"""
        self.handlers[event] = handler

    async def trigger_event(self, event: str, data: Dict[str, Any]):
        """Trigger an event"""
        if event in self.handlers:
            await self.handlers[event](data)

        # Notify webhooks
        for name, webhook in self.webhooks.items():
            if event in webhook["events"]:
                await self._send_webhook(webhook["url"], event, data)

    async def _send_webhook(self, url: str, event: str, data: Dict[str, Any]):
        """Send webhook notification"""
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                payload = {
                    "event": event,
                    "data": data,
                    "timestamp": datetime.now().isoformat(),
                }
                await session.post(url, json=payload)
        except Exception as e:
            print(f"Webhook error: {e}")


class CallbackManager:
    """Manage workflow callbacks"""

    def __init__(self):
        self.callbacks: Dict[str, List[Callable]] = {}

    def register(self, event: str, callback: Callable):
        """Register a callback for an event"""
        if event not in self.callbacks:
            self.callbacks[event] = []
        self.callbacks[event].append(callback)

    async def trigger(self, event: str, data: Dict[str, Any]):
        """Trigger callbacks for an event"""
        for callback in self.callbacks.get(event, []):
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                print(f"Callback error: {e}")


class WorkflowRecorder:
    """Record user actions as workflows"""

    def __init__(self):
        self.recording = False
        self.recorded_steps: List[Dict[str, Any]] = []
        self.start_time: Optional[float] = None

    def start_recording(self):
        """Start recording actions"""
        self.recording = True
        self.recorded_steps = []
        self.start_time = time.time()

    def stop_recording(self) -> Workflow:
        """Stop recording and create workflow"""
        self.recording = False

        workflow = Workflow(
            id=str(uuid.uuid4()),
            name="Recorded Workflow",
            description="Workflow recorded from user actions",
            steps=[
                WorkflowStep(
                    id=f"step_{i+1}",
                    action=step.get("action", ""),
                    params=step.get("params", {}),
                )
                for i, step in enumerate(self.recorded_steps)
            ],
        )

        return workflow

    def record_action(self, action: str, params: Dict[str, Any]):
        """Record an action"""
        if not self.recording:
            return

        self.recorded_steps.append({
            "action": action,
            "params": params,
            "timestamp": time.time() - (self.start_time or time.time()),
        })


class WorkflowEngine:
    """
    Complete workflow engine with all features
    """

    def __init__(self, storage_dir: str = ".omega_workflows"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True)

        # Components
        self.conditional_engine = ConditionalEngine()
        self.loop_engine = LoopEngine(self.conditional_engine)
        self.variable_manager = VariableManager()
        self.template_manager = TemplateManager(str(self.storage_dir / "templates"))
        self.workflow_queue = WorkflowQueue()
        self.timeout_handler = TimeoutHandler()
        self.webhook_manager = WebhookManager()
        self.callback_manager = CallbackManager()
        self.recorder = WorkflowRecorder()

        # State
        self.workflows: Dict[str, Workflow] = {}
        self.action_handlers: Dict[str, Callable] = {}

        self._load_workflows()

    def _load_workflows(self):
        """Load saved workflows"""
        for workflow_file in self.storage_dir.glob("*.json"):
            if workflow_file.name == "templates":
                continue
            try:
                with open(workflow_file, "r") as f:
                    data = json.load(f)
                    workflow = self._deserialize_workflow(data)
                    self.workflows[workflow.id] = workflow
            except Exception as e:
                print(f"Error loading workflow {workflow_file}: {e}")

    def _save_workflow(self, workflow: Workflow):
        """Save workflow to disk"""
        data = self._serialize_workflow(workflow)
        workflow_path = self.storage_dir / f"{workflow.id}.json"
        with open(workflow_path, "w") as f:
            json.dump(data, f, indent=2)

    def _serialize_workflow(self, workflow: Workflow) -> Dict[str, Any]:
        """Serialize workflow to dict"""
        return {
            "id": workflow.id,
            "name": workflow.name,
            "description": workflow.description,
            "steps": [
                {
                    "id": step.id,
                    "action": step.action,
                    "params": step.params,
                    "condition": step.condition,
                    "loop_condition": step.loop_condition,
                    "loop_max": step.loop_max,
                    "timeout": step.timeout,
                    "max_retries": step.max_retries,
                    "status": step.status.value,
                }
                for step in workflow.steps
            ],
            "variables": workflow.variables,
            "status": workflow.status.value,
            "priority": workflow.priority.value,
            "created_at": workflow.created_at.isoformat(),
            "started_at": workflow.started_at.isoformat() if workflow.started_at else None,
            "completed_at": workflow.completed_at.isoformat() if workflow.completed_at else None,
            "metadata": workflow.metadata,
        }

    def _deserialize_workflow(self, data: Dict[str, Any]) -> Workflow:
        """Deserialize workflow from dict"""
        workflow = Workflow(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            variables=data.get("variables", {}),
            status=WorkflowStatus(data.get("status", "pending")),
            priority=TaskPriority(data.get("priority", 1)),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(),
            started_at=datetime.fromisoformat(data["started_at"]) if data.get("started_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            metadata=data.get("metadata", {}),
        )

        for step_data in data.get("steps", []):
            step = WorkflowStep(
                id=step_data["id"],
                action=step_data["action"],
                params=step_data.get("params", {}),
                condition=step_data.get("condition"),
                loop_condition=step_data.get("loop_condition"),
                loop_max=step_data.get("loop_max", 100),
                timeout=step_data.get("timeout"),
                max_retries=step_data.get("max_retries", 3),
                status=WorkflowStatus(step_data.get("status", "pending")),
            )
            workflow.steps.append(step)

        return workflow

    def register_action(self, action: str, handler: Callable):
        """Register an action handler"""
        self.action_handlers[action] = handler

    def create_workflow(
        self,
        name: str,
        steps: List[Dict[str, Any]],
        description: str = "",
        variables: Optional[Dict[str, Any]] = None,
        priority: TaskPriority = TaskPriority.MEDIUM
    ) -> Workflow:
        """Create a new workflow"""
        workflow = Workflow(
            id=str(uuid.uuid4()),
            name=name,
            description=description,
            variables=variables or {},
            priority=priority,
        )

        for step_data in steps:
            step = WorkflowStep(
                id=step_data.get("id", str(uuid.uuid4())),
                action=step_data.get("action", ""),
                params=step_data.get("params", {}),
                condition=step_data.get("condition"),
                loop_condition=step_data.get("loop_condition"),
                loop_max=step_data.get("loop_max", 100),
                timeout=step_data.get("timeout"),
                max_retries=step_data.get("max_retries", 3),
            )
            workflow.steps.append(step)

        self.workflows[workflow.id] = workflow
        self._save_workflow(workflow)

        return workflow

    async def execute_workflow(self, workflow: Workflow) -> Dict[str, Any]:
        """Execute a workflow"""
        workflow.status = WorkflowStatus.RUNNING
        workflow.started_at = datetime.now()

        # Set up timeout
        if workflow.timeout:
            await self.timeout_handler.start_timeout(
                workflow.id,
                workflow.timeout,
                self._handle_timeout
            )

        # Trigger start callback
        await self.callback_manager.trigger("workflow_start", {"workflow_id": workflow.id})
        await self.webhook_manager.trigger_event("workflow_start", {"workflow_id": workflow.id})

        results = []

        for step in workflow.steps:
            # Check condition
            if step.condition:
                context = {**workflow.variables, **self.variable_manager.variables}
                if not self.conditional_engine.evaluate(step.condition, context):
                    step.status = WorkflowStatus.COMPLETED
                    step.result = "Skipped (condition not met)"
                    continue

            # Execute step
            step.status = WorkflowStatus.RUNNING
            step_result = await self._execute_step(step, workflow)
            results.append(step_result)

            # Check for failure
            if step.status == WorkflowStatus.FAILED:
                workflow.status = WorkflowStatus.FAILED
                break

        # Complete workflow
        if workflow.status != WorkflowStatus.FAILED:
            workflow.status = WorkflowStatus.COMPLETED

        workflow.completed_at = datetime.now()

        # Cancel timeout
        self.timeout_handler.cancel_timeout(workflow.id)

        # Trigger completion callback
        await self.callback_manager.trigger("workflow_complete", {
            "workflow_id": workflow.id,
            "status": workflow.status.value,
        })
        await self.webhook_manager.trigger_event("workflow_complete", {
            "workflow_id": workflow.id,
            "status": workflow.status.value,
        })

        self._save_workflow(workflow)

        return {
            "workflow_id": workflow.id,
            "status": workflow.status.value,
            "results": results,
            "duration": (workflow.completed_at - workflow.started_at).total_seconds(),
        }

    async def _execute_step(self, step: WorkflowStep, workflow: Workflow) -> Any:
        """Execute a single step"""
        # Resolve variables in params
        resolved_params = self._resolve_params(step.params, workflow.variables)

        # Handle loops
        if step.loop_condition:
            context = {**workflow.variables, **self.variable_manager.variables}
            results = await self.loop_engine.execute_loop(
                step,
                context,
                lambda action, params: self._execute_action(action, params)
            )
            step.status = WorkflowStatus.COMPLETED
            step.result = results
            return results

        # Execute with retries
        for attempt in range(step.max_retries + 1):
            try:
                # Execute with timeout
                if step.timeout:
                    result = await asyncio.wait_for(
                        self._execute_action(step.action, resolved_params),
                        timeout=step.timeout
                    )
                else:
                    result = await self._execute_action(step.action, resolved_params)

                step.status = WorkflowStatus.COMPLETED
                step.result = result
                return result

            except asyncio.TimeoutError:
                step.error = "Timeout"
                if step.on_timeout:
                    return await self._execute_action(step.on_timeout, {})
                step.status = WorkflowStatus.FAILED
                raise

            except Exception as e:
                step.error = str(e)
                step.retry_count = attempt + 1

                if attempt < step.max_retries:
                    await asyncio.sleep(1 * (attempt + 1))  # Exponential backoff
                    continue

                if step.on_failure:
                    return await self._execute_action(step.on_failure, {"error": str(e)})

                step.status = WorkflowStatus.FAILED
                raise

    async def _execute_action(self, action: str, params: Dict[str, Any]) -> Any:
        """Execute an action"""
        if action in self.action_handlers:
            handler = self.action_handlers[action]
            if asyncio.iscoroutinefunction(handler):
                return await handler(**params)
            else:
                return handler(**params)

        raise ValueError(f"Unknown action: {action}")

    def _resolve_params(self, params: Dict[str, Any], variables: Dict[str, Any]) -> Dict[str, Any]:
        """Resolve template variables in params"""
        resolved = {}
        for key, value in params.items():
            if isinstance(value, str):
                # Resolve template
                for var_name, var_value in variables.items():
                    value = value.replace(f"{{{{{var_name}}}}}", str(var_value))
                resolved[key] = value
            elif isinstance(value, dict):
                resolved[key] = self._resolve_params(value, variables)
            elif isinstance(value, list):
                resolved[key] = [
                    self._resolve_params(item, variables) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                resolved[key] = value
        return resolved

    async def _handle_timeout(self, workflow_id: str):
        """Handle workflow timeout"""
        if workflow_id in self.workflows:
            workflow = self.workflows[workflow_id]
            workflow.status = WorkflowStatus.FAILED
            workflow.completed_at = datetime.now()

            await self.callback_manager.trigger("workflow_timeout", {"workflow_id": workflow_id})
            await self.webhook_manager.trigger_event("workflow_timeout", {"workflow_id": workflow_id})

    async def pause_workflow(self, workflow_id: str):
        """Pause a workflow"""
        if workflow_id in self.workflows:
            self.workflows[workflow_id].status = WorkflowStatus.PAUSED

    async def resume_workflow(self, workflow_id: str):
        """Resume a paused workflow"""
        if workflow_id in self.workflows:
            workflow = self.workflows[workflow_id]
            if workflow.status == WorkflowStatus.PAUSED:
                await self.execute_workflow(workflow)

    async def cancel_workflow(self, workflow_id: str):
        """Cancel a workflow"""
        if workflow_id in self.workflows:
            self.workflows[workflow_id].status = WorkflowStatus.CANCELLED
            self.timeout_handler.cancel_timeout(workflow_id)

    def get_workflow_status(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """Get workflow status"""
        if workflow_id not in self.workflows:
            return None

        workflow = self.workflows[workflow_id]
        return {
            "id": workflow.id,
            "name": workflow.name,
            "status": workflow.status.value,
            "progress": self._calculate_progress(workflow),
            "started_at": workflow.started_at.isoformat() if workflow.started_at else None,
            "completed_at": workflow.completed_at.isoformat() if workflow.completed_at else None,
        }

    def _calculate_progress(self, workflow: Workflow) -> float:
        """Calculate workflow progress"""
        if not workflow.steps:
            return 0.0

        completed = sum(1 for s in workflow.steps if s.status == WorkflowStatus.COMPLETED)
        return completed / len(workflow.steps)

    def list_workflows(self) -> List[Dict[str, Any]]:
        """List all workflows"""
        return [
            {
                "id": w.id,
                "name": w.name,
                "status": w.status.value,
                "created_at": w.created_at.isoformat(),
            }
            for w in self.workflows.values()
        ]

    def get_queue_status(self) -> Dict[str, Any]:
        """Get queue status"""
        return self.workflow_queue.get_status()
