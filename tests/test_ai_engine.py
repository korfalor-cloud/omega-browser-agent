"""
Tests for AI Engine module.

Covers: ModelManager, ContextManager, GoalDecomposer, ConfidenceScorer,
RiskAssessor, ErrorRecovery, SuccessPredictor, ProgressTracker,
ChainOfThought, FewShotLearner, MultiAgentCoordinator, and AIEngine.
"""

import asyncio
import json
import time
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from omega_agent.ai_engine import (
    AIEngine,
    AIModel,
    AnthropicModel,
    ChainOfThought,
    ConfidenceScorer,
    ContextManager,
    ErrorRecovery,
    FewShotLearner,
    GoalDecomposer,
    ModelManager,
    MultiAgentCoordinator,
    OpenAIModel,
    PageState,
    ProgressTracker,
    RiskAssessor,
    SuccessPredictor,
    Task,
    TaskDelegator,
    TaskStep,
    TaskStatus,
    VisualUnderstanding,
)


# ===========================================================================
# ModelManager tests
# ===========================================================================

class TestModelManager:
    """Tests for ModelManager."""

    def test_add_model(self, model_manager: ModelManager, fake_model):
        assert "fake" in model_manager.models
        assert model_manager.primary_model == "fake"

    def test_add_model_with_primary_flag(self):
        mm = ModelManager()
        m1 = MagicMock(spec=AIModel)
        m2 = MagicMock(spec=AIModel)
        mm.add_model("a", m1)
        mm.add_model("b", m2, is_primary=True)
        assert mm.primary_model == "b"

    def test_fallback_order_includes_all_models(self):
        mm = ModelManager()
        m1 = MagicMock(spec=AIModel)
        m2 = MagicMock(spec=AIModel)
        mm.add_model("a", m1)
        mm.add_model("b", m2)
        assert "a" in mm.fallback_order
        assert "b" in mm.fallback_order

    @pytest.mark.asyncio
    async def test_generate_uses_model(self, model_manager: ModelManager, fake_model):
        result = await model_manager.generate("test prompt")
        assert result != ""
        assert len(fake_model.call_log) == 1

    @pytest.mark.asyncio
    async def test_generate_fallback_on_failure(self):
        mm = ModelManager()
        failing_model = MagicMock(spec=AIModel)
        failing_model.generate = AsyncMock(side_effect=Exception("API error"))
        working_model = MagicMock(spec=AIModel)
        working_model.generate = AsyncMock(return_value="success")

        mm.add_model("failing", failing_model)
        mm.add_model("working", working_model)

        result = await mm.generate("test")
        assert result == "success"

    @pytest.mark.asyncio
    async def test_generate_returns_empty_when_all_fail(self):
        mm = ModelManager()
        failing_model = MagicMock(spec=AIModel)
        failing_model.generate = AsyncMock(side_effect=Exception("error"))
        mm.add_model("failing", failing_model)

        result = await mm.generate("test")
        assert result == ""

    @pytest.mark.asyncio
    async def test_analyze_image_with_fallback(self):
        mm = ModelManager()
        m1 = MagicMock(spec=AIModel)
        m1.analyze_image = AsyncMock(side_effect=Exception("error"))
        m2 = MagicMock(spec=AIModel)
        m2.analyze_image = AsyncMock(return_value="image analysis")

        mm.add_model("m1", m1)
        mm.add_model("m2", m2)

        result = await mm.analyze_image("base64data", "describe this")
        assert result == "image analysis"

    @pytest.mark.asyncio
    async def test_analyze_image_returns_empty_on_all_failure(self):
        mm = ModelManager()
        m1 = MagicMock(spec=AIModel)
        m1.analyze_image = AsyncMock(side_effect=Exception("error"))
        mm.add_model("m1", m1)

        result = await mm.analyze_image("base64data", "describe")
        assert result == ""


# ===========================================================================
# ContextManager tests
# ===========================================================================

