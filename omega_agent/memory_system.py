"""
Memory System - Stores and retrieves learned patterns and strategies
"""

import json
import os
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path


class MemorySystem:
    """
    Stores learned patterns, successful strategies, and interaction history.
    Enables the agent to learn and improve over time.
    """

    def __init__(self, memory_dir: str = ".omega_memory"):
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(exist_ok=True)

        # Memory stores
        self.successful_strategies: Dict[str, List[Dict]] = {}
        self.failed_strategies: Dict[str, List[Dict]] = {}
        self.captcha_solutions: Dict[str, Dict] = {}
        self.site_patterns: Dict[str, Dict] = {}
        self.interaction_history: List[Dict] = []

        # Load existing memory
        self._load_memory()

    def _load_memory(self):
        """Load memory from disk"""
        try:
            # Load successful strategies
            success_file = self.memory_dir / "successful_strategies.json"
            if success_file.exists():
                with open(success_file, "r") as f:
                    self.successful_strategies = json.load(f)

            # Load failed strategies
            fail_file = self.memory_dir / "failed_strategies.json"
            if fail_file.exists():
                with open(fail_file, "r") as f:
                    self.failed_strategies = json.load(f)

            # Load CAPTCHA solutions
            captcha_file = self.memory_dir / "captcha_solutions.json"
            if captcha_file.exists():
                with open(captcha_file, "r") as f:
                    self.captcha_solutions = json.load(f)

            # Load site patterns
            patterns_file = self.memory_dir / "site_patterns.json"
            if patterns_file.exists():
                with open(patterns_file, "r") as f:
                    self.site_patterns = json.load(f)

            # Load interaction history
            history_file = self.memory_dir / "interaction_history.json"
            if history_file.exists():
                with open(history_file, "r") as f:
                    self.interaction_history = json.load(f)

        except Exception as e:
            print(f"Error loading memory: {e}")

    def _save_memory(self):
        """Save memory to disk"""
        try:
            # Save successful strategies
            with open(self.memory_dir / "successful_strategies.json", "w") as f:
                json.dump(self.successful_strategies, f, indent=2)

            # Save failed strategies
            with open(self.memory_dir / "failed_strategies.json", "w") as f:
                json.dump(self.failed_strategies, f, indent=2)

            # Save CAPTCHA solutions
            with open(self.memory_dir / "captcha_solutions.json", "w") as f:
                json.dump(self.captcha_solutions, f, indent=2)

            # Save site patterns
            with open(self.memory_dir / "site_patterns.json", "w") as f:
                json.dump(self.site_patterns, f, indent=2)

            # Save interaction history (keep last 1000)
            with open(self.memory_dir / "interaction_history.json", "w") as f:
                json.dump(self.interaction_history[-1000:], f, indent=2)

        except Exception as e:
            print(f"Error saving memory: {e}")

    def record_success(self, task: str, action: str, params: Dict[str, Any], result: Any):
        """Record a successful action"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "task": task,
            "action": action,
            "params": params,
            "result": str(result)[:500]  # Limit result size
        }

        if task not in self.successful_strategies:
            self.successful_strategies[task] = []

        self.successful_strategies[task].append(entry)

        # Also record in history
        self.interaction_history.append({
            "type": "success",
            **entry
        })

        self._save_memory()

    def record_failure(self, task: str, action: str, params: Dict[str, Any], error: str):
        """Record a failed action"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "task": task,
            "action": action,
            "params": params,
            "error": error
        }

        if task not in self.failed_strategies:
            self.failed_strategies[task] = []

        self.failed_strategies[task].append(entry)

        # Also record in history
        self.interaction_history.append({
            "type": "failure",
            **entry
        })

        self._save_memory()

    def record_captcha_success(self, url: str, captcha_type: str, solution_method: str):
        """Record a successful CAPTCHA solution"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "url": url,
            "captcha_type": captcha_type,
            "solution_method": solution_method
        }

        self.captcha_solutions[url] = entry
        self._save_memory()

    def record_site_pattern(self, domain: str, patterns: Dict[str, Any]):
        """Record patterns for a specific site"""
        self.site_patterns[domain] = {
            "timestamp": datetime.now().isoformat(),
            "patterns": patterns
        }
        self._save_memory()

    def get_successful_strategies(self, task: str) -> List[Dict[str, Any]]:
        """Get successful strategies for a task"""
        return self.successful_strategies.get(task, [])

    def get_failed_strategies(self, task: str) -> List[Dict[str, Any]]:
        """Get failed strategies for a task"""
        return self.failed_strategies.get(task, [])

    def get_captcha_solution(self, url: str) -> Optional[Dict[str, Any]]:
        """Get CAPTCHA solution for a URL"""
        return self.captcha_solutions.get(url)

    def get_site_patterns(self, domain: str) -> Optional[Dict[str, Any]]:
        """Get patterns for a specific site"""
        return self.site_patterns.get(domain)

    def get_best_strategy(self, task: str) -> Optional[Dict[str, Any]]:
        """Get the most successful strategy for a task"""
        strategies = self.get_successful_strategies(task)

        if not strategies:
            return None

        # Count success by action type
        action_counts: Dict[str, int] = {}
        for strategy in strategies:
            action = strategy.get("action", "unknown")
            action_counts[action] = action_counts.get(action, 0) + 1

        # Get most common successful action
        best_action = max(action_counts.items(), key=lambda x: x[1])[0]

        # Return the most recent strategy with that action
        for strategy in reversed(strategies):
            if strategy.get("action") == best_action:
                return strategy

        return strategies[-1]

    def should_retry(self, task: str, action: str, params: Dict[str, Any]) -> bool:
        """Determine if we should retry a failed action"""
        failures = self.get_failed_strategies(task)

        # Count failures for this specific action
        failure_count = sum(
            1 for f in failures
            if f.get("action") == action and f.get("params") == params
        )

        # Don't retry if failed more than 3 times
        return failure_count < 3

    def get_similar_tasks(self, task: str, limit: int = 5) -> List[str]:
        """Get similar tasks from history"""
        task_lower = task.lower()
        similar = []

        for recorded_task in self.successful_strategies.keys():
            # Simple similarity check
            if any(word in recorded_task.lower() for word in task_lower.split()):
                similar.append(recorded_task)

        return similar[:limit]

    def get_stats(self) -> Dict[str, Any]:
        """Get memory statistics"""
        return {
            "total_successful": sum(len(v) for v in self.successful_strategies.values()),
            "total_failed": sum(len(v) for v in self.failed_strategies.values()),
            "captcha_solutions": len(self.captcha_solutions),
            "sites_learned": len(self.site_patterns),
            "history_size": len(self.interaction_history)
        }

    def clear_memory(self):
        """Clear all memory"""
        self.successful_strategies = {}
        self.failed_strategies = {}
        self.captcha_solutions = {}
        self.site_patterns = {}
        self.interaction_history = []

        # Remove files
        for file in self.memory_dir.glob("*.json"):
            file.unlink()
