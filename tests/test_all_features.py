"""
Comprehensive Test Suite - Test ALL features
"""

import asyncio
import pytest
import json
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestBrowserCore:
    """Test Browser Core features"""

    @pytest.fixture
    def browser_core(self):
        from omega_agent.browser_core import BrowserCore, BrowserFingerprint, ProxyManager, SessionManager, TabManager, DownloadManager, NetworkThrottler, MobileEmulator, StealthManager
        return BrowserCore

    def test_browser_fingerprint_generation(self, browser_core):
        """Test fingerprint generation"""
        from omega_agent.browser_core import BrowserFingerprint

        # Test Chrome fingerprint
        fp = BrowserFingerprint.generate("chrome")
        assert "user_agent" in fp
        assert "screen_resolution" in fp
        assert "language" in fp
        assert "timezone" in fp
        assert "webgl_vendor" in fp
        assert fp["screen_resolution"][0] > 0
        assert fp["screen_resolution"][1] > 0
        print("✓ Chrome fingerprint generation")

        # Test Firefox fingerprint
        fp = BrowserFingerprint.generate("firefox")
        assert "Firefox" in fp["user_agent"]
        print("✓ Firefox fingerprint generation")

        # Test Safari fingerprint
        fp = BrowserFingerprint.generate("safari")
        assert "Safari" in fp["user_agent"]
        print("✓ Safari fingerprint generation")

    def test_proxy_manager(self, browser_core):
        """Test proxy management"""
        from omega_agent.browser_core import ProxyManager

        pm = ProxyManager()

        # Add proxies
        pm.add_proxy("http://proxy1:8080", "user1", "pass1")
        pm.add_proxy("http://proxy2:8080", "user2", "pass2")
        pm.add_proxy("http://proxy3:8080")

        assert len(pm.proxies) == 3

        # Get next proxy
        proxy = pm.get_next_proxy()
        assert proxy is not None
        assert proxy["server"] == "http://proxy1:8080"

        # Get next (rotates)
        proxy2 = pm.get_next_proxy()
        assert proxy2["server"] == "http://proxy2:8080"

        # Get random proxy
        proxy3 = pm.get_random_proxy()
        assert proxy3 is not None

        # Mark failed
        pm.mark_failed(proxy)
        assert proxy["server"] in pm.failed_proxies

        # Mark success
        pm.mark_success(proxy)
        assert proxy["server"] not in pm.failed_proxies

        print("✓ Proxy manager")

    def test_session_manager(self, browser_core):
        """Test session management"""
        from omega_agent.browser_core import SessionManager

        with tempfile.TemporaryDirectory() as tmpdir:
            sm = SessionManager(tmpdir)

            # Save session
            mock_state = {"cookies": [{"name": "test", "value": "123"}]}
            sm.save_session("test_session", mock_state)

            # Load session
            loaded = sm.load_session("test_session")
            assert loaded is not None
            assert loaded["cookies"][0]["name"] == "test"

            # List sessions
            sessions = sm.list_sessions()
            assert "test_session" in sessions

            # Delete session
            sm.delete_session("test_session")
            assert sm.load_session("test_session") is None

            print("✓ Session manager")

    def test_mobile_emulator(self, browser_core):
        """Test mobile emulation"""
        from omega_agent.browser_core import MobileEmulator

        # List devices
        devices = MobileEmulator.list_devices()
        assert "iphone_14" in devices
        assert "pixel_7" in devices
        assert "galaxy_s23" in devices

        # Get device config
        iphone = MobileEmulator.get_device("iphone_14")
        assert iphone["is_mobile"] == True
        assert iphone["has_touch"] == True
        assert iphone["viewport"]["width"] == 390

        pixel = MobileEmulator.get_device("pixel_7")
        assert pixel["is_mobile"] == True

        print("✓ Mobile emulator")

    def test_network_throttler(self, browser_core):
        """Test network throttling profiles"""
        from omega_agent.browser_core import NetworkThrottler

        profiles = NetworkThrottler.PROFILES
        assert "fast_3g" in profiles
        assert "slow_3g" in profiles
        assert "4g" in profiles
        assert "wifi" in profiles
        assert "dsl" in profiles

        assert profiles["wifi"]["download_throughput"] > profiles["slow_3g"]["download_throughput"]
        assert profiles["fast_3g"]["latency"] < profiles["slow_3g"]["latency"]

        print("✓ Network throttler profiles")

    def test_stealth_manager(self, browser_core):
        """Test stealth scripts"""
        from omega_agent.browser_core import StealthManager

        args = StealthManager.get_stealth_args()
        assert "--disable-blink-features=AutomationControlled" in args
        assert "--no-sandbox" in args

        assert len(StealthManager.STEALTH_SCRIPTS) > 0
        assert "navigator" in StealthManager.STEALTH_SCRIPTS
        assert "webdriver" in StealthManager.STEALTH_SCRIPTS

        print("✓ Stealth manager")


