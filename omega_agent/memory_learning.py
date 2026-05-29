"""
Memory & Learning - Complete memory system with advanced learning capabilities
"""

import asyncio
import json
import pickle
import hashlib
import time
import math
from typing import Optional, Dict, Any, List, Tuple, Set
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict
import random


class KnowledgeBase:
    """Store and retrieve knowledge"""

    def __init__(self, storage_dir: str = ".omega_knowledge"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True)

        self.facts: Dict[str, Dict[str, Any]] = {}
        self.relationships: Dict[str, List[Dict[str, str]]] = {}
        self.categories: Dict[str, Set[str]] = defaultdict(set)

        self._load()

    def _load(self):
        """Load knowledge from disk"""
        facts_file = self.storage_dir / "facts.json"
        if facts_file.exists():
            with open(facts_file, "r") as f:
                self.facts = json.load(f)

        rels_file = self.storage_dir / "relationships.json"
        if rels_file.exists():
            with open(rels_file, "r") as f:
                self.relationships = json.load(f)

        cats_file = self.storage_dir / "categories.json"
        if cats_file.exists():
            with open(cats_file, "r") as f:
                loaded = json.load(f)
                self.categories = defaultdict(set, {k: set(v) for k, v in loaded.items()})

    def _save(self):
        """Save knowledge to disk"""
        with open(self.storage_dir / "facts.json", "w") as f:
            json.dump(self.facts, f, indent=2)

        with open(self.storage_dir / "relationships.json", "w") as f:
            json.dump(self.relationships, f, indent=2)

        with open(self.storage_dir / "categories.json", "w") as f:
            json.dump({k: list(v) for k, v in self.categories.items()}, f, indent=2)

    def add_fact(
        self,
        key: str,
        value: Any,
        category: str = "general",
        confidence: float = 1.0,
        source: str = ""
    ):
        """Add a fact to the knowledge base"""
        self.facts[key] = {
            "value": value,
            "category": category,
            "confidence": confidence,
            "source": source,
            "created": datetime.now().isoformat(),
            "accessed": datetime.now().isoformat(),
            "access_count": 0,
        }

        self.categories[category].add(key)
        self._save()

    def get_fact(self, key: str) -> Optional[Any]:
        """Get a fact from the knowledge base"""
        if key in self.facts:
            self.facts[key]["accessed"] = datetime.now().isoformat()
            self.facts[key]["access_count"] += 1
            return self.facts[key]["value"]
        return None

    def add_relationship(self, source: str, target: str, relation: str):
        """Add a relationship between facts"""
        if source not in self.relationships:
            self.relationships[source] = []

        self.relationships[source].append({
            "target": target,
            "relation": relation,
        })
        self._save()

    def get_related(self, key: str, relation: Optional[str] = None) -> List[str]:
        """Get related facts"""
        if key not in self.relationships:
            return []

        related = []
        for rel in self.relationships[key]:
            if relation is None or rel["relation"] == relation:
                related.append(rel["target"])

        return related

    def search(self, query: str, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search for facts"""
        results = []
        query_lower = query.lower()

        for key, fact in self.facts.items():
            if category and fact["category"] != category:
                continue

            value_str = str(fact["value"]).lower()
            if query_lower in key.lower() or query_lower in value_str:
                results.append({
                    "key": key,
                    "value": fact["value"],
                    "confidence": fact["confidence"],
                    "category": fact["category"],
                })

        return results

    def get_by_category(self, category: str) -> List[Dict[str, Any]]:
        """Get all facts in a category"""
        results = []
        for key in self.categories.get(category, set()):
            if key in self.facts:
                results.append({
                    "key": key,
                    "value": self.facts[key]["value"],
                    "confidence": self.facts[key]["confidence"],
                })
        return results

    def prune(self, max_age_days: int = 30, min_access_count: int = 1):
        """Remove old or unused facts"""
        cutoff = datetime.now() - timedelta(days=max_age_days)
        to_remove = []

        for key, fact in self.facts.items():
            accessed = datetime.fromisoformat(fact["accessed"])
            if accessed < cutoff and fact["access_count"] < min_access_count:
                to_remove.append(key)

        for key in to_remove:
            del self.facts[key]
            for category in self.categories.values():
                category.discard(key)

        self._save()
        return len(to_remove)

    def export_data(self) -> Dict[str, Any]:
        """Export all knowledge"""
        return {
            "facts": self.facts,
            "relationships": self.relationships,
            "categories": {k: list(v) for k, v in self.categories.items()},
        }

    def import_data(self, data: Dict[str, Any]):
        """Import knowledge"""
        if "facts" in data:
            self.facts.update(data["facts"])
        if "relationships" in data:
            self.relationships.update(data["relationships"])
        if "categories" in data:
            for k, v in data["categories"].items():
                self.categories[k].update(v)
        self._save()


class MemoryPruner:
    """Prune old and irrelevant memories"""

    def __init__(self, max_memories: int = 10000):
        self.max_memories = max_memories

    def prune_memories(
        self,
        memories: List[Dict[str, Any]],
        strategy: str = "lru"
    ) -> List[Dict[str, Any]]:
        """Prune memories based on strategy"""
        if len(memories) <= self.max_memories:
            return memories

        if strategy == "lru":
            # Least Recently Used
            memories.sort(key=lambda m: m.get("accessed", ""), reverse=True)
            return memories[:self.max_memories]

        elif strategy == "lfu":
            # Least Frequently Used
            memories.sort(key=lambda m: m.get("access_count", 0), reverse=True)
            return memories[:self.max_memories]

        elif strategy == "confidence":
            # Keep highest confidence
            memories.sort(key=lambda m: m.get("confidence", 0), reverse=True)
            return memories[:self.max_memories]

        elif strategy == "hybrid":
            # Hybrid scoring
            for memory in memories:
                score = self._calculate_score(memory)
                memory["_prune_score"] = score

            memories.sort(key=lambda m: m.get("_prune_score", 0), reverse=True)
            return memories[:self.max_memories]

        return memories[:self.max_memories]

    def _calculate_score(self, memory: Dict[str, Any]) -> float:
        """Calculate prune score (higher = keep)"""
        score = 0

        # Recency
        accessed = memory.get("accessed", "")
        if accessed:
            try:
                access_time = datetime.fromisoformat(accessed)
                days_old = (datetime.now() - access_time).days
                score += max(0, 100 - days_old)
            except:
                pass

        # Frequency
        score += memory.get("access_count", 0) * 10

        # Confidence
        score += memory.get("confidence", 0.5) * 50

        return score


class ConfidenceTracker:
    """Track confidence levels for strategies"""

    def __init__(self):
        self.confidence_history: Dict[str, List[Tuple[float, bool]]] = {}

    def record(self, strategy: str, predicted: float, actual: bool):
        """Record confidence prediction and actual outcome"""
        if strategy not in self.confidence_history:
            self.confidence_history[strategy] = []

        self.confidence_history[strategy].append((predicted, actual))

    def get_confidence(self, strategy: str) -> float:
        """Get calibrated confidence for a strategy"""
        if strategy not in self.confidence_history:
            return 0.5

        history = self.confidence_history[strategy]
        if not history:
            return 0.5

        # Calculate calibration
        correct = sum(1 for pred, actual in history if (pred >= 0.5) == actual)
        return correct / len(history)

    def get_calibration(self, strategy: str, bucket_size: float = 0.1) -> Dict[str, float]:
        """Get confidence calibration buckets"""
        if strategy not in self.confidence_history:
            return {}

        buckets = defaultdict(lambda: {"total": 0, "correct": 0})

        for predicted, actual in self.confidence_history[strategy]:
            bucket = round(predicted / bucket_size) * bucket_size
            buckets[bucket]["total"] += 1
            if (predicted >= 0.5) == actual:
                buckets[bucket]["correct"] += 1

        return {
            bucket: data["correct"] / data["total"] if data["total"] > 0 else 0
            for bucket, data in buckets.items()
        }


class ABTester:
    """A/B testing for strategies"""

    def __init__(self):
        self.experiments: Dict[str, Dict[str, Any]] = {}
        self.results: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))

    def create_experiment(
        self,
        name: str,
        variants: List[str],
        traffic_split: Optional[Dict[str, float]] = None
    ):
        """Create an A/B test experiment"""
        if traffic_split is None:
            # Equal split
            split = 1.0 / len(variants)
            traffic_split = {v: split for v in variants}

        self.experiments[name] = {
            "variants": variants,
            "traffic_split": traffic_split,
            "created": datetime.now().isoformat(),
        }

    def get_variant(self, experiment_name: str, user_id: str) -> str:
        """Get variant for a user"""
        if experiment_name not in self.experiments:
            return "control"

        experiment = self.experiments[experiment_name]

        # Deterministic assignment based on user_id
        hash_val = int(hashlib.md5(f"{experiment_name}:{user_id}".encode()).hexdigest(), 16)
        random.seed(hash_val)

        variants = experiment["variants"]
        weights = [experiment["traffic_split"].get(v, 1.0) for v in variants]

        choice = random.choices(variants, weights=weights, k=1)[0]
        random.seed()  # Reset seed

        return choice

    def record_result(self, experiment_name: str, variant: str, metric: float):
        """Record a result for a variant"""
        self.results[experiment_name][variant].append(metric)

    def get_results(self, experiment_name: str) -> Dict[str, Dict[str, float]]:
        """Get experiment results"""
        if experiment_name not in self.results:
            return {}

        results = {}
        for variant, metrics in self.results[experiment_name].items():
            if metrics:
                results[variant] = {
                    "mean": sum(metrics) / len(metrics),
                    "min": min(metrics),
                    "max": max(metrics),
                    "count": len(metrics),
                }

        return results

    def get_winner(self, experiment_name: str, metric: str = "mean") -> Optional[str]:
        """Get the winning variant"""
        results = self.get_results(experiment_name)

        if not results:
            return None

        return max(results.items(), key=lambda x: x[1].get(metric, 0))[0]


class ReinforcementLearner:
    """Simple reinforcement learning for action selection"""

    def __init__(self, learning_rate: float = 0.1, discount_factor: float = 0.95):
        self.learning_rate = learning_rate
        self.discount_factor = discount_factor
        self.q_table: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self.state_history: List[Tuple[str, str]] = []

    def get_action(self, state: str, actions: List[str], exploration_rate: float = 0.1) -> str:
        """Choose an action using epsilon-greedy policy"""
        if random.random() < exploration_rate:
            return random.choice(actions)

        # Choose best action
        q_values = self.q_table[state]
        if not q_values:
            return random.choice(actions)

        return max(actions, key=lambda a: q_values.get(a, 0))

    def update(self, state: str, action: str, reward: float, next_state: str, next_actions: List[str]):
        """Update Q-values"""
        current_q = self.q_table[state][action]

        # Get max Q-value for next state
        next_q = max(
            (self.q_table[next_state].get(a, 0) for a in next_actions),
            default=0
        )

        # Q-learning update
        new_q = current_q + self.learning_rate * (
            reward + self.discount_factor * next_q - current_q
        )

        self.q_table[state][action] = new_q
        self.state_history.append((state, action))

    def get_policy(self, state: str, actions: List[str]) -> Dict[str, float]:
        """Get action probabilities"""
        q_values = self.q_table[state]
        if not q_values:
            return {a: 1.0 / len(actions) for a in actions}

        # Softmax
        values = [q_values.get(a, 0) for a in actions]
        max_val = max(values)
        exp_values = [math.exp(v - max_val) for v in values]
        total = sum(exp_values)

        return {a: ev / total for a, ev in zip(actions, exp_values)}


class TransferLearner:
    """Transfer learning across domains"""

    def __init__(self):
        self.domain_knowledge: Dict[str, Dict[str, Any]] = {}
        self.shared_patterns: List[Dict[str, Any]] = []

    def learn_from_domain(self, domain: str, knowledge: Dict[str, Any]):
        """Learn from a specific domain"""
        self.domain_knowledge[domain] = {
            "knowledge": knowledge,
            "learned_at": datetime.now().isoformat(),
        }

        # Extract transferable patterns
        self._extract_patterns(domain, knowledge)

    def _extract_patterns(self, domain: str, knowledge: Dict[str, Any]):
        """Extract patterns that can transfer across domains"""
        # Look for common patterns
        if "selectors" in knowledge:
            for selector_info in knowledge["selectors"]:
                pattern = {
                    "type": "selector",
                    "pattern": selector_info.get("pattern"),
                    "domain": domain,
                    "success_rate": selector_info.get("success_rate", 0.5),
                }
                self.shared_patterns.append(pattern)

        if "workflows" in knowledge:
            for workflow in knowledge["workflows"]:
                pattern = {
                    "type": "workflow",
                    "pattern": workflow.get("steps"),
                    "domain": domain,
                    "success_rate": workflow.get("success_rate", 0.5),
                }
                self.shared_patterns.append(pattern)

    def apply_to_domain(self, target_domain: str) -> Dict[str, Any]:
        """Apply learned knowledge to a new domain"""
        applicable = {
            "patterns": [],
            "suggestions": [],
        }

        for pattern in self.shared_patterns:
            # Check if pattern might apply
            if pattern["success_rate"] > 0.6:
                applicable["patterns"].append(pattern)

        # Generate suggestions based on similar domains
        for domain, knowledge in self.domain_knowledge.items():
            if domain != target_domain:
                similarity = self._calculate_domain_similarity(domain, target_domain)
                if similarity > 0.5:
                    applicable["suggestions"].append({
                        "source_domain": domain,
                        "similarity": similarity,
                        "knowledge": knowledge["knowledge"],
                    })

        return applicable

    def _calculate_domain_similarity(self, domain1: str, domain2: str) -> float:
        """Calculate similarity between domains"""
        # Simple string similarity
        words1 = set(domain1.lower().split())
        words2 = set(domain2.lower().split())

        if not words1 or not words2:
            return 0.0

        intersection = words1 & words2
        union = words1 | words2

        return len(intersection) / len(union)


class AnomalyDetector:
    """Detect anomalies in behavior"""

    def __init__(self, window_size: int = 100):
        self.window_size = window_size
        self.history: List[Dict[str, Any]] = []
        self.baselines: Dict[str, Dict[str, float]] = {}

    def record(self, metrics: Dict[str, float]):
        """Record metrics"""
        self.history.append({
            "metrics": metrics,
            "timestamp": datetime.now().isoformat(),
        })

        if len(self.history) > self.window_size:
            self.history = self.history[-self.window_size:]

        self._update_baselines()

    def _update_baselines(self):
        """Update baseline statistics"""
        if len(self.history) < 10:
            return

        metric_values = defaultdict(list)
        for entry in self.history:
            for key, value in entry["metrics"].items():
                metric_values[key].append(value)

        for key, values in metric_values.items():
            mean = sum(values) / len(values)
            std = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
            self.baselines[key] = {"mean": mean, "std": std}

    def detect_anomaly(self, metrics: Dict[str, float], threshold: float = 2.0) -> List[str]:
        """Detect anomalies in metrics"""
        anomalies = []

        for key, value in metrics.items():
            if key in self.baselines:
                baseline = self.baselines[key]
                z_score = abs(value - baseline["mean"]) / max(baseline["std"], 0.001)

                if z_score > threshold:
                    anomalies.append(f"{key}: {value:.2f} (z-score: {z_score:.2f})")

        return anomalies

    def is_anomalous(self, metrics: Dict[str, float], threshold: float = 2.0) -> bool:
        """Check if metrics are anomalous"""
        return len(self.detect_anomaly(metrics, threshold)) > 0


class PerformanceMetrics:
    """Track performance metrics"""

    def __init__(self):
        self.metrics: Dict[str, List[Tuple[float, datetime]]] = defaultdict(list)

    def record(self, metric_name: str, value: float):
        """Record a metric value"""
        self.metrics[metric_name].append((value, datetime.now()))

    def get_stats(self, metric_name: str, window_minutes: int = 60) -> Dict[str, float]:
        """Get statistics for a metric"""
        if metric_name not in self.metrics:
            return {}

        cutoff = datetime.now() - timedelta(minutes=window_minutes)
        recent = [v for v, t in self.metrics[metric_name] if t > cutoff]

        if not recent:
            return {}

        return {
            "mean": sum(recent) / len(recent),
            "min": min(recent),
            "max": max(recent),
            "count": len(recent),
            "std": (sum((v - sum(recent)/len(recent))**2 for v in recent) / len(recent)) ** 0.5,
        }

    def get_trend(self, metric_name: str, window_minutes: int = 60) -> str:
        """Get trend direction"""
        stats = self.get_stats(metric_name, window_minutes)

        if not stats or stats["count"] < 2:
            return "unknown"

        # Compare first half to second half
        values = [v for v, t in self.metrics[metric_name]]
        mid = len(values) // 2
        first_half = values[:mid]
        second_half = values[mid:]

        if not first_half or not second_half:
            return "unknown"

        first_mean = sum(first_half) / len(first_half)
        second_mean = sum(second_half) / len(second_half)

        if second_mean > first_mean * 1.1:
            return "improving"
        elif second_mean < first_mean * 0.9:
            return "declining"
        else:
            return "stable"

    def get_all_stats(self, window_minutes: int = 60) -> Dict[str, Dict[str, float]]:
        """Get stats for all metrics"""
        return {
            name: self.get_stats(name, window_minutes)
            for name in self.metrics
        }


class MemoryExporter:
    """Export and import memory data"""

    @staticmethod
    def export_json(memory_data: Dict[str, Any], filepath: str):
        """Export memory to JSON file"""
        with open(filepath, "w") as f:
            json.dump(memory_data, f, indent=2, default=str)

    @staticmethod
    def import_json(filepath: str) -> Dict[str, Any]:
        """Import memory from JSON file"""
        with open(filepath, "r") as f:
            return json.load(f)

    @staticmethod
    def export_pickle(memory_data: Any, filepath: str):
        """Export memory to pickle file"""
        with open(filepath, "wb") as f:
            pickle.dump(memory_data, f)

    @staticmethod
    def import_pickle(filepath: str) -> Any:
        """Import memory from pickle file"""
        with open(filepath, "rb") as f:
            return pickle.load(f)

    @staticmethod
    def export_markdown(memory_data: Dict[str, Any], filepath: str):
        """Export memory to markdown file"""
        with open(filepath, "w") as f:
            f.write("# Memory Export\n\n")
            f.write(f"Exported: {datetime.now().isoformat()}\n\n")

            if "facts" in memory_data:
                f.write("## Facts\n\n")
                for key, fact in memory_data["facts"].items():
                    f.write(f"- **{key}**: {fact.get('value', 'N/A')}\n")
                f.write("\n")

            if "strategies" in memory_data:
                f.write("## Strategies\n\n")
                for task, strategies in memory_data["strategies"].items():
                    f.write(f"### {task}\n\n")
                    for strategy in strategies:
                        f.write(f"- {strategy.get('action', 'N/A')}: {strategy.get('description', 'N/A')}\n")
                    f.write("\n")


class MemoryLearning:
    """
    Complete memory and learning system
    """

    def __init__(self, storage_dir: str = ".omega_memory"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True)

        # Components
        self.knowledge_base = KnowledgeBase(str(self.storage_dir / "knowledge"))
        self.memory_pruner = MemoryPruner()
        self.confidence_tracker = ConfidenceTracker()
        self.ab_tester = ABTester()
        self.rl_learner = ReinforcementLearner()
        self.transfer_learner = TransferLearner()
        self.anomaly_detector = AnomalyDetector()
        self.performance_metrics = PerformanceMetrics()
        self.exporter = MemoryExporter()

        # Memory stores
        self.successful_strategies: Dict[str, List[Dict]] = {}
        self.failed_strategies: Dict[str, List[Dict]] = {}
        self.interaction_history: List[Dict[str, Any]] = []

        self._load()

    def _load(self):
        """Load memory from disk"""
        try:
            success_file = self.storage_dir / "successful_strategies.json"
            if success_file.exists():
                with open(success_file, "r") as f:
                    self.successful_strategies = json.load(f)

            fail_file = self.storage_dir / "failed_strategies.json"
            if fail_file.exists():
                with open(fail_file, "r") as f:
                    self.failed_strategies = json.load(f)

            history_file = self.storage_dir / "interaction_history.json"
            if history_file.exists():
                with open(history_file, "r") as f:
                    self.interaction_history = json.load(f)
        except Exception as e:
            print(f"Error loading memory: {e}")

    def _save(self):
        """Save memory to disk"""
        try:
            with open(self.storage_dir / "successful_strategies.json", "w") as f:
                json.dump(self.successful_strategies, f, indent=2)

            with open(self.storage_dir / "failed_strategies.json", "w") as f:
                json.dump(self.failed_strategies, f, indent=2)

            with open(self.storage_dir / "interaction_history.json", "w") as f:
                json.dump(self.interaction_history[-10000:], f, indent=2)
        except Exception as e:
            print(f"Error saving memory: {e}")

    def record_success(self, task: str, action: str, params: Dict[str, Any], result: Any):
        """Record a successful action"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "task": task,
            "action": action,
            "params": params,
            "result": str(result)[:500],
        }

        if task not in self.successful_strategies:
            self.successful_strategies[task] = []
        self.successful_strategies[task].append(entry)

        self.interaction_history.append({"type": "success", **entry})

        # Record performance
        self.performance_metrics.record(f"success_{action}", 1.0)

        self._save()

    def record_failure(self, task: str, action: str, params: Dict[str, Any], error: str):
        """Record a failed action"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "task": task,
            "action": action,
            "params": params,
            "error": error,
        }

        if task not in self.failed_strategies:
            self.failed_strategies[task] = []
        self.failed_strategies[task].append(entry)

        self.interaction_history.append({"type": "failure", **entry})

        # Record performance
        self.performance_metrics.record(f"failure_{action}", 1.0)

        self._save()

    def get_best_strategy(self, task: str) -> Optional[Dict[str, Any]]:
        """Get the best strategy for a task"""
        strategies = self.successful_strategies.get(task, [])
        if not strategies:
            return None

        # Count by action
        action_counts: Dict[str, int] = {}
        for s in strategies:
            action = s.get("action", "unknown")
            action_counts[action] = action_counts.get(action, 0) + 1

        best_action = max(action_counts.items(), key=lambda x: x[1])[0]

        for s in reversed(strategies):
            if s.get("action") == best_action:
                return s

        return strategies[-1]

    def get_stats(self) -> Dict[str, Any]:
        """Get memory statistics"""
        return {
            "total_successful": sum(len(v) for v in self.successful_strategies.values()),
            "total_failed": sum(len(v) for v in self.failed_strategies.values()),
            "history_size": len(self.interaction_history),
            "knowledge_facts": len(self.knowledge_base.facts),
            "performance_metrics": self.performance_metrics.get_all_stats(),
        }

    def prune(self):
        """Prune old memories"""
        # Prune strategies
        for task in list(self.successful_strategies.keys()):
            self.successful_strategies[task] = self.memory_pruner.prune_memories(
                self.successful_strategies[task]
            )

        for task in list(self.failed_strategies.keys()):
            self.failed_strategies[task] = self.memory_pruner.prune_memories(
                self.failed_strategies[task]
            )

        # Prune knowledge base
        self.knowledge_base.prune()

        self._save()

    def export_all(self, filepath: str):
        """Export all memory data"""
        data = {
            "successful_strategies": self.successful_strategies,
            "failed_strategies": self.failed_strategies,
            "interaction_history": self.interaction_history,
            "knowledge": self.knowledge_base.export_data(),
            "exported_at": datetime.now().isoformat(),
        }

        self.exporter.export_json(data, filepath)

    def import_all(self, filepath: str):
        """Import memory data"""
        data = self.exporter.import_json(filepath)

        if "successful_strategies" in data:
            self.successful_strategies.update(data["successful_strategies"])
        if "failed_strategies" in data:
            self.failed_strategies.update(data["failed_strategies"])
        if "interaction_history" in data:
            self.interaction_history.extend(data["interaction_history"])
        if "knowledge" in data:
            self.knowledge_base.import_data(data["knowledge"])

        self._save()
