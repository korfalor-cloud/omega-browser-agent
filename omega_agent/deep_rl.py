"""
Deep Reinforcement Learning Module for Omega Browser Agent.

Implements neural network Q-learning, policy gradient methods,
experience replay, target networks, epsilon-greedy exploration,
and a full training loop for browser automation decision-making.
"""

import json
import logging
import math
import os
import random
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Core Data Structures
# ---------------------------------------------------------------------------

@dataclass
class Transition:
    """A single (state, action, reward, next_state, done) transition."""
    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    done: bool


@dataclass
class TrainingMetrics:
    """Metrics collected during training."""
    episode: int = 0
    total_reward: float = 0.0
    avg_reward: float = 0.0
    loss: float = 0.0
    epsilon: float = 1.0
    steps: int = 0
    episode_time: float = 0.0
    q_value_mean: float = 0.0
    q_value_max: float = 0.0


@dataclass
class EpisodeResult:
    """Result of a single training episode."""
    episode: int
    total_reward: float
    steps: int
    loss: float
    epsilon: float
    transitions: List[Transition] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Neural Network Layer Primitives (NumPy implementation)
# ---------------------------------------------------------------------------

class Layer:
    """Base class for neural network layers."""

    def forward(self, x: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def backward(self, grad: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def parameters(self) -> List[np.ndarray]:
        return []

    def gradients(self) -> List[np.ndarray]:
        return []


class Dense(Layer):
    """Fully connected layer with optional activation."""

    def __init__(self, input_dim: int, output_dim: int, activation: str = "relu"):
        scale = np.sqrt(2.0 / input_dim) if activation == "relu" else np.sqrt(1.0 / input_dim)
        self.weights = np.random.randn(input_dim, output_dim).astype(np.float32) * scale
        self.biases = np.zeros(output_dim, dtype=np.float32)
        self.activation = activation
        self._input: Optional[np.ndarray] = None
        self._pre_activation: Optional[np.ndarray] = None
        self._grad_weights: Optional[np.ndarray] = None
        self._grad_biases: Optional[np.ndarray] = None

    def forward(self, x: np.ndarray) -> np.ndarray:
        self._input = x
        self._pre_activation = x @ self.weights + self.biases
        return self._activate(self._pre_activation)

    def backward(self, grad: np.ndarray) -> np.ndarray:
        act_grad = self._activate_backward(self._pre_activation, grad)
        self._grad_weights = self._input.T @ act_grad
        self._grad_biases = np.sum(act_grad, axis=0)
        return act_grad @ self.weights.T

    def parameters(self) -> List[np.ndarray]:
        return [self.weights, self.biases]

    def gradients(self) -> List[np.ndarray]:
        return [self._grad_weights, self._grad_biases]

    def _activate(self, x: np.ndarray) -> np.ndarray:
        if self.activation == "relu":
            return np.maximum(0, x)
        if self.activation == "leaky_relu":
            return np.where(x > 0, x, 0.01 * x)
        if self.activation == "sigmoid":
            return 1.0 / (1.0 + np.exp(-np.clip(x, -500, 500)))
        if self.activation == "tanh":
            return np.tanh(x)
        if self.activation == "softmax":
            exp_x = np.exp(x - np.max(x, axis=-1, keepdims=True))
            return exp_x / np.sum(exp_x, axis=-1, keepdims=True)
        return x  # linear

    def _activate_backward(self, x: np.ndarray, grad: np.ndarray) -> np.ndarray:
        if self.activation == "relu":
            return grad * (x > 0).astype(np.float32)
        if self.activation == "leaky_relu":
            return grad * np.where(x > 0, 1.0, 0.01)
        if self.activation == "sigmoid":
            s = self._activate(x)
            return grad * s * (1 - s)
        if self.activation == "tanh":
            t = np.tanh(x)
            return grad * (1 - t ** 2)
        return grad  # linear / softmax handled at loss level


class NeuralNetwork:
    """Simple feed-forward neural network with backpropagation."""

    def __init__(self, layers: List[Layer], learning_rate: float = 0.001):
        self.layers = layers
        self.learning_rate = learning_rate

    def forward(self, x: np.ndarray) -> np.ndarray:
        for layer in self.layers:
            x = layer.forward(x)
        return x

    def backward(self, loss_grad: np.ndarray) -> None:
        grad = loss_grad
        for layer in reversed(self.layers):
            grad = layer.backward(grad)

    def update(self) -> None:
        for layer in self.layers:
            for param, grad in zip(layer.parameters(), layer.gradients()):
                if grad is not None:
                    param -= self.learning_rate * grad

    def parameters(self) -> List[np.ndarray]:
        params = []
        for layer in self.layers:
            params.extend(layer.parameters())
        return params

    def copy_from(self, other: "NeuralNetwork") -> None:
        for self_layer, other_layer in zip(self.layers, other.layers):
            for self_param, other_param in zip(self_layer.parameters(), other_layer.parameters()):
                np.copyto(self_param, other_param)

    def soft_update(self, other: "NeuralNetwork", tau: float = 0.005) -> None:
        for self_layer, other_layer in zip(self.layers, other.layers):
            for self_param, other_param in zip(self_layer.parameters(), other_layer.parameters()):
                self_param[:] = tau * other_param + (1 - tau) * self_param

    def save(self, path: str) -> None:
        data = []
        for layer in self.layers:
            layer_data = [p.tolist() for p in layer.parameters()]
            data.append(layer_data)
        with open(path, "w") as f:
            json.dump(data, f)

    def load(self, path: str) -> None:
        with open(path, "r") as f:
            data = json.load(f)
        for layer_data, layer in zip(data, self.layers):
            for param_list, param in zip(layer_data, layer.parameters()):
                param[:] = np.array(param_list, dtype=np.float32)


# ---------------------------------------------------------------------------
# Loss Functions
# ---------------------------------------------------------------------------

def mse_loss(predicted: np.ndarray, target: np.ndarray) -> Tuple[float, np.ndarray]:
    """Mean squared error loss and its gradient."""
    diff = predicted - target
    loss = np.mean(diff ** 2)
    grad = 2.0 * diff / diff.size
    return loss, grad


def huber_loss(predicted: np.ndarray, target: np.ndarray,
               delta: float = 1.0) -> Tuple[float, np.ndarray]:
    """Huber loss (smooth L1) and its gradient."""
    diff = predicted - target
    abs_diff = np.abs(diff)
    quadratic = np.minimum(abs_diff, delta)
    linear = abs_diff - quadratic
    loss = np.mean(0.5 * quadratic ** 2 + delta * linear)
    grad = np.where(abs_diff <= delta, diff, delta * np.sign(diff)) / diff.size
    return loss, grad


def cross_entropy_loss(logits: np.ndarray, targets: np.ndarray) -> Tuple[float, np.ndarray]:
    """Cross-entropy loss for policy gradient."""
    probs = logits - np.max(logits, axis=-1, keepdims=True)
    exp_probs = np.exp(probs)
    softmax = exp_probs / np.sum(exp_probs, axis=-1, keepdims=True)
    log_probs = np.log(softmax + 1e-8)
    loss = -np.mean(np.sum(targets * log_probs, axis=-1))
    grad = (softmax - targets) / logits.shape[0]
    return loss, grad


# ---------------------------------------------------------------------------
# Experience Replay Buffer
# ---------------------------------------------------------------------------

class ReplayBuffer:
    """Fixed-size experience replay buffer with optional prioritization."""

    def __init__(self, capacity: int = 100000, prioritized: bool = False,
                 alpha: float = 0.6):
        self.capacity = capacity
        self.prioritized = prioritized
        self.alpha = alpha
        self._buffer: deque = deque(maxlen=capacity)
        self._priorities: deque = deque(maxlen=capacity)
        self._max_priority = 1.0

    def push(self, transition: Transition) -> None:
        self._buffer.append(transition)
        if self.prioritized:
            self._priorities.append(self._max_priority)

    def sample(self, batch_size: int) -> Tuple[List[Transition], Optional[np.ndarray]]:
        n = len(self._buffer)
        if n < batch_size:
            batch_size = n

        if self.prioritized and n > 0:
            priorities = np.array(self._priorities, dtype=np.float32)
            probs = priorities ** self.alpha
            probs /= probs.sum()
            indices = np.random.choice(n, size=batch_size, replace=False, p=probs)
            weights = (n * probs[indices]) ** (-0.5)
            weights /= weights.max()
            transitions = [self._buffer[i] for i in indices]
            return transitions, weights
        else:
            indices = random.sample(range(n), batch_size)
            transitions = [self._buffer[i] for i in indices]
            return transitions, None

    def update_priorities(self, indices: List[int], priorities: List[float]) -> None:
        if not self.prioritized:
            return
        for idx, prio in zip(indices, priorities):
            if 0 <= idx < len(self._priorities):
                self._priorities[idx] = prio + 1e-6
                self._max_priority = max(self._max_priority, prio + 1e-6)

    def __len__(self) -> int:
        return len(self._buffer)


# ---------------------------------------------------------------------------
# DQN Agent
# ---------------------------------------------------------------------------

class DQNAgent:
    """Deep Q-Network agent with target network and epsilon-greedy exploration."""

    def __init__(
        self,
        state_dim: int,
        action_dim: int,
        hidden_dims: Optional[List[int]] = None,
        learning_rate: float = 0.001,
        gamma: float = 0.99,
        epsilon_start: float = 1.0,
        epsilon_end: float = 0.01,
        epsilon_decay: float = 0.995,
        target_update_freq: int = 100,
        batch_size: int = 64,
        buffer_capacity: int = 100000,
        double_dqn: bool = True,
        dueling: bool = False,
    ):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.gamma = gamma
        self.epsilon = epsilon_start
        self.epsilon_end = epsilon_end
        self.epsilon_decay = epsilon_decay
        self.target_update_freq = target_update_freq
        self.batch_size = batch_size
        self.double_dqn = double_dqn
        self.dueling = dueling
        self._step_count = 0

        dims = hidden_dims or [256, 256]

        if dueling:
            self.q_network = self._build_dueling_network(dims, learning_rate)
            self.target_network = self._build_dueling_network(dims, learning_rate)
        else:
            self.q_network = self._build_network(dims, learning_rate)
            self.target_network = self._build_network(dims, learning_rate)

        self.target_network.copy_from(self.q_network)
        self.replay_buffer = ReplayBuffer(capacity=buffer_capacity, prioritized=False)
        self._training_metrics: List[TrainingMetrics] = []

    def _build_network(self, hidden_dims: List[int], lr: float) -> NeuralNetwork:
        layers = []
        prev_dim = self.state_dim
        for dim in hidden_dims:
            layers.append(Dense(prev_dim, dim, activation="relu"))
            prev_dim = dim
        layers.append(Dense(prev_dim, self.action_dim, activation="linear"))
        return NeuralNetwork(layers, learning_rate=lr)

    def _build_dueling_network(self, hidden_dims: List[int], lr: float) -> NeuralNetwork:
        # Shared feature layers
        layers = []
        prev_dim = self.state_dim
        for dim in hidden_dims[:-1]:
            layers.append(Dense(prev_dim, dim, activation="relu"))
            prev_dim = dim
        # Value stream
        layers.append(Dense(prev_dim, hidden_dims[-1], activation="relu"))
        layers.append(Dense(hidden_dims[-1], 1, activation="linear"))
        # Advantage stream
        layers.append(Dense(prev_dim, hidden_dims[-1], activation="relu"))
        layers.append(Dense(hidden_dims[-1], self.action_dim, activation="linear"))
        return NeuralNetwork(layers, learning_rate=lr)

    def select_action(self, state: np.ndarray, training: bool = True) -> int:
        if training and random.random() < self.epsilon:
            return random.randint(0, self.action_dim - 1)
        q_values = self.q_network.forward(state.reshape(1, -1))
        if self.dueling:
            q_values = self._combine_dueling(q_values)
        return int(np.argmax(q_values[0]))

    def _combine_dueling(self, raw_output: np.ndarray) -> np.ndarray:
        # Last layers are [value(1), advantage(action_dim)]
        value = raw_output[:, 0:1]
        advantage = raw_output[:, 1:]
        return value + advantage - np.mean(advantage, axis=-1, keepdims=True)

    def store_transition(self, transition: Transition) -> None:
        self.replay_buffer.push(transition)

    def train_step(self) -> float:
        if len(self.replay_buffer) < self.batch_size:
            return 0.0

        transitions, weights = self.replay_buffer.sample(self.batch_size)

        states = np.array([t.state for t in transitions], dtype=np.float32)
        actions = np.array([t.action for t in transitions], dtype=np.int32)
        rewards = np.array([t.reward for t in transitions], dtype=np.float32)
        next_states = np.array([t.next_state for t in transitions], dtype=np.float32)
        dones = np.array([t.done for t in transitions], dtype=np.float32)

        # Current Q values
        current_q = self.q_network.forward(states)
        current_q_taken = current_q[np.arange(len(actions)), actions]

        # Target Q values
        with np.errstate(over="ignore"):
            if self.double_dqn:
                best_actions = np.argmax(self.q_network.forward(next_states), axis=1)
                next_q = self.target_network.forward(next_states)
                next_q_taken = next_q[np.arange(len(best_actions)), best_actions]
            else:
                next_q = self.target_network.forward(next_states)
                next_q_taken = np.max(next_q, axis=1)

        target_q = rewards + self.gamma * next_q_taken * (1 - dones)

        loss, loss_grad = huber_loss(current_q_taken, target_q)

        # Backprop through Q-network
        full_grad = np.zeros_like(current_q)
        full_grad[np.arange(len(actions)), actions] = loss_grad
        self.q_network.backward(full_grad)
        self.q_network.update()

        self._step_count += 1
        if self._step_count % self.target_update_freq == 0:
            self.target_network.copy_from(self.q_network)

        self.epsilon = max(self.epsilon_end, self.epsilon * self.epsilon_decay)
        return loss

    def save(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)
        self.q_network.save(os.path.join(directory, "q_network.json"))
        self.target_network.save(os.path.join(directory, "target_network.json"))
        meta = {
            "epsilon": self.epsilon,
            "step_count": self._step_count,
            "state_dim": self.state_dim,
            "action_dim": self.action_dim,
        }
        with open(os.path.join(directory, "meta.json"), "w") as f:
            json.dump(meta, f)

    def load(self, directory: str) -> None:
        self.q_network.load(os.path.join(directory, "q_network.json"))
        self.target_network.load(os.path.join(directory, "target_network.json"))
        with open(os.path.join(directory, "meta.json"), "r") as f:
            meta = json.load(f)
        self.epsilon = meta["epsilon"]
        self._step_count = meta["step_count"]


# ---------------------------------------------------------------------------
# Policy Gradient Agent (REINFORCE with baseline)
# ---------------------------------------------------------------------------

class PolicyGradientAgent:
    """REINFORCE agent with optional baseline (actor-critic style)."""

    def __init__(
        self,
        state_dim: int,
        action_dim: int,
        hidden_dims: Optional[List[int]] = None,
        learning_rate: float = 0.001,
        gamma: float = 0.99,
        entropy_coeff: float = 0.01,
        value_coeff: float = 0.5,
        use_baseline: bool = True,
    ):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.gamma = gamma
        self.entropy_coeff = entropy_coeff
        self.value_coeff = value_coeff
        self.use_baseline = use_baseline

        dims = hidden_dims or [256, 128]

        # Policy network (outputs logits)
        policy_layers = []
        prev_dim = state_dim
        for dim in dims:
            policy_layers.append(Dense(prev_dim, dim, activation="relu"))
            prev_dim = dim
        policy_layers.append(Dense(prev_dim, action_dim, activation="linear"))
        self.policy_network = NeuralNetwork(policy_layers, learning_rate=learning_rate)

        # Value network (baseline)
        if use_baseline:
            value_layers = []
            prev_dim = state_dim
            for dim in dims:
                value_layers.append(Dense(prev_dim, dim, activation="relu"))
                prev_dim = dim
            value_layers.append(Dense(prev_dim, 1, activation="linear"))
            self.value_network = NeuralNetwork(value_layers, learning_rate=learning_rate)
        else:
            self.value_network = None

        self._episode_states: List[np.ndarray] = []
        self._episode_actions: List[int] = []
        self._episode_rewards: List[float] = []
        self._episode_log_probs: List[np.ndarray] = []

    def select_action(self, state: np.ndarray, training: bool = True) -> int:
        logits = self.policy_network.forward(state.reshape(1, -1))[0]
        if training:
            probs = self._softmax(logits)
            action = np.random.choice(self.action_dim, p=probs)
            self._episode_states.append(state.copy())
            self._episode_actions.append(action)
            self._episode_log_probs.append(np.log(probs[action] + 1e-8))
        else:
            action = int(np.argmax(logits))
        return action

    def store_reward(self, reward: float) -> None:
        self._episode_rewards.append(reward)

    def train_episode(self) -> float:
        if not self._episode_rewards:
            return 0.0

        # Compute discounted returns
        returns = self._compute_returns(self._episode_rewards)
        states = np.array(self._episode_states, dtype=np.float32)
        actions = np.array(self._episode_actions, dtype=np.int32)

        # Baseline values
        baselines = np.zeros(len(returns), dtype=np.float32)
        if self.use_baseline and self.value_network:
            baselines = self.value_network.forward(states).flatten()
            # Update value network
            value_loss_grad = 2.0 * (baselines - returns) / len(returns)
            value_grad = np.zeros((len(returns), 1), dtype=np.float32)
            value_grad[:, 0] = value_loss_grad
            self.value_network.backward(value_grad)
            self.value_network.update()

        advantages = returns - baselines
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)

        # Compute policy gradient
        total_loss = 0.0
        for i in range(len(self._episode_states)):
            state = self._episode_states[i].reshape(1, -1)
            logits = self.policy_network.forward(state)[0]
            probs = self._softmax(logits)

            grad = np.zeros(self.action_dim, dtype=np.float32)
            grad[actions[i]] = -advantages[i] / (probs[actions[i]] + 1e-8)

            # Entropy regularization
            entropy_grad = np.log(probs + 1e-8) + 1.0
            grad -= self.entropy_coeff * entropy_grad

            grad = grad.reshape(1, -1) / len(self._episode_states)
            self.policy_network.backward(grad)

            total_loss += -self._episode_log_probs[i] * advantages[i]

        self.policy_network.update()
        avg_loss = total_loss / len(self._episode_states)

        self._episode_states.clear()
        self._episode_actions.clear()
        self._episode_rewards.clear()
        self._episode_log_probs.clear()

        return float(avg_loss)

    def _compute_returns(self, rewards: List[float]) -> np.ndarray:
        returns = np.zeros(len(rewards), dtype=np.float32)
        running_return = 0.0
        for t in reversed(range(len(rewards))):
            running_return = rewards[t] + self.gamma * running_return
            returns[t] = running_return
        return returns

    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        e = np.exp(x - np.max(x))
        return e / e.sum()

    def save(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)
        self.policy_network.save(os.path.join(directory, "policy_network.json"))
        if self.value_network:
            self.value_network.save(os.path.join(directory, "value_network.json"))

    def load(self, directory: str) -> None:
        self.policy_network.load(os.path.join(directory, "policy_network.json"))
        if self.value_network:
            path = os.path.join(directory, "value_network.json")
            if os.path.exists(path):
                self.value_network.load(path)


# ---------------------------------------------------------------------------
# Actor-Critic Agent (A2C-style)
# ---------------------------------------------------------------------------

class ActorCriticAgent:
    """Advantage Actor-Critic (A2C) agent with shared feature layers."""

    def __init__(
        self,
        state_dim: int,
        action_dim: int,
        hidden_dims: Optional[List[int]] = None,
        actor_lr: float = 0.0003,
        critic_lr: float = 0.001,
        gamma: float = 0.99,
        entropy_coeff: float = 0.01,
        gae_lambda: float = 0.95,
    ):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.gamma = gamma
        self.entropy_coeff = entropy_coeff
        self.gae_lambda = gae_lambda

        dims = hidden_dims or [256, 128]

        # Actor (policy)
        actor_layers = []
        prev_dim = state_dim
        for dim in dims:
            actor_layers.append(Dense(prev_dim, dim, activation="relu"))
            prev_dim = dim
        actor_layers.append(Dense(prev_dim, action_dim, activation="linear"))
        self.actor = NeuralNetwork(actor_layers, learning_rate=actor_lr)

        # Critic (value function)
        critic_layers = []
        prev_dim = state_dim
        for dim in dims:
            critic_layers.append(Dense(prev_dim, dim, activation="relu"))
            prev_dim = dim
        critic_layers.append(Dense(prev_dim, 1, activation="linear"))
        self.critic = NeuralNetwork(critic_layers, learning_rate=critic_lr)

    def select_action(self, state: np.ndarray, training: bool = True) -> int:
        logits = self.actor.forward(state.reshape(1, -1))[0]
        if training:
            probs = self._softmax(logits)
            return int(np.random.choice(self.action_dim, p=probs))
        return int(np.argmax(logits))

    def get_value(self, state: np.ndarray) -> float:
        return float(self.critic.forward(state.reshape(1, -1))[0, 0])

    def train_batch(
        self,
        states: np.ndarray,
        actions: np.ndarray,
        rewards: np.ndarray,
        next_states: np.ndarray,
        dones: np.ndarray,
    ) -> Tuple[float, float]:
        """Train on a batch using GAE (Generalized Advantage Estimation)."""
        batch_size = len(states)

        values = self.critic.forward(states).flatten()
        next_values = self.critic.forward(next_states).flatten()

        # Compute GAE
        advantages = np.zeros(batch_size, dtype=np.float32)
        returns = np.zeros(batch_size, dtype=np.float32)
        gae = 0.0
        for t in reversed(range(batch_size)):
            if dones[t]:
                delta = rewards[t] - values[t]
                gae = delta
            else:
                delta = rewards[t] + self.gamma * next_values[t] - values[t]
                gae = delta + self.gamma * self.gae_lambda * gae
            advantages[t] = gae
            returns[t] = gae + values[t]

        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)

        # Update critic
        critic_grad = 2.0 * (values - returns) / batch_size
        critic_grad_full = critic_grad.reshape(-1, 1)
        self.critic.backward(critic_grad_full)
        self.critic.update()

        # Update actor
        all_logits = self.actor.forward(states)
        actor_grad = np.zeros_like(all_logits)
        for i in range(batch_size):
            probs = self._softmax(all_logits[i])
            grad = -advantages[i] / (probs[actions[i]] + 1e-8)
            actor_grad[i, actions[i]] = grad
            # Entropy regularization
            actor_grad[i] -= self.entropy_coeff * (np.log(probs + 1e-8) + 1.0)
        actor_grad /= batch_size
        self.actor.backward(actor_grad)
        self.actor.update()

        return float(np.mean((values - returns) ** 2)), float(-np.mean(advantages))

    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        e = np.exp(x - np.max(x))
        return e / e.sum()

    def save(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)
        self.actor.save(os.path.join(directory, "actor.json"))
        self.critic.save(os.path.join(directory, "critic.json"))

    def load(self, directory: str) -> None:
        self.actor.load(os.path.join(directory, "actor.json"))
        self.critic.load(os.path.join(directory, "critic.json"))