class TestHumanBehavior:
    """Test Human Behavior features"""

    @pytest.fixture
    def behavior(self):
        from omega_agent.human_behavior_v2 import (
            IdleDetector, TabSwitcher, WindowFocusManager, MouseJitter,
            ScrollMomentum, KeyboardShortcuts, CopyPasteBehavior,
            TouchSimulator, PinchZoomSimulator, OrientationSimulator,
            BatterySimulator, DeviceMotionSimulator, GeolocationSimulator,
            CookieConsentHandler, DoNotTrackManager, HumanBehaviorV2
        )
        return HumanBehaviorV2()

    def test_idle_detector(self):
        """Test idle detection"""
        from omega_agent.human_behavior_v2 import IdleDetector

        detector = IdleDetector()
        detector.idle_threshold = 0.1  # 100ms for testing

        # Not idle initially
        assert detector.is_idle() == False

        # Record activity
        detector.record_activity()
        assert detector.is_idle() == False

        # Wait and check
        import time
        time.sleep(0.2)
        assert detector.is_idle() == True
        assert detector.get_idle_duration() > 0.1

        print("✓ Idle detector")

    def test_tab_switcher(self):
        """Test tab switching logic"""
        from omega_agent.human_behavior_v2 import TabSwitcher

        switcher = TabSwitcher()
        assert switcher.switch_count == 0

        # Should switch logic
        result = switcher.should_switch_tab()
        assert isinstance(result, bool)

        print("✓ Tab switcher logic")

    def test_window_focus_manager(self):
        """Test window focus management"""
        from omega_agent.human_behavior_v2 import WindowFocusManager

        manager = WindowFocusManager()
        assert manager.is_focused == True
        assert manager.focus_changes == 0

        # Should lose focus logic
        result = manager.should_lose_focus()
        assert isinstance(result, bool)

        print("✓ Window focus manager")

    def test_mouse_jitter(self):
        """Test mouse jitter"""
        from omega_agent.human_behavior_v2 import MouseJitter

        jitter = MouseJitter()
        assert jitter.last_position == (0, 0)
        assert jitter.jitter_range == 5

        print("✓ Mouse jitter")

    def test_scroll_momentum(self):
        """Test scroll momentum"""
        from omega_agent.human_behavior_v2 import ScrollMomentum

        momentum = ScrollMomentum()
        assert momentum.velocity == 0
        assert momentum.friction == 0.95

        print("✓ Scroll momentum")

    def test_keyboard_shortcuts(self):
        """Test keyboard shortcuts"""
        from omega_agent.human_behavior_v2 import KeyboardShortcuts

        kb = KeyboardShortcuts()
        assert kb.clipboard == ""

        print("✓ Keyboard shortcuts")

    def test_copy_paste_behavior(self):
        """Test copy/paste behavior"""
        from omega_agent.human_behavior_v2 import CopyPasteBehavior

        cp = CopyPasteBehavior()
        assert cp.clipboard == ""
        assert cp.copy_count == 0
        assert cp.paste_count == 0

        print("✓ Copy/paste behavior")

    def test_touch_simulator(self):
        """Test touch simulation"""
        from omega_agent.human_behavior_v2 import TouchSimulator

        touch = TouchSimulator()
        assert touch.touch_points == []

        print("✓ Touch simulator")

    def test_pinch_zoom_simulator(self):
        """Test pinch/zoom"""
        from omega_agent.human_behavior_v2 import PinchZoomSimulator

        pz = PinchZoomSimulator()
        assert pz is not None

        print("✓ Pinch/zoom simulator")

    def test_orientation_simulator(self):
        """Test orientation simulation"""
        from omega_agent.human_behavior_v2 import OrientationSimulator

        orient = OrientationSimulator()
        assert "portrait" in orient.ORIENTATIONS
        assert "landscape" in orient.ORIENTATIONS
        assert orient.ORIENTATIONS["portrait"]["alpha"] == 0
        assert orient.ORIENTATIONS["landscape"]["alpha"] == 90

        print("✓ Orientation simulator")

    def test_battery_simulator(self):
        """Test battery simulation"""
        from omega_agent.human_behavior_v2 import BatterySimulator

        battery = BatterySimulator()
        assert battery.level == 1.0
        assert battery.charging == True

        print("✓ Battery simulator")

    def test_device_motion_simulator(self):
        """Test device motion"""
        from omega_agent.human_behavior_v2 import DeviceMotionSimulator

        motion = DeviceMotionSimulator()
        assert motion is not None

        print("✓ Device motion simulator")

    def test_geolocation_simulator(self):
        """Test geolocation simulation"""
        from omega_agent.human_behavior_v2 import GeolocationSimulator

        geo = GeolocationSimulator()
        assert "new_york" in geo.MAJOR_CITIES
        assert "london" in geo.MAJOR_CITIES
        assert "tokyo" in geo.MAJOR_CITIES
        assert geo.MAJOR_CITIES["new_york"]["lat"] == 40.7128

        print("✓ Geolocation simulator")

    def test_cookie_consent_handler(self):
        """Test cookie consent handling"""
        from omega_agent.human_behavior_v2 import CookieConsentHandler

        handler = CookieConsentHandler()
        assert len(handler.CONSENT_SELECTORS) > 0
        assert len(handler.REJECT_SELECTORS) > 0

        print("✓ Cookie consent handler")

    def test_do_not_track_manager(self):
        """Test DNT management"""
        from omega_agent.human_behavior_v2 import DoNotTrackManager

        dnt = DoNotTrackManager()
        assert dnt is not None

        print("✓ Do Not Track manager")

    def test_nearby_key(self, behavior):
        """Test typo generation"""
        # Test nearby keys
        key = behavior._get_nearby_key('a')
        assert key in ['q', 'w', 's', 'z', 'A', 'Q', 'W', 'S', 'Z']

        key = behavior._get_nearby_key('e')
        assert key in ['w', 'r', 'd', 's', 'E', 'W', 'R', 'D', 'S']

        print("✓ Nearby key generation")