class TestContextManager:
    """Tests for ContextManager."""

    def test_init(self):
        cm = ContextManager(max_history=5)
        assert cm.max_history == 5
        assert cm.history == []

    def test_add_interaction(self):
        cm = ContextManager()
        cm.add_interaction("user", "hello")
        assert len(cm.history) == 1
        assert cm.history[0]["role"] == "user"
        assert cm.history[0]["content"] == "hello"

    def test_add_interaction_with_metadata(self):
        cm = ContextManager()
        cm.add_interaction("user", "test", {"key": "value"})
        assert cm.history[0]["metadata"] == {"key": "value"}

    def test_history_trimming(self):
        cm = ContextManager(max_history=3)
        for i in range(5):
            cm.add_interaction("user", f"msg_{i}")
        assert len(cm.history) == 3
        assert cm.history[0]["content"] == "msg_2"

    def test_update_page_context(self, sample_page_state):
        cm = ContextManager()
        cm.update_page_context(sample_page_state)
        assert cm.page_context["url"] == "https://example.com/login"
        assert cm.page_context["element_count"] == 4

    def test_update_task_context(self, sample_task):
        cm = ContextManager()
        cm.update_task_context(sample_task)
        assert cm.task_context["task_id"] == "task_1"
        assert cm.task_context["steps_completed"] == 0
        assert cm.task_context["steps_remaining"] == 1

    def test_get_context_summary(self, sample_page_state, sample_task):
        cm = ContextManager()
        cm.update_page_context(sample_page_state)
        cm.update_task_context(sample_task)
        summary = cm.get_context_summary()
        assert "example.com/login" in summary
        assert "Complete login form" in summary

    def test_format_history_empty(self):
        cm = ContextManager()
        assert cm._format_history() == "No history"


# ===========================================================================
# ConfidenceScorer tests
# ===========================================================================

class TestConfidenceScorer:
    """Tests for ConfidenceScorer."""

    def test_score_click_with_existing_element(self, sample_page_state):
        scorer = ConfidenceScorer()
        score = scorer.score("click", {"selector": "#submit"}, sample_page_state)
        assert score > 0.5

    def test_score_click_with_missing_element(self, sample_page_state):
        scorer = ConfidenceScorer()
        score = scorer.score("click", {"selector": "#nonexistent"}, sample_page_state)
        assert score == 0.5

    def test_score_fill_with_existing_element(self, sample_page_state):
        scorer = ConfidenceScorer()
        score = scorer.score("fill", {"selector": "#email"}, sample_page_state)
        assert score > 0.5

    def test_score_navigate_with_valid_url(self, sample_page_state):
        scorer = ConfidenceScorer()
        score = scorer.score("navigate", {"url": "https://example.com"}, sample_page_state)
        assert score > 0.5

    def test_score_navigate_with_invalid_url(self, sample_page_state):
        scorer = ConfidenceScorer()
        score = scorer.score("navigate", {"url": ""}, sample_page_state)
        assert score <= 0.5

    def test_record_outcome_updates_history(self):
        scorer = ConfidenceScorer()
        scorer.record_outcome("click", 0.8, True)
        assert len(scorer.history) == 1
        assert scorer.history[0] == ("click", 0.8, True)

    def test_get_confidence_no_history(self):
        scorer = ConfidenceScorer()
        assert scorer.get_confidence("click") == 0.5

    def test_get_confidence_with_history(self):
        scorer = ConfidenceScorer()
        scorer.record_outcome("click", 0.8, True)
        scorer.record_outcome("click", 0.8, True)
        scorer.record_outcome("click", 0.3, False)
        conf = scorer.get_confidence("click")
        # 2 out of 3 had (predicted >= 0.5) == actual success
        assert 0.5 <= conf <= 1.0

    def test_score_is_between_0_and_1(self, sample_page_state):
        scorer = ConfidenceScorer()
        for action in ["click", "fill", "navigate", "scroll", "wait", "extract"]:
            score = scorer.score(action, {}, sample_page_state)
            assert 0.0 <= score <= 1.0, f"Score for {action} out of range: {score}"


# ===========================================================================
# RiskAssessor tests
# ===========================================================================

