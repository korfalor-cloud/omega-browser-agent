"""
Multi-Agent Coordination System for Omega Browser Agent.

Provides agent registry, task delegation, communication protocols,
consensus mechanisms, load balancing, health monitoring, and
hierarchical agent structures for distributed browser automation.
"""

import asyncio
import hashlib
import logging
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums and Data Classes
# ---------------------------------------------------------------------------

class AgentStatus(Enum):
    """Lifecycle status of an agent."""
    INITIALIZING = auto()
    IDLE = auto()
    BUSY = auto()
    PAUSED = auto()
    ERROR = auto()
    SHUTDOWN = auto()


class TaskPriority(Enum):
    """Priority levels for tasks."""
    CRITICAL = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    BACKGROUND = 4


class MessageType(Enum):
    """Types of inter-agent messages."""
    REQUEST = auto()
    RESPONSE = auto()
    BROADCAST = auto()
    HEARTBEAT = auto()
    TASK_ASSIGN = auto()
    TASK_RESULT = auto()
    CONSENSUS_PROPOSE = auto()
    CONSENSUS_VOTE = auto()
    CONSENSUS_DECIDE = auto()
    AGENT_JOIN = auto()
    AGENT_LEAVE = auto()
    ERROR = auto()


class ConsensusState(Enum):
    """States of a consensus round."""
    PROPOSED = auto()
    VOTING = auto()
    ACCEPTED = auto()
    REJECTED = auto()
    TIMED_OUT = auto()


@dataclass
class AgentCapability:
    """Describes a capability an agent provides."""
    name: str
    description: str = ""
    max_concurrent: int = 1
    estimated_time: float = 0.0
    tags: List[str] = field(default_factory=list)


@dataclass
class AgentInfo:
    """Registration information for an agent."""
    agent_id: str
    name: str
    agent_type: str
    capabilities: List[AgentCapability] = field(default_factory=list)
    status: AgentStatus = AgentStatus.INITIALIZING
    current_load: float = 0.0
    max_load: float = 1.0
    priority: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    registered_at: float = field(default_factory=time.time)
    last_heartbeat: float = field(default_factory=time.time)
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)
    success_count: int = 0
    failure_count: int = 0


@dataclass
class Task:
    """A unit of work to be delegated."""
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    required_capability: str = ""
    priority: TaskPriority = TaskPriority.MEDIUM
    payload: Dict[str, Any] = field(default_factory=dict)
    timeout: float = 300.0
    max_retries: int = 2
    retry_count: int = 0
    assigned_agent_id: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    result: Any = None
    error: Optional[str] = None
    dependencies: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)


@dataclass
class AgentMessage:
    """Message exchanged between agents."""
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    message_type: MessageType = MessageType.REQUEST
    sender_id: str = ""
    receiver_id: str = ""  # empty string = broadcast
    topic: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    requires_response: bool = False
    correlation_id: Optional[str] = None
    ttl: float = 60.0


@dataclass
class ConsensusProposal:
    """A proposal submitted for consensus."""
    proposal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    proposer_id: str = ""
    description: str = ""
    proposal_data: Dict[str, Any] = field(default_factory=dict)
    state: ConsensusState = ConsensusState.PROPOSED
    votes: Dict[str, bool] = field(default_factory=dict)
    required_votes: int = 0
    deadline: float = 30.0
    created_at: float = field(default_factory=time.time)
    decided_at: Optional[float] = None


# ---------------------------------------------------------------------------
# Base Agent
# ---------------------------------------------------------------------------