class TestCaptchaSolver:
    """Test CAPTCHA Solver features"""

    def test_captcha_solver_v2_initialization(self):
        """Test CAPTCHA solver initialization"""
        from omega_agent.captcha_solver_v2 import CaptchaSolverV2

        solver = CaptchaSolverV2()
        assert "recaptcha_v2" in solver.solvers
        assert "recaptcha_v3" in solver.solvers
        assert "hcaptcha" in solver.solvers
        assert "cloudflare" in solver.solvers
        assert "image" in solver.solvers
        assert "audio" in solver.solvers
        assert "slide" in solver.solvers
        assert "click" in solver.solvers
        assert "math" in solver.solvers
        assert "funcaptcha" in solver.solvers
        assert "arkose" in solver.solvers
        assert "perimeterx" in solver.solvers
        assert "datadome" in solver.solvers
        assert "kasada" in solver.solvers
        assert "shape" in solver.solvers
        assert "akamai" in solver.solvers
        assert "imperva" in solver.solvers
        assert "human" in solver.solvers

        print("✓ CAPTCHA solver V2 initialization")

    def test_captcha_stats(self):
        """Test CAPTCHA solving statistics"""
        from omega_agent.captcha_solver_v2 import CaptchaSolverV2

        solver = CaptchaSolverV2()
        stats = solver.get_stats()
        assert stats["solved"] == 0
        assert stats["failed"] == 0
        assert stats["total"] == 0

        print("✓ CAPTCHA solver stats")

    def test_math_captcha_solver(self):
        """Test math CAPTCHA solving"""
        from omega_agent.captcha_solver_v2 import MathCaptchaSolver

        solver = MathCaptchaSolver()
        assert solver is not None

        print("✓ Math CAPTCHA solver")

    def test_human_in_loop_solver(self):
        """Test human-in-the-loop solver"""
        from omega_agent.captcha_solver_v2 import HumanInTheLoopSolver

        solver = HumanInTheLoopSolver(timeout=60)
        assert solver.timeout == 60

        print("✓ Human-in-the-loop solver")


class TestAIEngine:
    """Test AI Engine features"""

    def test_model_manager(self):
        """Test model manager"""
        from omega_agent.ai_engine import ModelManager

        manager = ModelManager()
        assert len(manager.models) == 0
        assert manager.primary_model is None

        print("✓ Model manager")

    def test_context_manager(self):
        """Test context management"""
        from omega_agent.ai_engine import ContextManager

        cm = ContextManager(max_history=5)

        # Add interactions
        cm.add_interaction("user", "Hello")
        cm.add_interaction("assistant", "Hi there!")
        cm.add_interaction("user", "How are you?")

        assert len(cm.history) == 3

        # Test max history
        for i in range(10):
            cm.add_interaction("user", f"Message {i}")

        assert len(cm.history) == 5  # Max history

        print("✓ Context manager")

    def test_confidence_scorer(self):
        """Test confidence scoring"""
        from omega_agent.ai_engine import ConfidenceScorer

        scorer = ConfidenceScorer()

        # Record outcomes
        scorer.record_outcome("click", 0.8, True)
        scorer.record_outcome("click", 0.7, True)
        scorer.record_outcome("click", 0.9, True)
        scorer.record_outcome("fill", 0.6, False)

        # Get confidence
        confidence = scorer.get_confidence("click")
        assert confidence > 0.5

        confidence = scorer.get_confidence("fill")
        assert confidence < 0.5

        print("✓ Confidence scorer")

    def test_risk_assessor(self):
        """Test risk assessment"""
        from omega_agent.ai_engine import RiskAssessor

        assessor = RiskAssessor()

        # Low risk action
        risk = assessor.assess("scroll", {}, type('obj', (object,), {'url': 'https://example.com'})())
        assert risk < 0.5

        # High risk action
        risk = assessor.assess("submit", {}, type('obj', (object,), {'url': 'https://bank.com/login'})())
        assert risk > 0.5

        print("✓ Risk assessor")

    def test_success_predictor(self):
        """Test success prediction"""
        from omega_agent.ai_engine import SuccessPredictor

        predictor = SuccessPredictor()

        # Record outcomes
        predictor.record_outcome("click", {"selector": "button"}, True)
        predictor.record_outcome("click", {"selector": "button"}, True)
        predictor.record_outcome("click", {"selector": "button"}, False)

        # Predict
        prob = predictor.predict("click", {"selector": "button"}, type('obj', (object,), {'url': ''})())
        assert 0 < prob < 1

        print("✓ Success predictor")

    def test_progress_tracker(self):
        """Test progress tracking"""
        from omega_agent.ai_engine import ProgressTracker, Task, TaskStep, TaskStatus

        tracker = ProgressTracker()

        # Create task
        task = Task(
            id="test_task",
            description="Test task",
            steps=[
                TaskStep(id="step1", action="click", params={}, description="Click button"),
                TaskStep(id="step2", action="fill", params={}, description="Fill form"),
            ]
        )

        # Start task
        tracker.start_task(task)
        assert task.status == TaskStatus.IN_PROGRESS

        # Complete step
        task.steps[0].status = TaskStatus.COMPLETED

        # Get progress
        progress = tracker.get_progress("test_task")
        assert progress["completed"] == 1
        assert progress["total"] == 2
        assert progress["progress"] == 0.5

        # Complete task
        tracker.complete_task("test_task")
        assert task.status == TaskStatus.COMPLETED

        print("✓ Progress tracker")

    def test_task_status(self):
        """Test task status enum"""
        from omega_agent.ai_engine import TaskStatus

        assert TaskStatus.PENDING.value == "pending"
        assert TaskStatus.IN_PROGRESS.value == "in_progress"
        assert TaskStatus.COMPLETED.value == "completed"
        assert TaskStatus.FAILED.value == "failed"

        print("✓ Task status enum")