class TestRiskAssessor:
    """Tests for RiskAssessor."""

    def test_base_risk(self, sample_page_state):
        assessor = RiskAssessor()
        risk = assessor.assess("scroll", {}, sample_page_state)
        assert risk >= 0.3

    def test_high_risk_action(self, sample_page_state):
        assessor = RiskAssessor()
        risk = assessor.assess("delete", {}, sample_page_state)
        assert risk > 0.5

    def test_medium_risk_action(self, sample_page_state):
        assessor = RiskAssessor()
        risk = assessor.assess("click", {}, sample_page_state)
        assert risk >= 0.3

    def test_banking_url_increases_risk(self, banking_page_state):
        assessor = RiskAssessor()
        risk = assessor.assess("click", {}, banking_page_state)
        assert risk > 0.5

    def test_submit_action_high_risk(self, sample_page_state):
        assessor = RiskAssessor()
        risk = assessor.assess("submit", {}, sample_page_state)
        # submit is both high-risk action and adds form submission risk
        assert risk > 0.7

    def test_risk_is_between_0_and_1(self, sample_page_state):
        assessor = RiskAssessor()
        for action in ["click", "fill", "navigate", "delete", "submit", "purchase"]:
            risk = assessor.assess(action, {}, sample_page_state)
            assert 0.0 <= risk <= 1.0, f"Risk for {action} out of range: {risk}"

    def test_login_url_increases_risk(self):
        assessor = RiskAssessor()
        state = PageState(
            url="https://example.com/login",
            title="Login",
            content="",
            interactive_elements=[],
            headings=[],
            links=[],
            forms=[],
            accessibility_tree={},
        )
        risk = assessor.assess("click", {}, state)
        assert risk > 0.3


# ===========================================================================
# ErrorRecovery tests
# ===========================================================================

class TestErrorRecovery:
    """Tests for ErrorRecovery."""

    @pytest.mark.asyncio
    async def test_recover_element_not_found(self, model_manager, sample_page_state):
        recovery = ErrorRecovery(model_manager)
        step = TaskStep(id="s1", action="click", params={}, description="test")
        result = await recovery.recover(
            Exception("Element not found"), step, sample_page_state
        )
        assert result is not None
        assert result.action == "wait"

    @pytest.mark.asyncio
    async def test_recover_timeout(self, model_manager, sample_page_state):
        recovery = ErrorRecovery(model_manager)
        step = TaskStep(id="s1", action="click", params={}, description="test")
        result = await recovery.recover(
            Exception("Timeout waiting for selector"), step, sample_page_state
        )
        assert result is not None
        assert result.action == "scroll"

    @pytest.mark.asyncio
    async def test_recover_navigation_error(self, model_manager, sample_page_state):
        recovery = ErrorRecovery(model_manager)
        step = TaskStep(id="s1", action="navigate", params={}, description="test")
        result = await recovery.recover(
            Exception("Navigation failed: net::ERR_CONNECTION_REFUSED"), step, sample_page_state
        )
        assert result is not None
        assert result.action == "navigate"

    @pytest.mark.asyncio
    async def test_recover_unknown_error_falls_back_to_ai(self, model_manager, sample_page_state):
        recovery = ErrorRecovery(model_manager)
        step = TaskStep(id="s1", action="custom", params={}, description="test")
        result = await recovery.recover(
            Exception("Something completely unknown"), step, sample_page_state
        )
        # AI model returns a JSON with action
        assert result is not None

    @pytest.mark.asyncio
    async def test_error_history_recorded(self, model_manager, sample_page_state):
        recovery = ErrorRecovery(model_manager)
        step = TaskStep(id="s1", action="click", params={}, description="test")
        await recovery.recover(Exception("test error"), step, sample_page_state)
        assert len(recovery.error_history) == 1
        assert recovery.error_history[0]["step"] == "s1"


# ===========================================================================
# SuccessPredictor tests
# ===========================================================================

class TestSuccessPredictor:
    """Tests for SuccessPredictor."""

    def test_predict_default_values(self, sample_page_state):
        predictor = SuccessPredictor()
        assert predictor.predict("click", {}, sample_page_state) == 0.7
        assert predictor.predict("fill", {}, sample_page_state) == 0.8
        assert predictor.predict("navigate", {}, sample_page_state) == 0.9
        assert predictor.predict("scroll", {}, sample_page_state) == 0.95
        assert predictor.predict("unknown", {}, sample_page_state) == 0.5

    def test_record_outcome_updates_prediction(self, sample_page_state):
        predictor = SuccessPredictor()
        predictor.record_outcome("click", {"selector": "#btn"}, True)
        predictor.record_outcome("click", {"selector": "#btn"}, True)
        predictor.record_outcome("click", {"selector": "#btn"}, False)
        prob = predictor.predict("click", {"selector": "#btn"}, sample_page_state)
        assert prob == pytest.approx(2 / 3)

    def test_predict_without_history_returns_default(self, sample_page_state):
        predictor = SuccessPredictor()
        assert predictor.predict("fill", {"selector": "#email"}, sample_page_state) == 0.8


