"""
Learning Engine - Enables the agent to learn and improve from interactions
"""

import json
from typing import Dict, Any, List, Optional
from datetime import datetime
from collections import defaultdict

from .memory_system import MemorySystem


class LearningEngine:
    """
    Learns from interactions and improves agent performance over time.
    Identifies patterns, optimizes strategies, and adapts to new situations.
    """

    def __init__(self, memory: MemorySystem):
        self.memory = memory
        self.pattern_cache: Dict[str, Any] = {}
        self.strategy_scores: Dict[str, float] = defaultdict(lambda: 0.5)

    async def record_success(self, step: Dict[str, Any], result: Any):
        """Record and learn from a successful action"""
        action = step.get("action", "unknown")
        params = step.get("params", {})
        task = step.get("task", "general")

        # Record in memory
        self.memory.record_success(task, action, params, result)

        # Update strategy score
        strategy_key = f"{action}:{json.dumps(params, sort_keys=True)}"
        self.strategy_scores[strategy_key] = min(
            1.0,
            self.strategy_scores[strategy_key] + 0.1
        )

        # Learn patterns
        await self._learn_pattern(task, action, params, success=True)

    async def record_failure(self, step: Dict[str, Any], error: str):
        """Record and learn from a failed action"""
        action = step.get("action", "unknown")
        params = step.get("params", {})
        task = step.get("task", "general")

        # Record in memory
        self.memory.record_failure(task, action, params, error)

        # Update strategy score
        strategy_key = f"{action}:{json.dumps(params, sort_keys=True)}"
        self.strategy_scores[strategy_key] = max(
            0.0,
            self.strategy_scores[strategy_key] - 0.15
        )

        # Learn patterns
        await self._learn_pattern(task, action, params, success=False)

    async def record_captcha_success(self, url: str):
        """Record a successful CAPTCHA solve"""
        self.memory.record_captcha_success(url, "unknown", "auto")

    async def _learn_pattern(
        self,
        task: str,
        action: str,
        params: Dict[str, Any],
        success: bool
    ):
        """Learn patterns from interactions"""
        # Extract domain from task/params
        domain = self._extract_domain(task, params)

        if domain:
            # Get existing patterns for this domain
            patterns = self.memory.get_site_patterns(domain) or {"patterns": {}}

            # Update patterns
            if action not in patterns["patterns"]:
                patterns["patterns"][action] = {
                    "success_count": 0,
                    "failure_count": 0,
                    "successful_params": [],
                    "failed_params": []
                }

            action_pattern = patterns["patterns"][action]

            if success:
                action_pattern["success_count"] += 1
                action_pattern["successful_params"].append(params)
                # Keep only last 10 successful params
                action_pattern["successful_params"] = action_pattern["successful_params"][-10:]
            else:
                action_pattern["failure_count"] += 1
                action_pattern["failed_params"].append(params)
                # Keep only last 10 failed params
                action_pattern["failed_params"] = action_pattern["failed_params"][-10:]

            # Save updated patterns
            self.memory.record_site_pattern(domain, patterns["patterns"])

    def _extract_domain(self, task: str, params: Dict[str, Any]) -> Optional[str]:
        """Extract domain from task or params"""
        import re

        # Try to find URL in task
        url_match = re.search(r'https?://([^/\s]+)', task)
        if url_match:
            return url_match.group(1)

        # Try to find URL in params
        for value in params.values():
            if isinstance(value, str):
                url_match = re.search(r'https?://([^/\s]+)', value)
                if url_match:
                    return url_match.group(1)

        return None

    def get_best_strategy(self, task: str) -> Optional[Dict[str, Any]]:
        """Get the best strategy for a task based on learning"""
        # Check memory for successful strategies
        strategy = self.memory.get_best_strategy(task)

        if strategy:
            return strategy

        # Check similar tasks
        similar_tasks = self.memory.get_similar_tasks(task)

        for similar_task in similar_tasks:
            strategy = self.memory.get_best_strategy(similar_task)
            if strategy:
                return strategy

        return None

    def should_retry(self, task: str, action: str, params: Dict[str, Any]) -> bool:
        """Determine if we should retry a failed action"""
        return self.memory.should_retry(task, action, params)

    def get_strategy_score(self, action: str, params: Dict[str, Any]) -> float:
        """Get the score for a specific strategy"""
        strategy_key = f"{action}:{json.dumps(params, sort_keys=True)}"
        return self.strategy_scores.get(strategy_key, 0.5)

    def suggest_alternative(self, task: str, failed_action: str) -> Optional[Dict[str, Any]]:
        """Suggest an alternative strategy when one fails"""
        # Get failed strategies for this task
        failures = self.memory.get_failed_strategies(task)

        # Find what hasn't been tried
        tried_actions = {f.get("action") for f in failures}

        # Common alternatives
        alternatives = {
            "click": ["fill", "press", "navigate"],
            "fill": ["click", "type", "press"],
            "navigate": ["click", "fill"],
            "scroll": ["click", "wait"],
        }

        possible_alternatives = alternatives.get(failed_action, [])

        for alt_action in possible_alternatives:
            if alt_action not in tried_actions:
                return {
                    "action": alt_action,
                    "reason": f"Alternative to failed {failed_action}"
                }

        return None

    def get_learning_stats(self) -> Dict[str, Any]:
        """Get learning statistics"""
        memory_stats = self.memory.get_stats()

        return {
            **memory_stats,
            "strategy_scores_count": len(self.strategy_scores),
            "average_strategy_score": (
                sum(self.strategy_scores.values()) / len(self.strategy_scores)
                if self.strategy_scores else 0
            ),
            "top_strategies": self._get_top_strategies(10)
        }

    def _get_top_strategies(self, limit: int) -> List[Dict[str, Any]]:
        """Get top performing strategies"""
        sorted_strategies = sorted(
            self.strategy_scores.items(),
            key=lambda x: x[1],
            reverse=True
        )

        return [
            {"strategy": key, "score": score}
            for key, score in sorted_strategies[:limit]
        ]

    def analyze_patterns(self) -> Dict[str, Any]:
        """Analyze learned patterns for insights"""
        insights = {
            "common_failures": self._analyze_common_failures(),
            "success_factors": self._analyze_success_factors(),
            "domain_expertise": self._analyze_domain_expertise()
        }

        return insights

    def _analyze_common_failures(self) -> List[Dict[str, Any]]:
        """Analyze common failure patterns"""
        failure_counts: Dict[str, int] = {}

        for task, failures in self.memory.failed_strategies.items():
            for failure in failures:
                action = failure.get("action", "unknown")
                failure_counts[action] = failure_counts.get(action, 0) + 1

        sorted_failures = sorted(
            failure_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )

        return [
            {"action": action, "count": count}
            for action, count in sorted_failures[:5]
        ]

    def _analyze_success_factors(self) -> List[Dict[str, Any]]:
        """Analyze what leads to success"""
        success_counts: Dict[str, int] = {}

        for task, successes in self.memory.successful_strategies.items():
            for success in successes:
                action = success.get("action", "unknown")
                success_counts[action] = success_counts.get(action, 0) + 1

        sorted_successes = sorted(
            success_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )

        return [
            {"action": action, "count": count}
            for action, count in sorted_successes[:5]
        ]

    def _analyze_domain_expertise(self) -> Dict[str, int]:
        """Analyze which domains the agent has expertise in"""
        domain_counts: Dict[str, int] = {}

        for domain, patterns in self.memory.site_patterns.items():
            total = sum(
                p.get("success_count", 0) + p.get("failure_count", 0)
                for p in patterns.get("patterns", {}).values()
            )
            domain_counts[domain] = total

        return dict(sorted(
            domain_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10])