class BaseAgent(ABC):
    """Abstract base class for all agents in the system."""

    def __init__(self, agent_id: str, name: str, agent_type: str = "generic"):
        self.info = AgentInfo(
            agent_id=agent_id,
            name=name,
            agent_type=agent_type,
        )
        self._message_handlers: Dict[MessageType, Callable] = {}
        self._running = False
        self._task_queue: asyncio.Queue = asyncio.Queue()
        self._current_task: Optional[Task] = None

    @abstractmethod
    async def execute_task(self, task: Task) -> Any:
        """Execute a task and return the result."""

    @abstractmethod
    def get_capabilities(self) -> List[AgentCapability]:
        """Return the capabilities this agent provides."""

    async def start(self):
        """Start the agent."""
        self._running = True
        self.info.status = AgentStatus.IDLE
        logger.info("Agent %s (%s) started", self.info.agent_id, self.info.name)

    async def stop(self):
        """Stop the agent gracefully."""
        self._running = False
        self.info.status = AgentStatus.SHUTDOWN
        logger.info("Agent %s (%s) stopped", self.info.agent_id, self.info.name)

    async def handle_message(self, message: AgentMessage) -> Optional[AgentMessage]:
        """Route an incoming message to the appropriate handler."""
        handler = self._message_handlers.get(message.message_type)
        if handler:
            return await handler(message)
        logger.debug("No handler for message type %s on agent %s",
                      message.message_type, self.info.agent_id)
        return None

    def register_handler(self, msg_type: MessageType, handler: Callable):
        """Register a message handler."""
        self._message_handlers[msg_type] = handler

    async def process_task(self, task: Task) -> Task:
        """Process a single task with error handling and status updates."""
        self.info.status = AgentStatus.BUSY
        self.info.current_load += 1.0
        self._current_task = task
        task.assigned_agent_id = self.info.agent_id
        task.started_at = time.time()

        try:
            result = await asyncio.wait_for(
                self.execute_task(task), timeout=task.timeout
            )
            task.result = result
            task.completed_at = time.time()
            self.info.success_count += 1
            logger.info("Agent %s completed task %s", self.info.agent_id, task.task_id)
        except asyncio.TimeoutError:
            task.error = f"Task timed out after {task.timeout}s"
            self.info.failure_count += 1
            logger.warning("Agent %s task %s timed out", self.info.agent_id, task.task_id)
        except Exception as exc:
            task.error = str(exc)
            self.info.failure_count += 1
            logger.exception("Agent %s task %s failed", self.info.agent_id, task.task_id)
        finally:
            self.info.current_load = max(0.0, self.info.current_load - 1.0)
            self.info.status = AgentStatus.IDLE
            self._current_task = None

        return task

    @property
    def load_ratio(self) -> float:
        """Current load as a fraction of max_load."""
        if self.info.max_load <= 0:
            return 1.0
        return self.info.current_load / self.info.max_load

    @property
    def success_rate(self) -> float:
        total = self.info.success_count + self.info.failure_count
        if total == 0:
            return 1.0
        return self.info.success_count / total


# ---------------------------------------------------------------------------
# Agent Registry
# ---------------------------------------------------------------------------

