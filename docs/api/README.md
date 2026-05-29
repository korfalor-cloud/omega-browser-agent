# API Reference

Complete reference for all classes, methods, and types in the Omega Browser Agent.

## Table of Contents

- [Module Index](#module-index)
- [Core Classes](#core-classes)
  - [OmegaBrowserAgent](#omegabrowseragent)
  - [BrowserCore](#browsercore)
  - [DOMReader](#domreader)
  - [ActionExecutor](#actionexecutor)
  - [DecisionEngine](#decisionengine)
- [AI Engine](#ai-engine)
  - [AIEngine](#aiengine)
  - [ModelManager](#modelmanager)
  - [OpenAIModel](#openaimodel)
  - [AnthropicModel](#anthropicmodel)
- [CAPTCHA Solving](#captcha-solving)
  - [CaptchaSolver](#captchasolver)
  - [CaptchaSolverV2](#captchasolverv2)
- [Human Behavior](#human-behavior)
  - [HumanBehavior](#humanbehavior)
  - [HumanBehaviorV2](#humanbehaviorv2)
- [Data Extraction](#data-extraction)
  - [DataExtractor](#dataextractor)
  - [DataExtractorV2](#dataextractorv2)
- [Memory and Learning](#memory-and-learning)
  - [MemorySystem](#memorysystem)
  - [LearningEngine](#learningengine)
- [Workflow Engine](#workflow-engine)
  - [WorkflowEngine](#workflowengine)
  - [Workflow](#workflow)
  - [WorkflowStep](#workflowstep)
- [Monitoring](#monitoring)
  - [Monitoring](#monitoring-1)
  - [ActionLogger](#actionlogger)
  - [PerformanceMonitor](#performancemonitor)
- [Integrations](#integrations)
  - [Integrations](#integrations-1)
  - [AntiCaptchaAPI](#anticaptchaapi)
  - [SlackNotifier](#slacknotifier)
  - [DatabaseStorage](#databasestorage)
- [Browser Management](#browser-management)
  - [BrowserFingerprint](#browserfingerprint)
  - [ProxyManager](#proxymanager)
  - [SessionManager](#sessionmanager)
  - [TabManager](#tabmanager)
  - [StealthManager](#stealthmanager)
- [Error Handling](#error-handling)

## Module Index

| Module | Description |
|--------|-------------|
| `omega_agent.agent` | Main orchestrator class |
| `omega_agent.browser_core` | Browser lifecycle, fingerprinting, proxies, sessions, tabs, downloads, throttling, mobile emulation, stealth |
| `omega_agent.dom_reader` | Live DOM reading and element finding |
| `omega_agent.action_executor` | Human-like click, type, scroll, drag actions |
| `omega_agent.decision_engine` | AI-powered task planning |
| `omega_agent.ai_engine` | Multi-model AI integration with goal decomposition, confidence scoring, risk assessment, error recovery |
| `omega_agent.captcha_solver` | CAPTCHA detection and solving (v1) |
| `omega_agent.captcha_solver_v2` | Extended CAPTCHA solving for 18+ challenge types |
| `omega_agent.human_behavior` | Mouse curves, typing delays, reading simulation |
| `omega_agent.human_behavior_v2` | Idle detection, tab switching, touch simulation, geolocation |
| `omega_agent.data_extractor` | Page content extraction |
| `omega_agent.data_extractor_v2` | Specialized extractors (prices, dates, addresses, social media) |
| `omega_agent.memory_system` | Persistent storage of strategies and patterns |
| `omega_agent.learning_engine` | Strategy optimization and pattern analysis |
| `omega_agent.memory_learning` | Reinforcement learning, anomaly detection, A/B testing |
| `omega_agent.workflow_engine` | Multi-step workflows with conditions, loops, variables, templates |
| `omega_agent.monitoring` | Action logging, error reporting, performance metrics, resource monitoring, DOM inspection, video recording, web dashboard |
| `omega_agent.integrations` | Anti-Captcha, OpenAI, Anthropic, Google Vision, AWS Textract, Selenium Grid, Puppeteer, Zapier, Slack, email, database, cloud storage |
| `omega_agent.config` | Configuration system with file loading, env overrides, validation, and watchers |
| `omega_agent.cli` | Command-line interface |

## Core Classes

### OmegaBrowserAgent

**Module:** `omega_agent.agent`

Main orchestrator that ties all components together. Provides a high-level interface for browser automation with human-like behavior.

```python
class OmegaBrowserAgent:
    def __init__(self, config: Optional[Dict[str, Any]] = None)
```

**Parameters:**
- `config` (dict, optional): Configuration dictionary. Keys include:
  - `"ai_model"` (str): AI model name, default `"gpt-4"`
  - `"captcha_api_key"` (str): API key for CAPTCHA solving services

**Properties:**
- `dom_reader` (DOMReader): DOM reading component
- `action_executor` (ActionExecutor): Action execution component
- `decision_engine` (DecisionEngine): AI planning component
- `memory` (MemorySystem): Persistent memory
- `captcha_solver` (CaptchaSolver): CAPTCHA handling
- `human_behavior` (HumanBehavior): Human simulation
- `data_extractor` (DataExtractor): Content extraction
- `learning_engine` (LearningEngine): Learning component

#### Methods

##### `initialize`

```python
async def initialize(self, headless: bool = False) -> None
```

Launch the browser, create a context with realistic settings, and inject stealth scripts. Must be called before any other method.

**Parameters:**
- `headless` (bool): Run browser without visible window. Default `False`.

**Raises:** `RuntimeError` if Playwright fails to start.

---

##### `goto`

```python
async def goto(self, url: str, wait_until: str = "domcontentloaded") -> None
```

Navigate to a URL. Applies random delay after load and checks for CAPTCHAs.

**Parameters:**
- `url` (str): Target URL
- `wait_until` (str): Playwright load state. One of `"load"`, `"domcontentloaded"`, `"networkidle"`. Default `"domcontentloaded"`.

**Raises:** `RuntimeError` if agent is not initialized.

---

##### `click`

```python
async def click(self, selector: str, description: Optional[str] = None) -> None
```

Click an element using multi-strategy finding (CSS, text, ARIA label, placeholder). Applies human-like mouse movement.

**Parameters:**
- `selector` (str): CSS selector, text content, ARIA label, or placeholder
- `description` (str, optional): Human-readable description for logging

**Raises:** `Exception` if element cannot be found.

---

##### `fill`

```python
async def fill(self, selector: str, text: str, description: Optional[str] = None) -> None
```

Fill an input field with human-like typing (variable speed, occasional typos).

**Parameters:**
- `selector` (str): Element selector
- `text` (str): Text to type
- `description` (str, optional): Description for logging

---

##### `type`

```python
async def type(self, text: str) -> None
```

Type text with human-like speed into the currently focused element.

---

##### `press`

```python
async def press(self, key: str) -> None
```

Press a keyboard key (e.g., `"Enter"`, `"Tab"`, `"Escape"`).

---

##### `scroll`

```python
async def scroll(self, direction: str = "down", amount: int = 3) -> None
```

Scroll the page with randomized scroll distances.

**Parameters:**
- `direction` (str): One of `"down"`, `"up"`, `"left"`, `"right"`
- `amount` (int): Number of scroll ticks

---

##### `wait_for_element`

```python
async def wait_for_element(self, selector: str, timeout: int = 10000) -> None
```

Wait for an element to appear in the DOM.

**Parameters:**
- `selector` (str): CSS selector
- `timeout` (int): Milliseconds to wait. Default `10000`.

---

##### `extract_content`

```python
async def extract_content(self, content_type: str = "all") -> Dict[str, Any]
```

Extract content from the current page.

**Parameters:**
- `content_type` (str): One of `"text"`, `"links"`, `"images"`, `"tables"`, `"forms"`, `"structured"`, `"all"`

**Returns:** Dictionary with extracted data. Structure varies by `content_type`.

---

##### `take_screenshot`

```python
async def take_screenshot(self, path: Optional[str] = None) -> bytes
```

Capture a screenshot of the current page.

**Parameters:**
- `path` (str, optional): File path to save the screenshot

**Returns:** PNG image bytes.

---

##### `execute_task`

```python
async def execute_task(self, task: str) -> Dict[str, Any]
```

Execute a high-level task using AI decision making. The agent reads the page state, creates a plan, and executes each step.

**Parameters:**
- `task` (str): Natural language task description

**Returns:**
```python
{
    "task": str,
    "steps_executed": int,
    "successful": int,
    "results": List[Dict]  # Each has "step", "result"/"error", "success"
}
```

---

##### `close`

```python
async def close(self) -> None
```

Close the browser and release resources. Automatically called when using `async with`.

---

##### Context Manager

```python
async def __aenter__(self) -> "OmegaBrowserAgent"
async def __aexit__(self, exc_type, exc_val, exc_tb) -> None
```

Supports `async with OmegaBrowserAgent() as agent:` syntax. Calls `initialize()` on entry and `close()` on exit.

---

### BrowserCore

**Module:** `omega_agent.browser_core`

Advanced browser management with fingerprinting, proxy rotation, session persistence, tab management, downloads, network throttling, mobile emulation, and stealth.

```python
class BrowserCore:
    def __init__(self, config: Optional[Dict[str, Any]] = None)
```

**Parameters:**
- `config` (dict, optional): Keys include:
  - `"browser"` (str): `"chrome"`, `"firefox"`, `"webkit"`, or `"edge"`. Default `"chrome"`.
  - `"headless"` (bool): Default `False`.
  - `"mobile_device"` (str): Device name for mobile emulation.
  - `"session"` (str): Session name to restore.
  - `"save_session"` (str): Session name to save on close.

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `initialize` | `async def initialize() -> None` | Launch browser with fingerprint, proxy, stealth, and session |
| `new_page` | `async def new_page(url=None) -> Page` | Open a new page/tab |
| `close` | `async def close() -> None` | Save session and close browser |
| `apply_network_throttling` | `async def apply_network_throttling(profile: str) -> None` | Apply throttling profile |
| `take_screenshot` | `async def take_screenshot(path=None, full_page=False) -> bytes` | Capture screenshot |
| `print_to_pdf` | `async def print_to_pdf(path, **kwargs) -> None` | Print page to PDF |
| `get_cookies` | `async def get_cookies() -> List[Dict]` | Get all cookies |
| `set_cookies` | `async def set_cookies(cookies: List[Dict]) -> None` | Set cookies |
| `clear_cookies` | `async def clear_cookies() -> None` | Clear all cookies |
| `get_local_storage` | `async def get_local_storage() -> Dict[str, str]` | Get localStorage |
| `set_local_storage` | `async def set_local_storage(data: Dict[str, str]) -> None` | Set localStorage |
| `inject_css` | `async def inject_css(css: str) -> None` | Inject custom CSS |
| `inject_js` | `async def inject_js(js: str) -> None` | Inject custom JavaScript |
| `block_resources` | `async def block_resources(types: List[str]) -> None` | Block resource types |
| `block_urls` | `async def block_urls(patterns: List[str]) -> None` | Block URL patterns |
| `set_geolocation` | `async def set_geolocation(lat, lng, accuracy=100) -> None` | Set geolocation |
| `grant_permissions` | `async def grant_permissions(perms: List[str]) -> None` | Grant browser permissions |

---

### DOMReader

**Module:** `omega_agent.dom_reader`

Reads the live DOM and finds elements using multiple strategies.

```python
class DOMReader:
    def __init__(self)
```

#### Methods

##### `get_page_state`

```python
async def get_page_state(self, page: Page) -> Dict[str, Any]
```

Get comprehensive page state for AI decision making.

**Returns:**
```python
{
    "url": str,
    "title": str,
    "interactive_elements": List[Dict],  # buttons, inputs, links, clickable
    "headings": List[Dict],
    "links": List[Dict],
    "forms": List[Dict],
    "text_content": str,
    "accessibility_tree": Dict
}
```

---

##### `find_element`

```python
async def find_element(
    self,
    page: Page,
    selector: str,
    description: Optional[str] = None
) -> Optional[ElementHandle]
```

Find an element using multiple strategies in order:
1. Direct CSS selector
2. Text content matching (`text=`, `:has-text()`)
3. ARIA label matching
4. Placeholder matching
5. Partial text match via JavaScript

**Returns:** `ElementHandle` or `None` if not found.

---

### ActionExecutor

**Module:** `omega_agent.action_executor`

Executes actions on page elements with human-like behavior.

```python
class ActionExecutor:
    def __init__(self, page: Page, human_behavior: HumanBehavior)
```

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `click` | `async def click(element: ElementHandle) -> None` | Click with bezier-curve mouse movement |
| `fill` | `async def fill(element: ElementHandle, text: str) -> None` | Click, clear, and type with human speed |
| `type_text` | `async def type_text(text: str) -> None` | Type into focused element |
| `press_key` | `async def press_key(key: str) -> None` | Press a keyboard key |
| `scroll` | `async def scroll(direction="down", amount=3) -> None` | Scroll with randomized distances |
| `hover` | `async def hover(element: ElementHandle) -> None` | Hover over element |
| `drag` | `async def drag(source, target) -> None` | Drag from source to target |
| `select_option` | `async def select_option(element, value) -> None` | Select dropdown option |
| `check_checkbox` | `async def check_checkbox(element, checked=True) -> None` | Toggle checkbox |
| `upload_file` | `async def upload_file(element, file_path) -> None` | Upload a file |
| `double_click` | `async def double_click(element) -> None` | Double-click element |
| `right_click` | `async def right_click(element) -> None` | Right-click for context menu |

---

### DecisionEngine

**Module:** `omega_agent.decision_engine`

AI-powered decision engine for planning browser interactions.

```python
class DecisionEngine:
    def __init__(self, model: str = "gpt-4")
```

#### Methods

##### `create_plan`

```python
async def create_plan(self, task: str, page_state: Dict[str, Any]) -> Plan
```

Create an execution plan for a task.

**Returns:** A `Plan` object with:
- `task` (str): Original task description
- `steps` (List[PlanStep]): Ordered steps
- `reasoning` (str): Explanation of the approach

Each `PlanStep` has:
- `action` (str): One of `navigate`, `click`, `fill`, `type`, `press`, `scroll`, `wait`, `extract`
- `params` (Dict): Action-specific parameters
- `description` (str): Human-readable description
- `priority` (int): Execution order

---

## AI Engine

### AIEngine

**Module:** `omega_agent.ai_engine`

Complete AI engine with model management, goal decomposition, confidence scoring, risk assessment, error recovery, visual understanding, and chain-of-thought reasoning.

```python
class AIEngine:
    def __init__(self, config: Optional[Dict[str, Any]] = None)
```

**Config keys:**
- `"openai_api_key"` (str): OpenAI API key
- `"openai_model"` (str): Default `"gpt-4"`
- `"anthropic_api_key"` (str): Anthropic API key
- `"anthropic_model"` (str): Default `"claude-3-opus-20240229"`
- `"min_confidence"` (float): Minimum confidence threshold. Default `0.3`
- `"max_risk"` (float): Maximum acceptable risk. Default `0.8`

#### Methods

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `create_plan` | `async def create_plan(goal, page_state) -> Task` | `Task` | Decompose goal into scored steps |
| `execute_step` | `async def execute_step(step, page_state, executor) -> Tuple[bool, Any]` | `(success, result)` | Execute with confidence/risk checks and error recovery |
| `analyze_page_visually` | `async def analyze_page_visually(screenshot_b64, question) -> str` | `str` | Vision AI analysis |
| `reason_about_situation` | `async def reason_about_situation(problem, context) -> str` | `str` | Chain-of-thought reasoning |
| `get_progress` | `def get_progress(task_id) -> Dict` | `Dict` | Task progress |
| `add_learning_example` | `def add_learning_example(input, output) -> None` | `None` | Add few-shot example |

---

### ModelManager

```python
class ModelManager:
    def add_model(self, name: str, model: AIModel, is_primary: bool = False) -> None
    async def generate(self, prompt: str, **kwargs) -> str
    async def analyze_image(self, image_base64: str, prompt: str) -> str
```

Manages multiple AI models with automatic fallback. Tries models in registration order until one succeeds.

---

### OpenAIModel

```python
class OpenAIModel(AIModel):
    def __init__(self, api_key: str, model: str = "gpt-4")
    async def generate(self, prompt: str, **kwargs) -> str
    async def analyze_image(self, image_base64: str, prompt: str) -> str
```

---

### AnthropicModel

```python
class AnthropicModel(AIModel):
    def __init__(self, api_key: str, model: str = "claude-3-opus-20240229")
    async def generate(self, prompt: str, **kwargs) -> str
    async def analyze_image(self, image_base64: str, prompt: str) -> str
```

---

## CAPTCHA Solving

### CaptchaSolver

**Module:** `omega_agent.captcha_solver`

```python
class CaptchaSolver:
    def __init__(self, api_key: Optional[str] = None)
```

#### Methods

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `detect` | `async def detect(page) -> bool` | `bool` | Check if any CAPTCHA is present |
| `detect_type` | `async def detect_type(page) -> Optional[str]` | `str` or `None` | Identify CAPTCHA type |
| `solve` | `async def solve(page) -> bool` | `bool` | Attempt to solve with multiple strategies |
| `wait_for_captcha_solved` | `async def wait_for_captcha_solved(page, timeout=120) -> bool` | `bool` | Wait for manual/human-in-the-loop solving |
| `get_captcha_image` | `async def get_captcha_image(page) -> Optional[bytes]` | `bytes` or `None` | Get CAPTCHA image for manual solving |

**Supported types:** `recaptcha_v2`, `recaptcha_v3`, `hcaptcha`, `cloudflare`, `image_captcha`, `text_captcha`

**Solving strategies (tried in order):**
1. External API (2Captcha/Anti-Captcha)
2. Vision AI
3. Checkbox click fallback

---

### CaptchaSolverV2

Extended CAPTCHA solver supporting 18+ challenge types including FunCaptcha, Arkose Labs, PerimeterX, DataDome, Kasada, Shape Security, Akamai, and Imperva.

Exported classes: `RecaptchaV2Solver`, `RecaptchaV3Solver`, `HCaptchaSolver`, `CloudflareSolver`, `ImageCaptchaSolver`, `AudioCaptchaSolver`, `SlideCaptchaSolver`, `ClickCaptchaSolver`, `MathCaptchaSolver`, `FunCaptchaSolver`, `ArkoseLabsSolver`, `PerimeterXSolver`, `DataDomeSolver`, `KasadaSolver`, `ShapeSecuritySolver`, `AkamaiSolver`, `ImpervaSolver`, `HumanInTheLoopSolver`

---

## Human Behavior

### HumanBehavior

**Module:** `omega_agent.human_behavior`

```python
class HumanBehavior:
    def __init__(self)
```

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `random_delay` | `async def random_delay(min_s=0.5, max_s=1.5) -> None` | Sleep for a random duration |
| `move_mouse` | `async def move_mouse(mouse, target_x, target_y) -> None` | Move mouse along a bezier curve with variable speed |
| `type_text` | `async def type_text(page, text) -> None` | Type with variable delays and 2% chance of typos |
| `simulate_reading` | `async def simulate_reading(page, duration=2.0) -> None` | Random scrolls and pauses |
| `simulate_thinking` | `async def simulate_thinking(duration=1.0) -> None` | Thinking pause |
| `random_scroll` | `async def random_scroll(page) -> None` | Random scroll direction and amount |
| `hover_randomly` | `async def hover_randomly(page) -> None` | Hover over random interactive elements |

---

### HumanBehaviorV2

Extended human behavior with idle detection, tab switching, window focus management, mouse jitter, scroll momentum, keyboard shortcuts, copy/paste behavior, touch/pinch/zoom simulation, orientation, battery, device motion, geolocation, cookie consent handling, and Do Not Track management.

Exported classes: `IdleDetector`, `TabSwitcher`, `WindowFocusManager`, `MouseJitter`, `ScrollMomentum`, `KeyboardShortcuts`, `CopyPasteBehavior`, `TouchSimulator`, `PinchZoomSimulator`, `OrientationSimulator`, `BatterySimulator`, `DeviceMotionSimulator`, `GeolocationSimulator`, `CookieConsentHandler`, `DoNotTrackManager`

---

## Data Extraction

### DataExtractor

**Module:** `omega_agent.data_extractor`

```python
class DataExtractor:
    def __init__(self)
```

#### Methods

##### `extract`

```python
async def extract(self, page: Page, content_type: str = "all") -> Dict[str, Any]
```

Extract content from the page. `content_type` selects the extraction strategy:

| Type | Returns |
|------|---------|
| `"text"` | `{"type": "text", "content": str, "word_count": int, "line_count": int}` |
| `"links"` | `{"type": "links", "total": int, "internal": List, "external": List, "all": List}` |
| `"images"` | `{"type": "images", "count": int, "images": List}` |
| `"tables"` | `{"type": "tables", "count": int, "tables": List}` |
| `"forms"` | `{"type": "forms", "count": int, "forms": List}` |
| `"structured"` | `{"type": "structured", "data": Dict}` (JSON-LD, Open Graph, Twitter Card, microdata) |
| `"all"` | Combination of all the above |

##### `extract_specific`

```python
async def extract_specific(self, page: Page, selector: str) -> Dict[str, Any]
```

Extract content from elements matching a CSS selector.

##### `extract_by_xpath`

```python
async def extract_by_xpath(self, page: Page, xpath: str) -> Dict[str, Any]
```

Extract content using XPath.

##### Utility Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `clean_text` | `def clean_text(text: str) -> str` | Remove extra whitespace and special characters |
| `extract_emails` | `def extract_emails(text: str) -> List[str]` | Find email addresses |
| `extract_phones` | `def extract_phones(text: str) -> List[str]` | Find phone numbers |
| `extract_urls` | `def extract_urls(text: str) -> List[str]` | Find URLs |

---

### DataExtractorV2

Extended extraction with specialized extractors: `PriceExtractor`, `DateExtractor`, `AddressExtractor`, `SocialMediaExtractor`, `APIEndpointDiscovery`, `InfiniteScrollHandler`, `PaginationHandler`.

---

## Memory and Learning

### MemorySystem

**Module:** `omega_agent.memory_system`

```python
class MemorySystem:
    def __init__(self, memory_dir: str = ".omega_memory")
```

Persists data to JSON files in `memory_dir`.

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `record_success` | `def record_success(task, action, params, result) -> None` | Store a successful action |
| `record_failure` | `def record_failure(task, action, params, error) -> None` | Store a failed action |
| `record_captcha_success` | `def record_captcha_success(url, type, method) -> None` | Store a CAPTCHA solve |
| `record_site_pattern` | `def record_site_pattern(domain, patterns) -> None` | Store site-specific patterns |
| `get_successful_strategies` | `def get_successful_strategies(task) -> List[Dict]` | Get successes for a task |
| `get_best_strategy` | `def get_best_strategy(task) -> Optional[Dict]` | Get most successful strategy |
| `should_retry` | `def should_retry(task, action, params) -> bool` | `False` if failed 3+ times |
| `get_similar_tasks` | `def get_similar_tasks(task, limit=5) -> List[str]` | Find similar recorded tasks |
| `get_stats` | `def get_stats() -> Dict` | Memory statistics |
| `clear_memory` | `def clear_memory() -> None` | Delete all stored data |

---

### LearningEngine

**Module:** `omega_agent.learning_engine`

```python
class LearningEngine:
    def __init__(self, memory: MemorySystem)
```

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `record_success` | `async def record_success(step, result) -> None` | Learn from success |
| `record_failure` | `async def record_failure(step, error) -> None` | Learn from failure |
| `get_best_strategy` | `def get_best_strategy(task) -> Optional[Dict]` | Best known approach |
| `suggest_alternative` | `def suggest_alternative(task, failed_action) -> Optional[Dict]` | Alternative when stuck |
| `get_learning_stats` | `def get_learning_stats() -> Dict` | Learning statistics |
| `analyze_patterns` | `def analyze_patterns() -> Dict` | Insights on failures, successes, domain expertise |

---

## Workflow Engine

### WorkflowEngine

**Module:** `omega_agent.workflow_engine`

```python
class WorkflowEngine:
    def __init__(self, storage_dir: str = ".omega_workflows")
```

#### Methods

##### `create_workflow`

```python
def create_workflow(
    self,
    name: str,
    steps: List[Dict[str, Any]],
    description: str = "",
    variables: Optional[Dict[str, Any]] = None,
    priority: TaskPriority = TaskPriority.MEDIUM
) -> Workflow
```

**Step format:**
```python
{
    "action": "navigate",
    "params": {"url": "https://example.com"},
    "condition": None,           # Optional: "variable == value"
    "loop_condition": None,      # Optional: "counter < 10"
    "loop_max": 100,
    "timeout": 30,               # Seconds
    "max_retries": 3
}
```

##### `execute_workflow`

```python
async def execute_workflow(self, workflow: Workflow) -> Dict[str, Any]
```

**Returns:**
```python
{
    "workflow_id": str,
    "status": "completed" | "failed" | "cancelled",
    "results": List[Any],
    "duration": float  # Seconds
}
```

##### Other Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `register_action` | `def register_action(action, handler) -> None` | Register a custom action handler |
| `pause_workflow` | `async def pause_workflow(id) -> None` | Pause execution |
| `resume_workflow` | `async def resume_workflow(id) -> None` | Resume execution |
| `cancel_workflow` | `async def cancel_workflow(id) -> None` | Cancel execution |
| `get_workflow_status` | `def get_workflow_status(id) -> Optional[Dict]` | Get status and progress |
| `list_workflows` | `def list_workflows() -> List[Dict]` | List all workflows |

---

### Workflow

```python
@dataclass
class Workflow:
    id: str
    name: str
    description: str
    steps: List[WorkflowStep]
    variables: Dict[str, Any]
    status: WorkflowStatus
    priority: TaskPriority
    timeout: Optional[int]
```

### WorkflowStep

```python
@dataclass
class WorkflowStep:
    id: str
    action: str
    params: Dict[str, Any]
    condition: Optional[str]           # "variable operator value"
    loop_condition: Optional[str]
    loop_max: int
    timeout: Optional[int]             # Seconds
    max_retries: int
    on_success: Optional[str]          # Next step ID
    on_failure: Optional[str]          # Fallback step ID
    on_timeout: Optional[str]          # Timeout step ID
```

---

## Monitoring

### Monitoring

**Module:** `omega_agent.monitoring`

```python
class Monitoring:
    def __init__(self, config: Optional[Dict[str, Any]] = None)
```

**Config keys:**
- `"log_dir"` (str): Default `".omega_logs"`
- `"error_dir"` (str): Default `".omega_errors"`
- `"video_dir"` (str): Default `".omega_videos"`
- `"dashboard_port"` (int): Default `8080`
- `"enable_dashboard"` (bool): Default `False`

#### Properties

- `action_logger` (ActionLogger)
- `error_reporter` (ErrorReporter)
- `performance_monitor` (PerformanceMonitor)
- `resource_monitor` (ResourceMonitor)
- `network_monitor` (NetworkMonitor)
- `console_logger` (ConsoleLogger)
- `debug_mode` (DebugMode)
- `dom_inspector` (LiveDOMInspector)
- `video_recorder` (VideoRecorder)
- `dashboard` (WebDashboard)

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `start` | `async def start() -> None` | Start resource monitoring and optional dashboard |
| `stop` | `async def stop() -> None` | Stop monitoring |
| `get_all_stats` | `def get_all_stats() -> Dict` | Aggregated statistics |

---

### ActionLogger

```python
class ActionLogger:
    def __init__(self, log_dir: str = ".omega_logs")
    def start_session(self, session_name: str) -> None
    def log_action(self, action, params, result=None, error=None, duration=0) -> None
    def get_actions(self, action_type=None, limit=100) -> List[Dict]
    def get_summary(self) -> Dict
    def export_session(self, filepath: str) -> None
```

---

### PerformanceMonitor

```python
class PerformanceMonitor:
    def start_timer(self, name: str) -> None
    def stop_timer(self, name: str) -> float
    def record_metric(self, name: str, value: float) -> None
    def get_stats(self, name: str, window_minutes=60) -> Dict
    # Returns: {"mean", "min", "max", "count", "p50", "p95", "p99"}
```

---

## Integrations

### Integrations

**Module:** `omega_agent.integrations`

```python
class Integrations:
    def __init__(self, config: Optional[Dict[str, Any]] = None)
```

Initializes integrations based on config keys: `anti_captcha_key`, `openai_api_key`, `anthropic_api_key`, `google_vision_key`, `aws_access_key`, `selenium_grid_url`, `slack_webhook`, `smtp_host`, `enable_database`, `cloud_provider`, etc.

---

### AntiCaptchaAPI

```python
class AntiCaptchaAPI:
    def __init__(self, api_key: str)
    async def solve_recaptcha_v2(self, website_url, website_key, is_invisible=False) -> Optional[str]
    async def solve_hcaptcha(self, website_url, website_key) -> Optional[str]
    async def solve_image(self, image_base64) -> Optional[str]
```

---

### SlackNotifier

```python
class SlackNotifier:
    def __init__(self, webhook_url: str)
    async def send_message(self, text, channel=None, username="Omega Bot", icon_emoji=":robot_face:") -> bool
    async def send_notification(self, title, message, color="#36a64f") -> bool
```

---

### DatabaseStorage

```python
class DatabaseStorage:
    def __init__(self, db_path: str = ".omega_data.db")
    def save_extraction(self, url, type, data) -> None
    def get_extractions(self, url=None, type=None, limit=100) -> List[Dict]
    def save_action(self, action, params, result, error=None, duration=0) -> None
    def save_workflow(self, id, name, status, data) -> None
```

---

## Browser Management

### BrowserFingerprint

```python
class BrowserFingerprint:
    @classmethod
    def generate(cls, browser_type: str = "chrome") -> Dict[str, Any]
```

Generates a randomized fingerprint with: `user_agent`, `screen_resolution`, `language`, `timezone`, `webgl_vendor`, `webgl_renderer`, `platform`, `hardware_concurrency`, `device_memory`, `max_touch_points`, `color_depth`, `pixel_ratio`, `do_not_track`, `canvas_noise`, `audio_noise`.

---

### ProxyManager

```python
class ProxyManager:
    def add_proxy(self, server, username=None, password=None, proxy_type="http") -> None
    def add_proxies_from_file(self, filepath: str) -> None
    def get_next_proxy(self) -> Optional[Dict]
    def get_random_proxy(self) -> Optional[Dict]
    def mark_failed(self, proxy: Dict) -> None
    def mark_success(self, proxy: Dict) -> None
```

---

### SessionManager

```python
class SessionManager:
    def __init__(self, session_dir: str = ".omega_sessions")
    async def save_session_state(self, context, name) -> None
    def load_session(self, name) -> Optional[Dict]
    def list_sessions(self) -> List[str]
    def delete_session(self, name) -> None
```

---

### TabManager

```python
class TabManager:
    def __init__(self, context: BrowserContext)
    async def open_tab(self, url=None, name=None) -> str
    async def switch_tab(self, name: str) -> None
    async def close_tab(self, name: str) -> None
    def get_active_page(self) -> Optional[Page]
    def list_tabs(self) -> List[str]
```

---

### StealthManager

```python
class StealthManager:
    @classmethod
    async def apply(cls, context: BrowserContext) -> None
    @classmethod
    def get_stealth_args(cls) -> List[str]
```

Applies anti-detection scripts covering: webdriver property, plugins, languages, platform, hardware concurrency, device memory, Chrome runtime, permissions, WebGL, canvas fingerprint, AudioContext, WebRTC, connection info, and battery API.

---

## Error Handling

All async methods raise the following errors:

| Exception | When |
|-----------|------|
| `RuntimeError` | Calling methods before `initialize()` |
| `Exception` | Element not found by `click()`, `fill()`, etc. |
| `ValueError` | Unknown action in `execute_task()` or `WorkflowEngine` |
| `ValidationError` | Invalid configuration in `OmegaConfig` |
| `FileNotFoundError` | Missing config file in `load_config()` |
| `asyncio.TimeoutError` | Workflow step exceeds its timeout |

The AI engine performs automatic error recovery by:
1. Waiting and retrying on element-not-found errors
2. Scrolling to find elements on timeout
3. Refreshing the page on navigation errors
4. Querying the AI model for alternative approaches when simple recovery fails