# ===========================================================================
# ProgressTracker tests
# ===========================================================================

class TestProgressTracker:
    """Tests for ProgressTracker."""

    def test_start_task(self, sample_task):
        tracker = ProgressTracker()
        tracker.start_task(sample_task)
        assert sample_task.id in tracker.tasks
        assert sample_task.status == TaskStatus.IN_PROGRESS
        assert sample_task.id in tracker.start_times

    def test_complete_task(self, sample_task):
        tracker = ProgressTracker()
        tracker.start_task(sample_task)
        tracker.complete_task(sample_task.id)
        assert tracker.tasks[sample_task.id].status == TaskStatus.COMPLETED
        assert sample_task.id in tracker.end_times

    def test_fail_task(self, sample_task):
        tracker = ProgressTracker()
        tracker.start_task(sample_task)
        tracker.fail_task(sample_task.id, "Something went wrong")
        assert tracker.tasks[sample_task.id].status == TaskStatus.FAILED

    def test_get_progress(self, sample_task):
        tracker = ProgressTracker()
        tracker.start_task(sample_task)
        progress = tracker.get_progress(sample_task.id)
        assert progress["task_id"] == "task_1"
        assert progress["status"] == "in_progress"
        assert progress["total"] == 1
        assert "elapsed_time" in progress

    def test_get_progress_nonexistent(self):
        tracker = ProgressTracker()
        assert tracker.get_progress("nonexistent") == {}

    def test_elapsed_time_is_positive(self, sample_task):
        tracker = ProgressTracker()
        tracker.start_task(sample_task)
        time.sleep(0.01)
        progress = tracker.get_progress(sample_task.id)
        assert progress["elapsed_time"] > 0


# ===========================================================================
# GoalDecomposer tests
# ===========================================================================

class TestGoalDecomposer:
    """Tests for GoalDecomposer."""

    @pytest.mark.asyncio
    async def test_decompose_returns_steps(self, model_manager, sample_page_state):
        decomposer = GoalDecomposer(model_manager)
        steps = await decomposer.decompose("fill login form", sample_page_state)
        assert isinstance(steps, list)
        assert len(steps) >= 1

    @pytest.mark.asyncio
    async def test_decompose_with_ai_error_returns_fallback(self, sample_page_state):
        mm = ModelManager()
        failing_model = MagicMock(spec=AIModel)
        failing_model.generate = AsyncMock(return_value="not valid json")
        mm.add_model("failing", failing_model)

        decomposer = GoalDecomposer(mm)
        steps = await decomposer.decompose("test", sample_page_state)
        assert len(steps) >= 1
        assert steps[0].action == "wait"


# ===========================================================================
# ChainOfThought tests
# ===========================================================================

class TestChainOfThought:
    """Tests for ChainOfThought."""

    @pytest.mark.asyncio
    async def test_reason_returns_response(self, model_manager):
        cot = ChainOfThought(model_manager)
        result = await cot.reason("how to solve X", {"context": "test"})
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_plan_actions(self, model_manager, sample_page_state):
        # The fake model returns JSON that can be parsed
        cot = ChainOfThought(model_manager)
        actions = await cot.plan_actions("fill form", sample_page_state)
        # Result depends on fake model response format
        assert isinstance(actions, list)


# ===========================================================================
# FewShotLearner tests
# ===========================================================================

class TestFewShotLearner:
    """Tests for FewShotLearner."""

    def test_add_example(self, model_manager):
        learner = FewShotLearner(model_manager)
        learner.add_example({"input": "test"}, {"output": "result"})
        assert len(learner.examples) == 1

    @pytest.mark.asyncio
    async def test_predict_with_examples(self, model_manager):
        learner = FewShotLearner(model_manager)
        learner.add_example({"page": "login"}, {"action": "fill_email"})
        result = await learner.predict({"page": "login"})
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_predict_without_examples(self, model_manager):
        learner = FewShotLearner(model_manager)
        result = await learner.predict({"page": "login"})
        assert result == {}


# ===========================================================================
# TaskDelegator tests
# ===========================================================================