class AgentRegistry:
    """Central registry for agent discovery and metadata."""

    def __init__(self):
        self._agents: Dict[str, AgentInfo] = {}
        self._capability_index: Dict[str, Set[str]] = defaultdict(set)
        self._type_index: Dict[str, Set[str]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def register(self, agent: BaseAgent) -> None:
        async with self._lock:
            info = agent.info
            info.capabilities = agent.get_capabilities()
            self._agents[info.agent_id] = info
            for cap in info.capabilities:
                self._capability_index[cap.name].add(info.agent_id)
            self._type_index[info.agent_type].add(info.agent_id)
            logger.info("Registered agent %s with capabilities: %s",
                        info.agent_id, [c.name for c in info.capabilities])

    async def unregister(self, agent_id: str) -> None:
        async with self._lock:
            info = self._agents.pop(agent_id, None)
            if info is None:
                return
            for cap in info.capabilities:
                self._capability_index[cap.name].discard(agent_id)
            self._type_index[info.agent_type].discard(agent_id)
            logger.info("Unregistered agent %s", agent_id)

    async def get_agent(self, agent_id: str) -> Optional[AgentInfo]:
        return self._agents.get(agent_id)

    async def find_by_capability(self, capability: str) -> List[AgentInfo]:
        agent_ids = self._capability_index.get(capability, set())
        return [self._agents[aid] for aid in agent_ids if aid in self._agents]

    async def find_by_type(self, agent_type: str) -> List[AgentInfo]:
        agent_ids = self._type_index.get(agent_type, set())
        return [self._agents[aid] for aid in agent_ids if aid in self._agents]

    async def get_all_agents(self) -> List[AgentInfo]:
        return list(self._agents.values())

    async def update_heartbeat(self, agent_id: str) -> None:
        info = self._agents.get(agent_id)
        if info:
            info.last_heartbeat = time.time()

    async def get_stale_agents(self, timeout: float = 30.0) -> List[AgentInfo]:
        now = time.time()
        return [
            info for info in self._agents.values()
            if now - info.last_heartbeat > timeout
        ]


# ---------------------------------------------------------------------------
# Communication Bus
# ---------------------------------------------------------------------------

class MessageBus:
    """Pub/sub and point-to-point message bus for inter-agent communication."""

    def __init__(self):
        self._subscriptions: Dict[str, Set[str]] = defaultdict(set)
        self._agent_queues: Dict[str, asyncio.Queue[AgentMessage]] = {}
        self._message_log: List[AgentMessage] = []
        self._max_log_size = 10000

    def subscribe(self, agent_id: str, topic: str) -> None:
        self._subscriptions[topic].add(agent_id)
        if agent_id not in self._agent_queues:
            self._agent_queues[agent_id] = asyncio.Queue()

    def unsubscribe(self, agent_id: str, topic: str) -> None:
        self._subscriptions[topic].discard(agent_id)

    def register_agent_queue(self, agent_id: str) -> None:
        if agent_id not in self._agent_queues:
            self._agent_queues[agent_id] = asyncio.Queue()

    def remove_agent_queue(self, agent_id: str) -> None:
        self._agent_queues.pop(agent_id, None)
        for subscribers in self._subscriptions.values():
            subscribers.discard(agent_id)

    async def send(self, message: AgentMessage) -> None:
        self._log_message(message)

        if message.receiver_id:
            queue = self._agent_queues.get(message.receiver_id)
            if queue:
                await queue.put(message)
            else:
                logger.warning("No queue for agent %s", message.receiver_id)
        else:
            subscribers = self._subscriptions.get(message.topic, set())
            for agent_id in subscribers:
                if agent_id != message.sender_id:
                    queue = self._agent_queues.get(agent_id)
                    if queue:
                        await queue.put(message)

    async def receive(self, agent_id: str, timeout: float = 5.0) -> Optional[AgentMessage]:
        queue = self._agent_queues.get(agent_id)
        if queue is None:
            return None
        try:
            return await asyncio.wait_for(queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    async def broadcast(self, sender_id: str, topic: str,
                        payload: Dict[str, Any],
                        message_type: MessageType = MessageType.BROADCAST) -> None:
        msg = AgentMessage(
            message_type=message_type,
            sender_id=sender_id,
            receiver_id="",
            topic=topic,
            payload=payload,
        )
        await self.send(msg)

    def _log_message(self, message: AgentMessage) -> None:
        self._message_log.append(message)
        if len(self._message_log) > self._max_log_size:
            self._message_log = self._message_log[-self._max_log_size // 2:]

    def get_message_log(self, limit: int = 100) -> List[AgentMessage]:
        return self._message_log[-limit:]


# ---------------------------------------------------------------------------
# Task Manager
# ---------------------------------------------------------------------------

class TaskManager:
    """Manages task lifecycle, dependencies, and result collection."""

    def __init__(self):
        self._tasks: Dict[str, Task] = {}
        self._pending_queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._completed: Dict[str, Task] = {}
        self._failed: Dict[str, Task] = {}
        self._waiting_futures: Dict[str, asyncio.Future] = {}

    async def submit_task(self, task: Task) -> str:
        self._tasks[task.task_id] = task
        priority_value = task.priority.value
        await self._pending_queue.put((priority_value, task.created_at, task.task_id))
        logger.info("Task %s submitted with priority %s", task.task_id, task.priority.name)
        return task.task_id

    async def get_next_task(self) -> Optional[Task]:
        try:
            _, _, task_id = self._pending_queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

        task = self._tasks.get(task_id)
        if task is None:
            return None

        # Check dependencies
        for dep_id in task.dependencies:
            dep = self._tasks.get(dep_id)
            if dep and dep.completed_at is None and dep.error is None:
                # Dependency not yet satisfied - re-queue
                await self._pending_queue.put(
                    (task.priority.value, task.created_at, task.task_id)
                )
                return None

        return task

    async def complete_task(self, task: Task) -> None:
        self._tasks[task.task_id] = task
        if task.error:
            self._failed[task.task_id] = task
        else:
            self._completed[task.task_id] = task

        future = self._waiting_futures.pop(task.task_id, None)
        if future and not future.done():
            future.set_result(task)

    async def retry_task(self, task: Task) -> bool:
        if task.retry_count >= task.max_retries:
            return False
        task.retry_count += 1
        task.assigned_agent_id = None
        task.started_at = None
        task.error = None
        await self._pending_queue.put(
            (task.priority.value, task.created_at, task.task_id)
        )
        logger.info("Task %s requeued (retry %d/%d)",
                     task.task_id, task.retry_count, task.max_retries)
        return True

    async def wait_for_task(self, task_id: str, timeout: float = 60.0) -> Task:
        task = self._tasks.get(task_id)
        if task and task.completed_at:
            return task

        future = asyncio.get_event_loop().create_future()
        self._waiting_futures[task_id] = future
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            self._waiting_futures.pop(task_id, None)
            raise

    def get_stats(self) -> Dict[str, int]:
        return {
            "total": len(self._tasks),
            "pending": self._pending_queue.qsize(),
            "completed": len(self._completed),
            "failed": len(self._failed),
        }


# ---------------------------------------------------------------------------
# Load Balancer
# ---------------------------------------------------------------------------

class LoadBalancingStrategy(Enum):
    """Supported load balancing strategies."""
    ROUND_ROBIN = auto()
    LEAST_LOADED = auto()
    CAPABILITY_MATCH = auto()
    WEIGHTED = auto()
    AFFINITY = auto()


class LoadBalancer:
    """Distributes tasks across agents using configurable strategies."""

    def __init__(self, strategy: LoadBalancingStrategy = LoadBalancingStrategy.LEAST_LOADED):
        self.strategy = strategy
        self._round_robin_index = 0
        self._affinity_map: Dict[str, str] = {}  # task_tag -> agent_id

    async def select_agent(
        self,
        candidates: List[AgentInfo],
        task: Task,
    ) -> Optional[AgentInfo]:
        available = [
            c for c in candidates
            if c.status in (AgentStatus.IDLE, AgentStatus.BUSY)
            and c.current_load < c.max_load
        ]
        if not available:
            return None

        if self.strategy == LoadBalancingStrategy.ROUND_ROBIN:
            return self._round_robin(available)
        if self.strategy == LoadBalancingStrategy.LEAST_LOADED:
            return self._least_loaded(available)
        if self.strategy == LoadBalancingStrategy.CAPABILITY_MATCH:
            return self._capability_match(available, task)
        if self.strategy == LoadBalancingStrategy.WEIGHTED:
            return self._weighted(available)
        if self.strategy == LoadBalancingStrategy.AFFINITY:
            return self._affinity(available, task)
        return self._least_loaded(available)

    def _round_robin(self, candidates: List[AgentInfo]) -> AgentInfo:
        agent = candidates[self._round_robin_index % len(candidates)]
        self._round_robin_index += 1
        return agent

    def _least_loaded(self, candidates: List[AgentInfo]) -> AgentInfo:
        return min(candidates, key=lambda a: a.current_load / max(a.max_load, 1))

    def _capability_match(self, candidates: List[AgentInfo], task: Task) -> AgentInfo:
        scored = []
        for agent in candidates:
            cap_names = {c.name for c in agent.capabilities}
            match = 1.0 if task.required_capability in cap_names else 0.0
            score = match * 2.0 - agent.load_ratio
            scored.append((score, agent))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1]

    def _weighted(self, candidates: List[AgentInfo]) -> AgentInfo:
        def weight(a: AgentInfo) -> float:
            return a.success_rate * (1.0 - a.load_ratio) * (a.priority + 1)
        return max(candidates, key=weight)

    def _affinity(self, candidates: List[AgentInfo], task: Task) -> AgentInfo:
        for tag in task.tags:
            preferred = self._affinity_map.get(tag)
            if preferred:
                for agent in candidates:
                    if agent.agent_id == preferred:
                        return agent
        chosen = self._least_loaded(candidates)
        for tag in task.tags:
            self._affinity_map[tag] = chosen.agent_id
        return chosen


# ---------------------------------------------------------------------------
# Consensus Manager
# ---------------------------------------------------------------------------

class ConsensusManager:
    """Manages consensus rounds among agents using a majority-vote protocol."""

    def __init__(self, message_bus: MessageBus, registry: AgentRegistry):
        self._bus = message_bus
        self._registry = registry
        self._proposals: Dict[str, ConsensusProposal] = {}

    async def propose(
        self,
        proposer_id: str,
        description: str,
        proposal_data: Dict[str, Any],
        required_votes: Optional[int] = None,
        deadline: float = 30.0,
    ) -> ConsensusProposal:
        agents = await self._registry.get_all_agents()
        eligible = [a for a in agents if a.agent_id != proposer_id
                     and a.status != AgentStatus.SHUTDOWN]
        needed = required_votes if required_votes else (len(eligible) // 2) + 1

        proposal = ConsensusProposal(
            proposer_id=proposer_id,
            description=description,
            proposal_data=proposal_data,
            required_votes=needed,
            deadline=deadline,
        )
        self._proposals[proposal.proposal_id] = proposal

        await self._bus.broadcast(
            sender_id=proposer_id,
            topic=f"consensus.{proposal.proposal_id}",
            payload={
                "proposal_id": proposal.proposal_id,
                "description": description,
                "data": proposal_data,
            },
            message_type=MessageType.CONSENSUS_PROPOSE,
        )
        logger.info("Consensus proposal %s created by %s (need %d votes)",
                     proposal.proposal_id, proposer_id, needed)
        return proposal

    async def vote(self, agent_id: str, proposal_id: str, accept: bool) -> None:
        proposal = self._proposals.get(proposal_id)
        if proposal is None or proposal.state != ConsensusState.PROPOSED:
            return

        proposal.votes[agent_id] = accept
        logger.info("Agent %s voted %s on proposal %s",
                     agent_id, "accept" if accept else "reject", proposal_id)

        await self._bus.send(AgentMessage(
            message_type=MessageType.CONSENSUS_VOTE,
            sender_id=agent_id,
            receiver_id=proposal.proposer_id,
            topic=f"consensus.{proposal_id}",
            payload={"proposal_id": proposal_id, "vote": accept},
        ))

        await self._check_consensus(proposal)

    async def _check_consensus(self, proposal: ConsensusProposal) -> None:
        accept_votes = sum(1 for v in proposal.votes.values() if v)
        reject_votes = sum(1 for v in proposal.votes.values() if not v)

        if accept_votes >= proposal.required_votes:
            proposal.state = ConsensusState.ACCEPTED
            proposal.decided_at = time.time()
            await self._broadcast_decision(proposal, accepted=True)
        elif reject_votes > len(proposal.votes) - proposal.required_votes:
            proposal.state = ConsensusState.REJECTED
            proposal.decided_at = time.time()
            await self._broadcast_decision(proposal, accepted=False)

    async def _broadcast_decision(self, proposal: ConsensusProposal, accepted: bool) -> None:
        await self._bus.broadcast(
            sender_id=proposal.proposer_id,
            topic=f"consensus.{proposal.proposal_id}",
            payload={
                "proposal_id": proposal.proposal_id,
                "accepted": accepted,
                "votes": dict(proposal.votes),
            },
            message_type=MessageType.CONSENSUS_DECIDE,
        )
        logger.info("Consensus %s: %s", proposal.proposal_id,
                     "ACCEPTED" if accepted else "REJECTED")

    def get_proposal(self, proposal_id: str) -> Optional[ConsensusProposal]:
        return self._proposals.get(proposal_id)

    async def check_timeouts(self) -> None:
        now = time.time()
        for proposal in self._proposals.values():
            if proposal.state == ConsensusState.PROPOSED:
                if now - proposal.created_at > proposal.deadline:
                    proposal.state = ConsensusState.TIMED_OUT
                    proposal.decided_at = now
                    await self._broadcast_decision(proposal, accepted=False)


# ---------------------------------------------------------------------------
# Health Monitor
# ---------------------------------------------------------------------------

class HealthMonitor:
    """Monitors agent health via heartbeats and task metrics."""

    def __init__(
        self,
        registry: AgentRegistry,
        message_bus: MessageBus,
        heartbeat_interval: float = 10.0,
        heartbeat_timeout: float = 30.0,
    ):
        self._registry = registry
        self._bus = message_bus
        self.heartbeat_interval = heartbeat_interval
        self.heartbeat_timeout = heartbeat_timeout
        self._running = False
        self._health_log: Dict[str, List[Tuple[float, AgentStatus]]] = defaultdict(list)
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("Health monitor started (interval=%.1fs, timeout=%.1fs)",
                     self.heartbeat_interval, self.heartbeat_timeout)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Health monitor stopped")

    async def send_heartbeat(self, agent_id: str) -> None:
        await self._registry.update_heartbeat(agent_id)
        await self._bus.send(AgentMessage(
            message_type=MessageType.HEARTBEAT,
            sender_id=agent_id,
            receiver_id="__health_monitor__",
            payload={"agent_id": agent_id, "timestamp": time.time()},
        ))

    async def _monitor_loop(self) -> None:
        while self._running:
            try:
                stale = await self._registry.get_stale_agents(self.heartbeat_timeout)
                for agent in stale:
                    if agent.status not in (AgentStatus.SHUTDOWN, AgentStatus.ERROR):
                        self._log_health(agent.agent_id, AgentStatus.ERROR)
                        agent.status = AgentStatus.ERROR
                        logger.warning("Agent %s marked as unhealthy (no heartbeat for %.1fs)",
                                       agent.agent_id, self.heartbeat_timeout)
                        await self._bus.broadcast(
                            sender_id="__health_monitor__",
                            topic="health.alert",
                            payload={
                                "agent_id": agent.agent_id,
                                "status": "unhealthy",
                                "last_heartbeat": agent.last_heartbeat,
                            },
                        )
                await asyncio.sleep(self.heartbeat_interval)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Health monitor error")
                await asyncio.sleep(self.heartbeat_interval)

    def _log_health(self, agent_id: str, status: AgentStatus) -> None:
        self._health_log[agent_id].append((time.time(), status))
        if len(self._health_log[agent_id]) > 500:
            self._health_log[agent_id] = self._health_log[agent_id][-250:]

    def get_health_history(self, agent_id: str) -> List[Tuple[float, AgentStatus]]:
        return list(self._health_log.get(agent_id, []))


# ---------------------------------------------------------------------------
# Hierarchical Agent Manager
# ---------------------------------------------------------------------------

class HierarchicalAgentManager:
    """Manages a tree of agents with parent-child relationships."""

    def __init__(self, registry: AgentRegistry):
        self._registry = registry
        self._hierarchy: Dict[str, List[str]] = defaultdict(list)

    async def add_agent_under(self, child_id: str, parent_id: str) -> bool:
        child = await self._registry.get_agent(child_id)
        parent = await self._registry.get_agent(parent_id)
        if child is None or parent is None:
            return False

        child.parent_id = parent_id
        if child_id not in parent.children_ids:
            parent.children_ids.append(child_id)
        self._hierarchy[parent_id].append(child_id)
        logger.info("Agent %s placed under %s", child_id, parent_id)
        return True

    async def remove_agent(self, agent_id: str) -> None:
        agent = await self._registry.get_agent(agent_id)
        if agent is None:
            return

        if agent.parent_id:
            parent = await self._registry.get_agent(agent.parent_id)
            if parent and agent_id in parent.children_ids:
                parent.children_ids.remove(agent_id)

        children = list(agent.children_ids)
        for child_id in children:
            child = await self._registry.get_agent(child_id)
            if child:
                child.parent_id = agent.parent_id
                if agent.parent_id:
                    p = await self._registry.get_agent(agent.parent_id)
                    if p and child_id not in p.children_ids:
                        p.children_ids.append(child_id)

        agent.children_ids.clear()
        agent.parent_id = None
        self._hierarchy.pop(agent_id, None)

    async def get_children(self, agent_id: str) -> List[AgentInfo]:
        agent = await self._registry.get_agent(agent_id)
        if agent is None:
            return []
        children = []
        for cid in agent.children_ids:
            child = await self._registry.get_agent(cid)
            if child:
                children.append(child)
        return children

    async def get_descendants(self, agent_id: str) -> List[AgentInfo]:
        result: List[AgentInfo] = []
        queue = [agent_id]
        visited: Set[str] = set()
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            agent = await self._registry.get_agent(current)
            if agent and current != agent_id:
                result.append(agent)
            if agent:
                queue.extend(agent.children_ids)
        return result

    async def get_ancestors(self, agent_id: str) -> List[AgentInfo]:
        result: List[AgentInfo] = []
        current_id = agent_id
        visited: Set[str] = set()
        while current_id and current_id not in visited:
            visited.add(current_id)
            agent = await self._registry.get_agent(current_id)
            if agent is None:
                break
            if agent.parent_id:
                parent = await self._registry.get_agent(agent.parent_id)
                if parent:
                    result.append(parent)
            current_id = agent.parent_id if agent else None
        return result

    def get_hierarchy_tree(self, root_id: str) -> Dict[str, Any]:
        return self._build_tree(root_id, set())

    def _build_tree(self, node_id: str, visited: Set[str]) -> Dict[str, Any]:
        if node_id in visited:
            return {"id": node_id, "circular": True}
        visited.add(node_id)
        children = [
            self._build_tree(cid, visited)
            for cid in self._hierarchy.get(node_id, [])
        ]
        return {"id": node_id, "children": children}


# ---------------------------------------------------------------------------
# Multi-Agent Coordinator (Orchestrator)
# ---------------------------------------------------------------------------

class MultiAgentCoordinator:
    """
    Top-level orchestrator that ties together registry, message bus,
    task manager, load balancer, consensus, health monitoring, and
    hierarchical management.
    """

    def __init__(
        self,
        strategy: LoadBalancingStrategy = LoadBalancingStrategy.LEAST_LOADED,
    ):
        self.registry = AgentRegistry()
        self.message_bus = MessageBus()
        self.task_manager = TaskManager()
        self.load_balancer = LoadBalancer(strategy)
        self.consensus = ConsensusManager(self.message_bus, self.registry)
        self.health_monitor = HealthMonitor(self.registry, self.message_bus)
        self.hierarchy = HierarchicalAgentManager(self.registry)
        self._agents: Dict[str, BaseAgent] = {}
        self._dispatcher_task: Optional[asyncio.Task] = None
        self._running = False

    async def register_agent(self, agent: BaseAgent) -> None:
        self._agents[agent.info.agent_id] = agent
        self.message_bus.register_agent_queue(agent.info.agent_id)
        await self.registry.register(agent)
        await agent.start()
        await self.message_bus.broadcast(
            sender_id=agent.info.agent_id,
            topic="system",
            payload={"event": "agent_registered", "agent_id": agent.info.agent_id},
            message_type=MessageType.AGENT_JOIN,
        )

    async def unregister_agent(self, agent_id: str) -> None:
        agent = self._agents.pop(agent_id, None)
        if agent:
            await agent.stop()
        await self.hierarchy.remove_agent(agent_id)
        await self.registry.unregister(agent_id)
        self.message_bus.remove_agent_queue(agent_id)
        await self.message_bus.broadcast(
            sender_id=agent_id,
            topic="system",
            payload={"event": "agent_unregistered", "agent_id": agent_id},
            message_type=MessageType.AGENT_LEAVE,
        )

    async def submit_task(self, task: Task) -> str:
        return await self.task_manager.submit_task(task)

    async def submit_and_wait(self, task: Task, timeout: float = 300.0) -> Task:
        task_id = await self.submit_task(task)
        return await self.task_manager.wait_for_task(task_id, timeout=timeout)

    async def start(self) -> None:
        self._running = True
        await self.health_monitor.start()
        self._dispatcher_task = asyncio.create_task(self._dispatch_loop())
        logger.info("Multi-agent coordinator started")

    async def stop(self) -> None:
        self._running = False
        if self._dispatcher_task:
            self._dispatcher_task.cancel()
            try:
                await self._dispatcher_task
            except asyncio.CancelledError:
                pass
        await self.health_monitor.stop()
        for agent_id in list(self._agents.keys()):
            await self.unregister_agent(agent_id)
        logger.info("Multi-agent coordinator stopped")

    async def _dispatch_loop(self) -> None:
        while self._running:
            try:
                task = await self.task_manager.get_next_task()
                if task is None:
                    await asyncio.sleep(0.1)
                    continue

                candidates = await self.registry.find_by_capability(
                    task.required_capability
                )
                if not candidates:
                    logger.warning("No agents with capability '%s' for task %s",
                                   task.required_capability, task.task_id)
                    if not await self.task_manager.retry_task(task):
                        task.error = "No capable agent available"
                        await self.task_manager.complete_task(task)
                    continue

                selected = await self.load_balancer.select_agent(candidates, task)
                if selected is None:
                    logger.warning("All agents at capacity for task %s", task.task_id)
                    await self.task_manager.retry_task(task)
                    await asyncio.sleep(0.5)
                    continue

                agent = self._agents.get(selected.agent_id)
                if agent is None:
                    continue

                asyncio.create_task(self._execute_and_record(agent, task))

            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Dispatcher error")
                await asyncio.sleep(0.5)

    async def _execute_and_record(self, agent: BaseAgent, task: Task) -> None:
        completed = await agent.process_task(task)
        await self.task_manager.complete_task(completed)
        if completed.error and completed.retry_count < completed.max_retries:
            await self.task_manager.retry_task(completed)

    async def get_system_status(self) -> Dict[str, Any]:
        agents = await self.registry.get_all_agents()
        return {
            "agent_count": len(agents),
            "agents": [
                {
                    "id": a.agent_id,
                    "name": a.name,
                    "status": a.status.name,
                    "load": a.current_load,
                    "success_rate": (a.success_count / max(a.success_count + a.failure_count, 1)),
                }
                for a in agents
            ],
            "tasks": self.task_manager.get_stats(),
            "pending_messages": sum(
                q.qsize() for q in self.message_bus._agent_queues.values()
            ),
        }
