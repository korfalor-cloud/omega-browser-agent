"""
Omega Browser Agent - A fully live, DOM-interactive AI browser agent
"""

from .agent import OmegaBrowserAgent
from .dom_reader import DOMReader
from .action_executor import ActionExecutor
from .decision_engine import DecisionEngine
from .memory_system import MemorySystem
from .captcha_solver import CaptchaSolver
from .human_behavior import HumanBehavior
from .data_extractor import DataExtractor
from .learning_engine import LearningEngine

# V2 modules with all features
from .browser_core import BrowserCore, BrowserFingerprint, ProxyManager, SessionManager, TabManager, DownloadManager, NetworkThrottler, MobileEmulator, StealthManager
from .human_behavior_v2 import HumanBehaviorV2, IdleDetector, TabSwitcher, WindowFocusManager, MouseJitter, ScrollMomentum, KeyboardShortcuts, CopyPasteBehavior, TouchSimulator, PinchZoomSimulator, OrientationSimulator, BatterySimulator, DeviceMotionSimulator, GeolocationSimulator, CookieConsentHandler, DoNotTrackManager
from .captcha_solver_v2 import CaptchaSolverV2, RecaptchaV2Solver, RecaptchaV3Solver, HCaptchaSolver, CloudflareSolver, ImageCaptchaSolver, AudioCaptchaSolver, SlideCaptchaSolver, ClickCaptchaSolver, MathCaptchaSolver, FunCaptchaSolver, ArkoseLabsSolver, PerimeterXSolver, DataDomeSolver, KasadaSolver, ShapeSecuritySolver, AkamaiSolver, ImpervaSolver, HumanInTheLoopSolver
from .ai_engine import AIEngine, ModelManager, OpenAIModel, AnthropicModel, ContextManager, GoalDecomposer, ConfidenceScorer, RiskAssessor, ErrorRecovery, VisualUnderstanding, SuccessPredictor, TaskDelegator, ProgressTracker, ChainOfThought, FewShotLearner, MultiAgentCoordinator
from .data_extractor_v2 import DataExtractorV2, PriceExtractor, DateExtractor, AddressExtractor, SocialMediaExtractor, APIEndpointDiscovery, InfiniteScrollHandler, PaginationHandler
from .memory_learning import MemoryLearning, KnowledgeBase, MemoryPruner, ConfidenceTracker, ABTester, ReinforcementLearner, TransferLearner, AnomalyDetector, PerformanceMetrics, MemoryExporter
from .workflow_engine import WorkflowEngine, Workflow, WorkflowStep, ConditionalEngine, LoopEngine, VariableManager, TemplateManager, WorkflowQueue, TimeoutHandler, WebhookManager, CallbackManager, WorkflowRecorder
from .monitoring import Monitoring, ActionLogger, ErrorReporter, PerformanceMonitor, ResourceMonitor, NetworkMonitor, ConsoleLogger, DebugMode, LiveDOMInspector, WebDashboard, VideoRecorder
from .integrations import Integrations, AntiCaptchaAPI, OpenAIIntegration, AnthropicIntegration, GoogleCloudVision, AWSTextract, SeleniumGridIntegration, PuppeteerIntegration, ZapierIntegration, SlackNotifier, EmailNotifier, DatabaseStorage, CloudStorage, BrowserExtensionBridge
from .video_recorder import VideoRecorder as VideoRecorderV2, FFmpegWrapper, FrameBuffer, VideoConfig, VideoCodec, VideoFormat, RecordingSession
from .image_processor import ImageProcessor, ImageFormat as ImageOutputFormat, ImageDimensions, ComparisonResult, OCRResult, BarcodeResult
from .pdf_handler import PDFHandler, PDFPageInfo, PDFDocumentInfo, FormFieldValue
from .export_handler import ExportHandler, ExportFormat, ExportConfig