# ---------------------------------------------------------------------------
# Training Loop
# ---------------------------------------------------------------------------

class Trainer:
    """Orchestrates the training loop for any RL agent."""

    def __init__(
        self,
        agent: Any,
        environment: Any,
        num_episodes: int = 1000,
        max_steps_per_episode: int = 1000,
        eval_interval: int = 50,
        save_interval: int = 100,
        save_dir: str = "./checkpoints",
        early_stop_reward: Optional[float] = None,
        warmup_steps: int = 0,
        train_every: int = 1,
    ):
        self.agent = agent
        self.environment = environment
        self.num_episodes = num_episodes
        self.max_steps = max_steps_per_episode
        self.eval_interval = eval_interval
        self.save_interval = save_interval
        self.save_dir = save_dir
        self.early_stop_reward = early_stop_reward
        self.warmup_steps = warmup_steps
        self.train_every = train_every
        self._total_steps = 0
        self._episode_rewards: List[float] = []
        self._episode_losses: List[float] = []
        self._best_reward = float("-inf")

    def train(self) -> List[TrainingMetrics]:
        """Run the full training loop."""
        metrics_history: List[TrainingMetrics] = []
        logger.info("Starting training for %d episodes", self.num_episodes)

        for episode in range(1, self.num_episodes + 1):
            episode_start = time.time()
            state, _ = self.environment.reset() if hasattr(self.environment, "reset") else (self.environment.reset(), {})
            if isinstance(state, tuple):
                state = state[0]
            state = np.array(state, dtype=np.float32).flatten()

            total_reward = 0.0
            total_loss = 0.0
            loss_count = 0

            for step in range(self.max_steps):
                action = self.agent.select_action(state, training=True)

                step_result = self.environment.step(action)
                if len(step_result) == 5:
                    next_state, reward, terminated, truncated, info = step_result
                    done = terminated or truncated
                else:
                    next_state, reward, done, info = step_result

                next_state = np.array(next_state, dtype=np.float32).flatten()

                transition = Transition(
                    state=state, action=action, reward=reward,
                    next_state=next_state, done=done,
                )

                # Store and train
                if hasattr(self.agent, "store_transition"):
                    self.agent.store_transition(transition)

                if hasattr(self.agent, "store_reward"):
                    self.agent.store_reward(reward)

                self._total_steps += 1

                if self._total_steps > self.warmup_steps and self._total_steps % self.train_every == 0:
                    if hasattr(self.agent, "train_step"):
                        loss = self.agent.train_step()
                        if loss > 0:
                            total_loss += loss
                            loss_count += 1

                total_reward += reward
                state = next_state

                if done:
                    break

            # Episode-level training for policy gradient
            if hasattr(self.agent, "train_episode"):
                ep_loss = self.agent.train_episode()
                total_loss += ep_loss
                loss_count += 1

            avg_loss = total_loss / max(loss_count, 1)
            self._episode_rewards.append(total_reward)
            self._episode_losses.append(avg_loss)

            episode_time = time.time() - episode_start

            metrics = TrainingMetrics(
                episode=episode,
                total_reward=total_reward,
                avg_reward=np.mean(self._episode_rewards[-100:]),
                loss=avg_loss,
                epsilon=getattr(self.agent, "epsilon", 0.0),
                steps=step + 1,
                episode_time=episode_time,
            )
            metrics_history.append(metrics)

            if episode % 10 == 0:
                logger.info(
                    "Episode %d/%d | Reward: %.2f | Avg: %.2f | Loss: %.4f | Eps: %.3f | Steps: %d",
                    episode, self.num_episodes, total_reward, metrics.avg_reward,
                    avg_loss, metrics.epsilon, step + 1,
                )

            # Evaluation
            if episode % self.eval_interval == 0:
                eval_reward = self._evaluate()
                logger.info("Evaluation at episode %d: %.2f", episode, eval_reward)
                if eval_reward > self._best_reward:
                    self._best_reward = eval_reward
                    self.save(os.path.join(self.save_dir, "best"))

            # Periodic save
            if episode % self.save_interval == 0:
                self.save(os.path.join(self.save_dir, f"episode_{episode}"))

            # Early stopping
            if (self.early_stop_reward is not None
                    and metrics.avg_reward >= self.early_stop_reward):
                logger.info("Early stopping at episode %d (avg reward %.2f >= %.2f)",
                            episode, metrics.avg_reward, self.early_stop_reward)
                break

        self.save(os.path.join(self.save_dir, "final"))
        return metrics_history

    def _evaluate(self, num_episodes: int = 5) -> float:
        rewards = []
        for _ in range(num_episodes):
            state, _ = self.environment.reset() if hasattr(self.environment, "reset") else (self.environment.reset(), {})
            if isinstance(state, tuple):
                state = state[0]
            state = np.array(state, dtype=np.float32).flatten()
            total_reward = 0.0
            for _ in range(self.max_steps):
                action = self.agent.select_action(state, training=False)
                step_result = self.environment.step(action)
                if len(step_result) == 5:
                    next_state, reward, terminated, truncated, _ = step_result
                    done = terminated or truncated
                else:
                    next_state, reward, done, _ = step_result
                next_state = np.array(next_state, dtype=np.float32).flatten()
                total_reward += reward
                state = next_state
                if done:
                    break
            rewards.append(total_reward)
        return float(np.mean(rewards))

    def save(self, path: str) -> None:
        if hasattr(self.agent, "save"):
            self.agent.save(path)
            logger.info("Saved model to %s", path)

    def load(self, path: str) -> None:
        if hasattr(self.agent, "load"):
            self.agent.load(path)
            logger.info("Loaded model from %s", path)


