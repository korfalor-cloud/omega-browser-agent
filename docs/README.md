# Omega Browser Agent Documentation

A fully live, DOM-interactive AI browser agent that browses the web like a human.

## Table of Contents

- [Project Overview](#project-overview)
- [Features](#features)
- [Architecture](#architecture)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Examples](#examples)
- [API Reference](#api-reference)
- [Contributing](#contributing)
- [License](#license)

## Project Overview

Omega Browser Agent is a Python-based browser automation framework that combines Playwright with AI-powered decision making to create a browser agent capable of interacting with websites the way a human would. It reads the live DOM, uses accessibility semantics, applies human-like behavior patterns, and learns from every interaction.

The agent is designed for tasks that require navigating complex, dynamic websites -- including those protected by CAPTCHAs, bot-detection systems, and fingerprinting scripts.

## Features

### Core Browser Automation

- **Live DOM Interaction** -- Reads and interacts with page structure in real-time using Playwright
- **Accessibility-First Element Finding** -- Uses ARIA roles, semantic labels, and multi-strategy matching
- **Human-Like Behavior** -- Bezier-curve mouse movement, variable typing speed, natural pauses, and occasional typos
- **Multi-Browser Support** -- Chromium, Firefox, and WebKit via Playwright

### Advanced Stealth

- **Browser Fingerprinting** -- Randomized user agents, screen resolutions, WebGL metadata, canvas noise
- **Anti-Detection Scripts** -- Overrides `navigator.webdriver`, plugins, permissions, connection info
- **Proxy Rotation** -- Round-robin and random proxy selection with failure tracking
- **Network Throttling** -- Emulate fast 3G, slow 3G, DSL, cable, 4G, or WiFi conditions

### CAPTCHA Solving

- **Multi-Strategy Detection** -- Recognizes reCAPTCHA v2/v3, hCaptcha, Cloudflare challenges, image CAPTCHAs, and more
- **API Integration** -- 2Captcha and Anti-Captcha support
- **Vision AI** -- Screenshot-based solving using OpenAI GPT-4V or Anthropic Claude
- **Human-in-the-Loop** -- Pauses for manual solving when automatic methods fail

### AI-Powered Decision Making

- **Goal Decomposition** -- Breaks high-level tasks into actionable browser steps
- **Chain-of-Thought Reasoning** -- Step-by-step problem solving for complex navigation
- **Confidence Scoring** -- Predicts success probability before each action
- **Risk Assessment** -- Flags high-risk actions (deletions, purchases, submissions)
- **Error Recovery** -- Automatic retry with alternative strategies

### Self-Learning Memory

- **Persistent Memory** -- Stores successful strategies, failed attempts, and site patterns on disk
- **Strategy Optimization** -- Scores and ranks approaches by success rate
- **Site-Specific Learning** -- Remembers what works on each domain
- **Transfer Learning** -- Applies patterns from one site to similar sites

### Data Extraction

- **Content Types** -- Text, links, images, tables, forms, and structured data (JSON-LD, Open Graph, microdata)
- **Targeted Extraction** -- CSS selectors and XPath support
- **Pattern Matching** -- Built-in extractors for emails, phone numbers, and URLs

### Workflow Automation

- **Workflow Engine** -- Define multi-step workflows with conditions, loops, and variables
- **Templates** -- Save and reuse workflow definitions
- **Priority Queue** -- Concurrent execution with configurable limits
- **Webhooks and Callbacks** -- Event-driven integration with external systems

### Monitoring and Debugging

- **Action Logging** -- Every browser action recorded with timestamps and outcomes
- **Performance Metrics** -- Mean, p50, p95, p99 for all operations
- **Resource Monitoring** -- CPU, memory, disk, and network tracking
- **Live DOM Inspector** -- Inspect and highlight elements in real-time
- **Video Recording** -- Capture browser sessions as frame sequences
- **Web Dashboard** -- Browser-based monitoring at `http://localhost:8080`

### External Integrations

- **AI Providers** -- OpenAI GPT-4, Anthropic Claude, Google Cloud Vision
- **CAPTCHA Services** -- 2Captcha, Anti-Captcha, Capsolver
- **Notifications** -- Slack webhooks, email via SMTP
- **Storage** -- SQLite database, AWS S3, Google Cloud Storage
- **Automation Platforms** -- Zapier webhooks, Selenium Grid, Puppeteer bridge

## Architecture

```
+------------------------------------------------------------------+
|                     Omega Browser Agent                            |
+------------------------------------------------------------------+
|                                                                    |
|  OmegaBrowserAgent (Orchestrator)                                  |
|    |                                                               |
|    +-- DOMReader         Reads live page structure                 |
|    +-- ActionExecutor    Performs human-like interactions           |
|    +-- DecisionEngine    AI-powered task planning                  |
|    +-- MemorySystem      Persists learned patterns                 |
|    +-- LearningEngine    Optimizes strategies over time            |
|    +-- CaptchaSolver     Detects and solves CAPTCHAs               |
|    +-- HumanBehavior     Simulates realistic interaction           |
|    +-- DataExtractor     Extracts and structures page content      |
|    +-- BrowserCore       Manages browser lifecycle and stealth     |
|    +-- AIEngine          Multi-model AI with fallback              |
|    +-- WorkflowEngine    Multi-step automation with conditions     |
|    +-- Monitoring        Logging, metrics, and dashboards          |
|    +-- Integrations      External service connections              |
|                                                                    |
|  +------------------------------------------------------------+   |
|  |                   Playwright Core                           |   |
|  |            (Chromium / Firefox / WebKit)                    |   |
|  +------------------------------------------------------------+   |
+------------------------------------------------------------------+
```

## Installation

### Prerequisites

- Python 3.8 or later
- pip package manager

### Standard Installation

```bash
# Clone the repository
git clone https://github.com/your-org/omega-browser-agent.git
cd omega-browser-agent

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium
```

### With AI Features

```bash
pip install -e ".[ai]"
```

### With Development Tools

```bash
pip install -e ".[dev]"
```

### Docker Installation

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f agent
```

The Docker setup includes:
- The browser agent (with 4 GB memory limit, 2 GB shared memory)
- Redis for caching and rate limiting
- Prometheus for metrics collection

## Quick Start

### Python API

```python
import asyncio
from omega_agent import OmegaBrowserAgent

async def main():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com")
        await agent.click("Get Started")
        await agent.fill("Search", "AI agents")
        data = await agent.extract_content()
        print(data)

asyncio.run(main())
```

### Context Manager

The agent supports async context managers for automatic cleanup:

```python
async with OmegaBrowserAgent() as agent:
    # Browser is initialized on entry
    await agent.goto("https://example.com")
    # Browser is closed on exit
```

### Task Execution

Let the AI plan and execute a high-level task:

```python
async with OmegaBrowserAgent() as agent:
    await agent.goto("https://reddit.com")
    result = await agent.execute_task("Find the top post on the front page")
    print(result)
```

### CLI

```bash
# Browse a website interactively
omega-agent browse https://example.com

# Search the web
omega-agent search "AI browser automation" --engine google

# Extract data
omega-agent extract https://news.ycombinator.com --type links --output results.json

# Execute a task
omega-agent task "Find the latest news" --url https://news.google.com
```

## Configuration

### Environment Variables

Create a `.env` file based on `.env.example`:

```env
OPENAI_API_KEY=your_openai_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here
CAPTCHA_API_KEY=your_2captcha_api_key_here
HEADLESS=false
BROWSER_WIDTH=1920
BROWSER_HEIGHT=1080
MEMORY_DIR=.omega_memory
LOG_LEVEL=INFO
```

### Programmatic Configuration

```python
config = {
    "ai_model": "gpt-4",
    "captcha_api_key": "YOUR_KEY",
    "headless": True,
}

agent = OmegaBrowserAgent(config=config)
```

### Configuration File

Create `omega_agent.yaml` or `omega_agent.json` in your working directory. The agent auto-discovers these files. See `omega_agent/config.py` for the full default configuration schema covering agent settings, browser options, AI provider configuration, CAPTCHA services, memory, monitoring, network, human behavior, security, and integrations.

## Examples

See the [examples directory](examples/README.md) for complete working examples covering:

- Google search automation
- Form filling
- Data extraction from news sites
- AI-powered task execution
- CAPTCHA handling
- Self-learning workflows

## API Reference

See the [API reference](api/README.md) for detailed documentation of every class and method, including:

- `OmegaBrowserAgent` -- Main orchestrator
- `BrowserCore` -- Browser lifecycle and stealth
- `DOMReader` -- DOM analysis and element finding
- `ActionExecutor` -- Human-like interactions
- `DecisionEngine` -- AI task planning
- `AIEngine` -- Multi-model AI integration
- `CaptchaSolver` / `CaptchaSolverV2` -- CAPTCHA handling
- `DataExtractor` / `DataExtractorV2` -- Content extraction
- `WorkflowEngine` -- Multi-step automation
- `Monitoring` -- Logging and metrics
- `Integrations` -- External service connections

## User Guides

Detailed guides are available in the [guides directory](guides/README.md):

- Getting Started
- Browser Automation
- CAPTCHA Solving
- AI Integration
- Workflow Automation
- Monitoring and Debugging
- Advanced Features

## Contributing

See [CONTRIBUTING.md](../CONTRIBUTING.md) for guidelines on:

- Setting up the development environment
- Code style and standards
- Testing requirements
- Pull request process

## License

This project is licensed under the MIT License. See the [LICENSE](../LICENSE) file for details.