class TestDataExtractor:
    """Test Data Extraction features"""

    def test_price_extractor(self):
        """Test price extraction"""
        from omega_agent.data_extractor_v2 import PriceExtractor

        extractor = PriceExtractor()

        # Test price patterns
        assert len(extractor.PRICE_PATTERNS) > 0

        # Test price extraction from text
        result = extractor._extract_price_from_text("$19.99")
        assert result is not None
        assert result["value"] == 19.99
        assert result["currency"] == "USD"

        result = extractor._extract_price_from_text("€29.99")
        assert result is not None
        assert result["value"] == 29.99
        assert result["currency"] == "EUR"

        result = extractor._extract_price_from_text("£39.99")
        assert result is not None
        assert result["value"] == 39.99
        assert result["currency"] == "GBP"

        print("✓ Price extractor")

    def test_date_extractor(self):
        """Test date extraction"""
        from omega_agent.data_extractor_v2 import DateExtractor

        extractor = DateExtractor()

        # Test date patterns
        assert len(extractor.DATE_PATTERNS) > 0

        # Test date extraction
        result = extractor._extract_date_from_text("Published on 2024-01-15")
        assert result == "2024-01-15"

        result = extractor._extract_date_from_text("Date: 01/15/2024")
        assert result == "01/15/2024"

        # Test date parsing
        dt = extractor.parse_date("2024-01-15")
        assert dt is not None
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 15

        print("✓ Date extractor")

    def test_address_extractor(self):
        """Test address extraction"""
        from omega_agent.data_extractor_v2 import AddressExtractor

        extractor = AddressExtractor()

        # Test address patterns
        assert len(extractor.ADDRESS_PATTERNS) > 0

        # Test address parsing
        result = extractor._parse_address("123 Main Street, New York, NY 10001")
        assert result is not None
        assert "street" in result or "zip" in result

        print("✓ Address extractor")

    def test_social_media_extractor(self):
        """Test social media extraction"""
        from omega_agent.data_extractor_v2 import SocialMediaExtractor

        extractor = SocialMediaExtractor()

        # Test patterns
        assert "facebook" in extractor.SOCIAL_PATTERNS
        assert "twitter" in extractor.SOCIAL_PATTERNS
        assert "instagram" in extractor.SOCIAL_PATTERNS
        assert "linkedin" in extractor.SOCIAL_PATTERNS
        assert "youtube" in extractor.SOCIAL_PATTERNS

        print("✓ Social media extractor")

    def test_api_endpoint_discovery(self):
        """Test API endpoint discovery"""
        from omega_agent.data_extractor_v2 import APIEndpointDiscovery

        discovery = APIEndpointDiscovery()

        # Test API detection
        assert discovery._is_api_endpoint("https://api.example.com/v1/users") == True
        assert discovery._is_api_endpoint("https://example.com/api/data") == True
        assert discovery._is_api_endpoint("https://example.com/graphql") == True
        assert discovery._is_api_endpoint("https://example.com/page.html") == False

        print("✓ API endpoint discovery")

    def test_infinite_scroll_handler(self):
        """Test infinite scroll handler"""
        from omega_agent.data_extractor_v2 import InfiniteScrollHandler

        handler = InfiniteScrollHandler(max_scrolls=10, scroll_delay=0.5)
        assert handler.max_scrolls == 10
        assert handler.scroll_delay == 0.5

        print("✓ Infinite scroll handler")

    def test_pagination_handler(self):
        """Test pagination handler"""
        from omega_agent.data_extractor_v2 import PaginationHandler

        handler = PaginationHandler(max_pages=50)
        assert handler.max_pages == 50

        print("✓ Pagination handler")