# ---------------------------------------------------------------------------
# Browser Action Environment (simplified MDP)
# ---------------------------------------------------------------------------

class BrowserActionEnvironment:
    """
    A simplified MDP environment wrapping browser actions.
    States: feature vectors derived from page state.
    Actions: discrete browser action indices.
    """

    ACTION_SPACE = [
        "click", "type_text", "scroll_down", "scroll_up",
        "navigate_back", "navigate_forward", "wait", "screenshot",
        "hover", "select_option", "submit_form",
    ]

    def __init__(self, state_dim: int = 64, reward_fn: Optional[Callable] = None):
        self.state_dim = state_dim
        self.action_dim = len(self.ACTION_SPACE)
        self._reward_fn = reward_fn or self._default_reward
        self._current_state: Optional[np.ndarray] = None
        self._step_count = 0
        self._max_steps = 200

    def reset(self) -> Tuple[np.ndarray, Dict[str, Any]]:
        self._current_state = np.random.randn(self.state_dim).astype(np.float32) * 0.1
        self._step_count = 0
        return self._current_state, {"action_space": self.ACTION_SPACE}

    def step(self, action: int) -> Tuple[np.ndarray, float, bool, Dict[str, Any]]:
        self._step_count += 1
        # Simulate state transition
        noise = np.random.randn(self.state_dim).astype(np.float32) * 0.05
        action_effect = np.zeros(self.state_dim, dtype=np.float32)
        action_effect[action % self.state_dim] = 0.1
        self._current_state = self._current_state + action_effect + noise

        reward = self._reward_fn(self._current_state, action)
        done = self._step_count >= self._max_steps

        info = {
            "action_name": self.ACTION_SPACE[action],
            "step": self._step_count,
        }
        return self._current_state.copy(), reward, done, info

    @staticmethod
    def _default_reward(state: np.ndarray, action: int) -> float:
        # Simple shaping: reward for certain state patterns
        return float(np.tanh(np.sum(state[:4])) * 0.1 - 0.01)

    @property
    def observation_space_shape(self) -> Tuple[int]:
        return (self.state_dim,)

    @property
    def action_space_size(self) -> int:
        return self.action_dim