__version__ = "0.3.0"
__all__ = [
    # Core
    "OmegaBrowserAgent",
    "DOMReader",
    "ActionExecutor",
    "DecisionEngine",
    "MemorySystem",
    "CaptchaSolver",
    "HumanBehavior",
    "DataExtractor",
    "LearningEngine",

    # Browser Core
    "BrowserCore",
    "BrowserFingerprint",
    "ProxyManager",
    "SessionManager",
    "TabManager",
    "DownloadManager",
    "NetworkThrottler",
    "MobileEmulator",
    "StealthManager",

    # Human Behavior V2
    "HumanBehaviorV2",
    "IdleDetector",
    "TabSwitcher",
    "WindowFocusManager",
    "MouseJitter",
    "ScrollMomentum",
    "KeyboardShortcuts",
    "CopyPasteBehavior",
    "TouchSimulator",
    "PinchZoomSimulator",
    "OrientationSimulator",
    "BatterySimulator",
    "DeviceMotionSimulator",
    "GeolocationSimulator",
    "CookieConsentHandler",
    "DoNotTrackManager",

    # CAPTCHA V2
    "CaptchaSolverV2",
    "RecaptchaV2Solver",
    "RecaptchaV3Solver",
    "HCaptchaSolver",
    "CloudflareSolver",
    "ImageCaptchaSolver",
    "AudioCaptchaSolver",
    "SlideCaptchaSolver",
    "ClickCaptchaSolver",
    "MathCaptchaSolver",
    "FunCaptchaSolver",
    "ArkoseLabsSolver",
    "PerimeterXSolver",
    "DataDomeSolver",
    "KasadaSolver",
    "ShapeSecuritySolver",
    "AkamaiSolver",
    "ImpervaSolver",
    "HumanInTheLoopSolver",

    # AI Engine
    "AIEngine",
    "ModelManager",
    "OpenAIModel",
    "AnthropicModel",
    "ContextManager",
    "GoalDecomposer",
    "ConfidenceScorer",
    "RiskAssessor",
    "ErrorRecovery",
    "VisualUnderstanding",
    "SuccessPredictor",
    "TaskDelegator",
    "ProgressTracker",
    "ChainOfThought",
    "FewShotLearner",
    "MultiAgentCoordinator",

    # Data Extraction V2
    "DataExtractorV2",
    "PriceExtractor",
    "DateExtractor",
    "AddressExtractor",
    "SocialMediaExtractor",
    "APIEndpointDiscovery",
    "InfiniteScrollHandler",
    "PaginationHandler",

    # Memory & Learning
    "MemoryLearning",
    "KnowledgeBase",
    "MemoryPruner",
    "ConfidenceTracker",
    "ABTester",
    "ReinforcementLearner",
    "TransferLearner",
    "AnomalyDetector",
    "PerformanceMetrics",
    "MemoryExporter",

    # Workflow Engine
    "WorkflowEngine",
    "Workflow",
    "WorkflowStep",
    "ConditionalEngine",
    "LoopEngine",
    "VariableManager",
    "TemplateManager",
    "WorkflowQueue",
    "TimeoutHandler",
    "WebhookManager",
    "CallbackManager",
    "WorkflowRecorder",

    # Monitoring
    "Monitoring",
    "ActionLogger",
    "ErrorReporter",
    "PerformanceMonitor",
    "ResourceMonitor",
    "NetworkMonitor",
    "ConsoleLogger",
    "DebugMode",
    "LiveDOMInspector",
    "WebDashboard",
    "VideoRecorder",

    # Integrations
    "Integrations",
    "AntiCaptchaAPI",
    "OpenAIIntegration",
    "AnthropicIntegration",
    "GoogleCloudVision",
    "AWSTextract",
    "SeleniumGridIntegration",
    "PuppeteerIntegration",
    "ZapierIntegration",
    "SlackNotifier",
    "EmailNotifier",
    "DatabaseStorage",
    "CloudStorage",
    "BrowserExtensionBridge",

    # Video Recorder V2
    "VideoRecorderV2",
    "FFmpegWrapper",
    "FrameBuffer",
    "VideoConfig",
    "VideoCodec",
    "VideoFormat",
    "RecordingSession",

    # Image Processor
    "ImageProcessor",
    "ImageOutputFormat",
    "ImageDimensions",
    "ComparisonResult",
    "OCRResult",
    "BarcodeResult",

    # PDF Handler
    "PDFHandler",
    "PDFPageInfo",
    "PDFDocumentInfo",
    "FormFieldValue",

    # Export Handler
    "ExportHandler",
    "ExportFormat",
    "ExportConfig",
]