class TestMemoryLearning:
    """Test Memory & Learning features"""

    def test_knowledge_base(self):
        """Test knowledge base"""
        from omega_agent.memory_learning import KnowledgeBase

        with tempfile.TemporaryDirectory() as tmpdir:
            kb = KnowledgeBase(tmpdir)

            # Add facts
            kb.add_fact("python", "programming language", "tech")
            kb.add_fact("javascript", "web language", "tech")
            kb.add_fact("new_york", "city in USA", "geography")

            # Get facts
            assert kb.get_fact("python") == "programming language"
            assert kb.get_fact("javascript") == "web language"
            assert kb.get_fact("nonexistent") is None

            # Search
            results = kb.search("language")
            assert len(results) == 2

            # Get by category
            tech_facts = kb.get_by_category("tech")
            assert len(tech_facts) == 2

            # Add relationship
            kb.add_relationship("python", "javascript", "similar_to")
            related = kb.get_related("python")
            assert "javascript" in related

            # Export/Import
            data = kb.export_data()
            assert "facts" in data

            print("✓ Knowledge base")

    def test_memory_pruner(self):
        """Test memory pruning"""
        from omega_agent.memory_learning import MemoryPruner

        pruner = MemoryPruner(max_memories=5)

        memories = [
            {"accessed": "2024-01-01T00:00:00", "access_count": 1, "confidence": 0.5},
            {"accessed": "2024-01-02T00:00:00", "access_count": 2, "confidence": 0.6},
            {"accessed": "2024-01-03T00:00:00", "access_count": 3, "confidence": 0.7},
            {"accessed": "2024-01-04T00:00:00", "access_count": 4, "confidence": 0.8},
            {"accessed": "2024-01-05T00:00:00", "access_count": 5, "confidence": 0.9},
            {"accessed": "2024-01-06T00:00:00", "access_count": 6, "confidence": 1.0},
        ]

        # Prune with LRU
        pruned = pruner.prune_memories(memories.copy(), strategy="lru")
        assert len(pruned) == 5

        # Prune with LFU
        pruned = pruner.prune_memories(memories.copy(), strategy="lfu")
        assert len(pruned) == 5

        # Prune with confidence
        pruned = pruner.prune_memories(memories.copy(), strategy="confidence")
        assert len(pruned) == 5

        print("✓ Memory pruner")

    def test_confidence_tracker(self):
        """Test confidence tracking"""
        from omega_agent.memory_learning import ConfidenceTracker

        tracker = ConfidenceTracker()

        # Record predictions
        tracker.record("click", 0.8, True)
        tracker.record("click", 0.7, True)
        tracker.record("click", 0.9, True)
        tracker.record("click", 0.6, False)

        # Get confidence
        confidence = tracker.get_confidence("click")
        assert confidence > 0.5

        # Get calibration
        calibration = tracker.get_calibration("click")
        assert isinstance(calibration, dict)

        print("✓ Confidence tracker")

    def test_ab_tester(self):
        """Test A/B testing"""
        from omega_agent.memory_learning import ABTester

        tester = ABTester()

        # Create experiment
        tester.create_experiment("button_color", ["red", "blue", "green"])

        # Get variants
        variant1 = tester.get_variant("button_color", "user1")
        variant2 = tester.get_variant("button_color", "user2")
        assert variant1 in ["red", "blue", "green"]
        assert variant2 in ["red", "blue", "green"]

        # Same user gets same variant
        variant1_again = tester.get_variant("button_color", "user1")
        assert variant1 == variant1_again

        # Record results
        tester.record_result("button_color", "red", 0.8)
        tester.record_result("button_color", "red", 0.9)
        tester.record_result("button_color", "blue", 0.6)

        # Get results
        results = tester.get_results("button_color")
        assert "red" in results
        assert results["red"]["mean"] > 0.8

        # Get winner
        winner = tester.get_winner("button_color")
        assert winner == "red"

        print("✓ A/B tester")

    def test_reinforcement_learner(self):
        """Test reinforcement learning"""
        from omega_agent.memory_learning import ReinforcementLearner

        learner = ReinforcementLearner(learning_rate=0.1, discount_factor=0.95)

        # Get action
        actions = ["click", "fill", "scroll"]
        action = learner.get_action("state1", actions, exploration_rate=0.5)
        assert action in actions

        # Update Q-values
        learner.update("state1", "click", 1.0, "state2", actions)
        learner.update("state1", "click", 1.0, "state2", actions)
        learner.update("state1", "click", 1.0, "state2", actions)

        # Check Q-values
        assert learner.q_table["state1"]["click"] > 0

        # Get policy
        policy = learner.get_policy("state1", actions)
        assert "click" in policy
        assert sum(policy.values()) > 0.99  # Should sum to ~1

        print("✓ Reinforcement learner")

    def test_transfer_learner(self):
        """Test transfer learning"""
        from omega_agent.memory_learning import TransferLearner

        learner = TransferLearner()

        # Learn from domain
        learner.learn_from_domain("ecommerce", {
            "selectors": [
                {"pattern": ".product-card", "success_rate": 0.9},
                {"pattern": ".add-to-cart", "success_rate": 0.85},
            ]
        })

        # Apply to new domain
        applicable = learner.apply_to_domain("marketplace")
        assert "patterns" in applicable
        assert "suggestions" in applicable

        print("✓ Transfer learner")

    def test_anomaly_detector(self):
        """Test anomaly detection"""
        from omega_agent.memory_learning import AnomalyDetector

        detector = AnomalyDetector(window_size=100)

        # Record normal metrics with variation (need at least 10 for baselines)
        for i in range(50):
            detector.record({"response_time": 100 + i % 10, "error_rate": 0.01 + (i % 5) * 0.005})

        # Check baselines are calculated
        assert len(detector.baselines) > 0

        # Normal metrics (within range)
        result = detector.is_anomalous({"response_time": 105, "error_rate": 0.02})
        assert result == False

        # Anomalous metrics (way outside range)
        result = detector.is_anomalous({"response_time": 1000, "error_rate": 0.99})
        assert result == True

        print("✓ Anomaly detector")

    def test_performance_metrics(self):
        """Test performance metrics"""
        from omega_agent.memory_learning import PerformanceMetrics

        metrics = PerformanceMetrics()

        # Record metrics
        for i in range(100):
            metrics.record("response_time", 100 + i % 20)

        # Get stats
        stats = metrics.get_stats("response_time")
        assert "mean" in stats
        assert "min" in stats
        assert "max" in stats
        assert "count" in stats
        assert stats["count"] == 100

        # Get trend
        trend = metrics.get_trend("response_time")
        assert trend in ["improving", "declining", "stable", "unknown"]

        # Get all stats
        all_stats = metrics.get_all_stats()
        assert "response_time" in all_stats

        print("✓ Performance metrics")

    def test_memory_exporter(self):
        """Test memory export/import"""
        from omega_agent.memory_learning import MemoryExporter

        exporter = MemoryExporter()

        with tempfile.TemporaryDirectory() as tmpdir:
            # Export JSON
            data = {"facts": {"test": {"value": "test_value", "confidence": 0.9}}, "strategies": {}}
            exporter.export_json(data, f"{tmpdir}/test.json")

            # Import JSON
            imported = exporter.import_json(f"{tmpdir}/test.json")
            assert imported["facts"]["test"]["value"] == "test_value"

            # Export Markdown
            exporter.export_markdown(data, f"{tmpdir}/test.md")
            assert os.path.exists(f"{tmpdir}/test.md")

            print("✓ Memory exporter")