class TestTaskDelegator:
    """Tests for TaskDelegator."""

    @pytest.mark.asyncio
    async def test_delegate_returns_none(self):
        delegator = TaskDelegator()
        step = TaskStep(id="s1", action="click", params={}, description="test")
        result = await delegator.delegate(step, {})
        assert result is None


# ===========================================================================
# MultiAgentCoordinator tests
# ===========================================================================

class TestMultiAgentCoordinator:
    """Tests for MultiAgentCoordinator."""

    def test_register_agent(self):
        coordinator = MultiAgentCoordinator()
        agent = MagicMock()
        coordinator.register_agent("test_agent", agent)
        assert "test_agent" in coordinator.agents

    def test_find_best_agent(self):
        coordinator = MultiAgentCoordinator()
        step = TaskStep(id="s1", action="click", params={}, description="test")
        result = coordinator._find_best_agent(step)
        assert result == "interaction"

    def test_find_best_agent_unknown_action(self):
        coordinator = MultiAgentCoordinator()
        step = TaskStep(id="s1", action="unknown", params={}, description="test")
        result = coordinator._find_best_agent(step)
        assert result == "default"


# ===========================================================================
# AIEngine integration tests
# ===========================================================================

class TestAIEngine:
    """Tests for the complete AIEngine."""

    @pytest.mark.asyncio
    async def test_create_plan(self, ai_engine, sample_page_state):
        task = await ai_engine.create_plan("fill login form", sample_page_state)
        assert isinstance(task, Task)
        assert task.goal == "fill login form"
        assert len(task.steps) >= 1

    @pytest.mark.asyncio
    async def test_execute_step_success(self, ai_engine, sample_page_state, sample_task_step):
        executor = AsyncMock(return_value="success")
        success, result = await ai_engine.execute_step(
            sample_task_step, sample_page_state, executor
        )
        assert success is True
        assert result == "success"

    @pytest.mark.asyncio
    async def test_execute_step_low_confidence(self, ai_engine, sample_page_state):
        low_conf_step = TaskStep(
            id="s1", action="click", params={}, description="test",
            confidence=0.01, risk=0.1,
        )
        executor = AsyncMock()
        success, result = await ai_engine.execute_step(
            low_conf_step, sample_page_state, executor
        )
        assert success is False
        assert "Confidence too low" in result

    @pytest.mark.asyncio
    async def test_execute_step_high_risk(self, ai_engine, sample_page_state):
        high_risk_step = TaskStep(
            id="s1", action="click", params={}, description="test",
            confidence=0.8, risk=0.99,
        )
        executor = AsyncMock()
        success, result = await ai_engine.execute_step(
            high_risk_step, sample_page_state, executor
        )
        assert success is False
        assert "Risk too high" in result

    @pytest.mark.asyncio
    async def test_execute_step_with_recovery(self, ai_engine, sample_page_state):
        # First call fails, recovery step succeeds
        call_count = 0

        async def executor(action, params):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Element not found")
            return "recovered"

        step = TaskStep(
            id="s1", action="click", params={"selector": "#btn"},
            description="test", confidence=0.8, risk=0.2,
        )
        success, result = await ai_engine.execute_step(step, sample_page_state, executor)
        assert success is True
        assert call_count >= 2

    @pytest.mark.asyncio
    async def test_execute_step_failure_without_recovery(self, ai_engine, sample_page_state):
        async def always_fail(action, params):
            raise Exception("Permanent failure")

        # Make the fake model return invalid JSON so AI recovery also fails
        ai_engine.error_recovery.model_manager.models["fake"]._response = "invalid json"

        step = TaskStep(
            id="s1", action="custom", params={},
            description="test", confidence=0.8, risk=0.2,
        )
        success, result = await ai_engine.execute_step(step, sample_page_state, always_fail)
        assert success is False

    @pytest.mark.asyncio
    async def test_reason_about_situation(self, ai_engine):
        result = await ai_engine.reason_about_situation(
            "What should I do?", {"context": "test"}
        )
        assert isinstance(result, str)

    def test_get_progress(self, ai_engine, sample_task):
        ai_engine.progress_tracker.start_task(sample_task)
        progress = ai_engine.get_progress(sample_task.id)
        assert "task_id" in progress

    def test_add_learning_example(self, ai_engine):
        ai_engine.add_learning_example({"input": "test"}, {"output": "result"})
        assert len(ai_engine.few_shot_learner.examples) == 1