class TestWorkflowEngine:
    """Test Workflow Engine features"""

    def test_conditional_engine(self):
        """Test conditional evaluation"""
        from omega_agent.workflow_engine import ConditionalEngine

        engine = ConditionalEngine()

        # Test equality
        assert engine.evaluate("x == 5", {"x": 5}) == True
        assert engine.evaluate("x == 5", {"x": 6}) == False

        # Test comparison
        assert engine.evaluate("x > 3", {"x": 5}) == True
        assert engine.evaluate("x < 3", {"x": 5}) == False

        # Test contains
        assert engine.evaluate("text contains hello", {"text": "hello world"}) == True
        assert engine.evaluate("text contains goodbye", {"text": "hello world"}) == False

        print("✓ Conditional engine")

    def test_variable_manager(self):
        """Test variable management"""
        from omega_agent.workflow_engine import VariableManager

        vm = VariableManager()

        # Set/Get variables
        vm.set("name", "test")
        assert vm.get("name") == "test"

        vm.set("count", 42)
        assert vm.get("count") == 42

        # Default value
        assert vm.get("nonexistent", "default") == "default"

        # Secrets
        vm.set_secret("api_key", "secret123")
        assert vm.get_secret("api_key") == "secret123"

        # Template resolution
        vm.set("greeting", "Hello")
        resolved = vm.resolve_template("{{greeting}} World")
        assert resolved == "Hello World"

        # Export/Import
        data = vm.to_dict()
        assert "name" in data
        assert "api_key" not in data  # Secrets excluded

        print("✓ Variable manager")

    def test_template_manager(self):
        """Test template management"""
        from omega_agent.workflow_engine import TemplateManager, Workflow, WorkflowStep

        with tempfile.TemporaryDirectory() as tmpdir:
            tm = TemplateManager(tmpdir)

            # Create workflow
            workflow = Workflow(
                id="test",
                name="Test Workflow",
                description="A test workflow",
                steps=[
                    WorkflowStep(id="step1", action="click", params={"selector": "button"}),
                    WorkflowStep(id="step2", action="fill", params={"selector": "input", "text": "hello"}),
                ]
            )

            # Save template
            tm.save_template("test_template", workflow)

            # List templates
            templates = tm.list_templates()
            assert "test_template" in templates

            # Load template
            loaded = tm.load_template("test_template", {"extra_var": "value"})
            assert loaded is not None
            assert loaded.name == "Test Workflow"
            assert len(loaded.steps) == 2

            # Delete template
            tm.delete_template("test_template")
            assert "test_template" not in tm.list_templates()

            print("✓ Template manager")

    def test_workflow_queue(self):
        """Test workflow queue"""
        from omega_agent.workflow_engine import WorkflowQueue, Workflow, TaskPriority

        queue = WorkflowQueue(max_concurrent=2)

        # Create workflows
        w1 = Workflow(id="w1", name="Low", priority=TaskPriority.LOW)
        w2 = Workflow(id="w2", name="High", priority=TaskPriority.HIGH)
        w3 = Workflow(id="w3", name="Medium", priority=TaskPriority.MEDIUM)

        # Enqueue
        queue.enqueue(w1)
        queue.enqueue(w2)
        queue.enqueue(w3)

        # Dequeue (should get high priority first)
        dequeued = queue.dequeue()
        assert dequeued.id == "w2"

        # Complete
        queue.complete("w2")

        # Get status
        status = queue.get_status()
        assert status["queued"] == 2
        assert status["completed"] == 1

        print("✓ Workflow queue")

    def test_timeout_handler(self):
        """Test timeout handling"""
        from omega_agent.workflow_engine import TimeoutHandler

        handler = TimeoutHandler()
        assert len(handler.timeouts) == 0

        print("✓ Timeout handler")

    def test_webhook_manager(self):
        """Test webhook management"""
        from omega_agent.workflow_engine import WebhookManager

        manager = WebhookManager()

        # Register webhook
        manager.register_webhook("test", "https://example.com/webhook", ["workflow_complete"])

        assert "test" in manager.webhooks
        assert manager.webhooks["test"]["url"] == "https://example.com/webhook"

        print("✓ Webhook manager")

    def test_callback_manager(self):
        """Test callback management"""
        from omega_agent.workflow_engine import CallbackManager

        manager = CallbackManager()

        # Register callback
        results = []
        manager.register("test_event", lambda data: results.append(data))

        # Trigger
        asyncio.run(manager.trigger("test_event", {"key": "value"}))
        assert len(results) == 1
        assert results[0]["key"] == "value"

        print("✓ Callback manager")

    def test_workflow_recorder(self):
        """Test workflow recording"""
        from omega_agent.workflow_engine import WorkflowRecorder

        recorder = WorkflowRecorder()

        # Start recording
        recorder.start_recording()
        assert recorder.recording == True

        # Record actions
        recorder.record_action("click", {"selector": "button"})
        recorder.record_action("fill", {"selector": "input", "text": "hello"})

        assert len(recorder.recorded_steps) == 2

        # Stop recording
        workflow = recorder.stop_recording()
        assert workflow is not None
        assert len(workflow.steps) == 2
        assert workflow.steps[0].action == "click"

        print("✓ Workflow recorder")

    def test_workflow_engine(self):
        """Test complete workflow engine"""
        from omega_agent.workflow_engine import WorkflowEngine

        with tempfile.TemporaryDirectory() as tmpdir:
            engine = WorkflowEngine(tmpdir)

            # Register action
            results = []
            engine.register_action("test_action", lambda **kwargs: results.append(kwargs))

            # Create workflow
            workflow = engine.create_workflow(
                "Test Workflow",
                [
                    {"action": "test_action", "params": {"key": "value"}},
                ],
                description="A test workflow"
            )

            assert workflow is not None
            assert workflow.name == "Test Workflow"

            # List workflows
            workflows = engine.list_workflows()
            assert len(workflows) > 0

            # Get status
            status = engine.get_workflow_status(workflow.id)
            assert status is not None
            assert status["status"] == "pending"

            print("✓ Workflow engine")


class TestMonitoring:
    """Test Monitoring features"""

    def test_action_logger(self):
        """Test action logging"""
        from omega_agent.monitoring import ActionLogger

        with tempfile.TemporaryDirectory() as tmpdir:
            logger = ActionLogger(tmpdir)

            # Start session
            logger.start_session("test_session")

            # Log actions
            logger.log_action("click", {"selector": "button"}, result="success")
            logger.log_action("fill", {"selector": "input"}, error="Element not found")
            logger.log_action("navigate", {"url": "https://example.com"})

            # Get actions
            actions = logger.get_actions()
            assert len(actions) == 3

            # Get summary
            summary = logger.get_summary()
            assert summary["total_actions"] == 3
            assert summary["error_count"] == 1

            # Export
            export_path = f"{tmpdir}/export.json"
            logger.export_session(export_path)
            assert os.path.exists(export_path)

            print("✓ Action logger")

    def test_error_reporter(self):
        """Test error reporting"""
        from omega_agent.monitoring import ErrorReporter

        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ErrorReporter(tmpdir)

            # Report errors
            reporter.report_error(ValueError("test error"), {"context": "test"})
            reporter.report_error(TypeError("type error"), severity="warning")

            # Get errors
            errors = reporter.get_errors()
            assert len(errors) == 2

            # Get summary
            summary = reporter.get_error_summary()
            assert summary["total_errors"] == 2

            print("✓ Error reporter")

    def test_performance_monitor(self):
        """Test performance monitoring"""
        from omega_agent.monitoring import PerformanceMonitor

        monitor = PerformanceMonitor()

        # Record metrics
        monitor.record_metric("response_time", 100)
        monitor.record_metric("response_time", 150)
        monitor.record_metric("response_time", 200)

        # Get stats
        stats = monitor.get_stats("response_time")
        assert stats["mean"] == 150
        assert stats["min"] == 100
        assert stats["max"] == 200

        # Timer
        monitor.start_timer("operation")
        import time
        time.sleep(0.1)
        duration = monitor.stop_timer("operation")
        assert duration >= 0.1

        print("✓ Performance monitor")

    def test_resource_monitor(self):
        """Test resource monitoring"""
        from omega_agent.monitoring import ResourceMonitor

        monitor = ResourceMonitor()

        # Get current resources
        current = monitor.get_current()
        assert "cpu_percent" in current
        assert "memory_percent" in current
        assert "disk_percent" in current

        print("✓ Resource monitor")

    def test_network_monitor(self):
        """Test network monitoring"""
        from omega_agent.monitoring import NetworkMonitor

        monitor = NetworkMonitor()

        # Log requests
        mock_request = type('obj', (object,), {
            'method': 'GET',
            'url': 'https://example.com',
            'resource_type': 'document',
            'headers': {}
        })
        monitor.log_request(mock_request)

        # Get summary
        summary = monitor.get_summary()
        assert summary["total_requests"] == 1

        print("✓ Network monitor")

    def test_console_logger(self):
        """Test console logging"""
        from omega_agent.monitoring import ConsoleLogger

        logger = ConsoleLogger()

        # Log messages
        logger.log("Test message", "info")
        logger.log("Error message", "error")

        # Get logs
        logs = logger.get_logs()
        assert len(logs) == 2

        # Get filtered logs
        error_logs = logger.get_logs(level="error")
        assert len(error_logs) == 1

        print("✓ Console logger")

    def test_breakpoint(self):
        """Test breakpoints"""
        from omega_agent.monitoring import Breakpoint

        bp = Breakpoint(condition="x > 5")
        assert bp.enabled == True

        # Should break
        assert bp.should_break({"x": 10}) == True
        assert bp.hit_count == 1

        # Should not break
        assert bp.should_break({"x": 3}) == False

        # Disable
        bp.enabled = False
        assert bp.should_break({"x": 10}) == False

        print("✓ Breakpoint")

    def test_debug_mode(self):
        """Test debug mode"""
        from omega_agent.monitoring import DebugMode, Breakpoint

        debug = DebugMode()
        assert debug.enabled == False

        # Enable
        debug.enable()
        assert debug.enabled == True

        # Add breakpoint
        bp = Breakpoint()
        debug.add_breakpoint(bp)
        assert len(debug.breakpoints) == 1

        # Remove breakpoint
        debug.remove_breakpoint(bp.id)
        assert len(debug.breakpoints) == 0

        # Disable
        debug.disable()
        assert debug.enabled == False

        print("✓ Debug mode")

    def test_live_dom_inspector(self):
        """Test DOM inspector"""
        from omega_agent.monitoring import LiveDOMInspector

        inspector = LiveDOMInspector()
        assert inspector.selected_element is None
        assert len(inspector.element_history) == 0

        print("✓ Live DOM inspector")

    def test_video_recorder(self):
        """Test video recording"""
        from omega_agent.monitoring import VideoRecorder

        with tempfile.TemporaryDirectory() as tmpdir:
            recorder = VideoRecorder(tmpdir)
            assert recorder.recording == False
            assert len(recorder.frames) == 0

            print("✓ Video recorder")


class TestIntegrations:
    """Test Integration features"""

    def test_anti_captcha_api(self):
        """Test Anti-Captcha API initialization"""
        from omega_agent.integrations import AntiCaptchaAPI

        api = AntiCaptchaAPI("test_key")
        assert api.api_key == "test_key"
        assert api.BASE_URL == "https://api.anti-captcha.com"

        print("✓ Anti-Captcha API")

    def test_openai_integration(self):
        """Test OpenAI integration"""
        from omega_agent.integrations import OpenAIIntegration

        ai = OpenAIIntegration("test_key", "gpt-4")
        assert ai.api_key == "test_key"
        assert ai.model == "gpt-4"

        print("✓ OpenAI integration")

    def test_anthropic_integration(self):
        """Test Anthropic integration"""
        from omega_agent.integrations import AnthropicIntegration

        ai = AnthropicIntegration("test_key", "claude-3-opus-20240229")
        assert ai.api_key == "test_key"
        assert ai.model == "claude-3-opus-20240229"

        print("✓ Anthropic integration")

    def test_google_cloud_vision(self):
        """Test Google Cloud Vision"""
        from omega_agent.integrations import GoogleCloudVision

        vision = GoogleCloudVision("test_key")
        assert vision.api_key == "test_key"

        print("✓ Google Cloud Vision")

    def test_aws_textract(self):
        """Test AWS Textract"""
        from omega_agent.integrations import AWSTextract

        textract = AWSTextract("access_key", "secret_key", "us-east-1")
        assert textract.access_key == "access_key"
        assert textract.region == "us-east-1"

        print("✓ AWS Textract")

    def test_selenium_grid(self):
        """Test Selenium Grid integration"""
        from omega_agent.integrations import SeleniumGridIntegration

        grid = SeleniumGridIntegration("http://localhost:4444")
        assert grid.grid_url == "http://localhost:4444"

        print("✓ Selenium Grid")

    def test_puppeteer_integration(self):
        """Test Puppeteer integration"""
        from omega_agent.integrations import PuppeteerIntegration

        puppeteer = PuppeteerIntegration()
        assert puppeteer.node_path == "node"

        print("✓ Puppeteer integration")

    def test_zapier_integration(self):
        """Test Zapier integration"""
        from omega_agent.integrations import ZapierIntegration

        zapier = ZapierIntegration()

        # Register webhook
        zapier.register_webhook("test", "https://hooks.zapier.com/test")
        assert "test" in zapier.webhooks

        print("✓ Zapier integration")

    def test_slack_notifier(self):
        """Test Slack notifier"""
        from omega_agent.integrations import SlackNotifier

        slack = SlackNotifier("https://hooks.slack.com/test")
        assert slack.webhook_url == "https://hooks.slack.com/test"

        print("✓ Slack notifier")

    def test_email_notifier(self):
        """Test email notifier"""
        from omega_agent.integrations import EmailNotifier

        email = EmailNotifier("smtp.gmail.com", 587, "user@gmail.com", "pass", "from@gmail.com")
        assert email.smtp_host == "smtp.gmail.com"
        assert email.smtp_port == 587

        print("✓ Email notifier")

    def test_database_storage(self):
        """Test database storage"""
        from omega_agent.integrations import DatabaseStorage

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = f"{tmpdir}/test.db"
            db = DatabaseStorage(db_path)

            # Save extraction
            db.save_extraction("https://example.com", "text", {"content": "test"})

            # Get extractions
            extractions = db.get_extractions(url="https://example.com")
            assert len(extractions) == 1
            assert extractions[0]["type"] == "text"

            # Save action
            db.save_action("click", {"selector": "button"}, "success")

            # Save workflow
            db.save_workflow("wf1", "Test Workflow", "completed", {"steps": 5})

            print("✓ Database storage")

    def test_cloud_storage(self):
        """Test cloud storage initialization"""
        from omega_agent.integrations import CloudStorage

        storage = CloudStorage("s3", "my-bucket", "access", "secret", "us-east-1")
        assert storage.provider == "s3"
        assert storage.bucket == "my-bucket"

        print("✓ Cloud storage")

    def test_browser_extension_bridge(self):
        """Test browser extension bridge"""
        from omega_agent.integrations import BrowserExtensionBridge

        bridge = BrowserExtensionBridge()
        assert bridge.extension_id is None
        assert len(bridge.message_handlers) == 0

        # Register handler
        bridge.register_handler("test", lambda msg: None)
        assert "test" in bridge.message_handlers

        print("✓ Browser extension bridge")


def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("OMEGA BROWSER AGENT - COMPREHENSIVE TEST SUITE")
    print("=" * 60)

    test_classes = [
        TestBrowserCore,
        TestHumanBehavior,
        TestCaptchaSolver,
        TestAIEngine,
        TestDataExtractor,
        TestMemoryLearning,
        TestWorkflowEngine,
        TestMonitoring,
        TestIntegrations,
    ]

    total_tests = 0
    passed_tests = 0
    failed_tests = 0

    for test_class in test_classes:
        print(f"\n{'=' * 60}")
        print(f"Testing: {test_class.__name__}")
        print('=' * 60)

        instance = test_class()

        # Get test methods
        methods = [m for m in dir(instance) if m.startswith('test_')]

        for method_name in methods:
            total_tests += 1
            method = getattr(instance, method_name)

            try:
                # Check if it needs fixture
                import inspect
                sig = inspect.signature(method)
                if len(sig.parameters) > 0:
                    # Has fixture parameter - skip for now
                    print(f"  ⏭ {method_name} (needs fixture)")
                    continue

                method()
                passed_tests += 1
            except Exception as e:
                failed_tests += 1
                print(f"  ✗ {method_name}: {e}")

    print(f"\n{'=' * 60}")
    print(f"TEST SUMMARY")
    print('=' * 60)
    print(f"Total Tests: {total_tests}")
    print(f"Passed: {passed_tests}")
    print(f"Failed: {failed_tests}")
    print(f"Skipped: {total_tests - passed_tests - failed_tests}")
    print(f"Success Rate: {(passed_tests / total_tests * 100):.1f}%")
    print('=' * 60)

    return failed_tests == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
