# Omega Browser Agent

A fully live, DOM-interactive AI browser agent that browses the web like a human.

## Features

- **Live DOM Interaction** - Reads and interacts with page structure in real-time
- **Accessibility-First** - Uses ARIA roles and semantic structure
- **Human-Like Behavior** - Random delays, natural mouse movement
- **CAPTCHA Solving** - Multi-strategy approach (Vision AI, APIs, fallbacks)
- **Self-Learning** - Remembers successful strategies, evolves over time
- **Data Extraction** - Intelligent content extraction and storage

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    AI BROWSER AGENT                           │
├──────────────────────────────────────────────────────────────┤
│  Live DOM Reader → Decision Engine → Action Executor          │
│       ↓                  ↓                  ↓                │
│  Accessibility Tree   Memory System    Learning Engine        │
│       ↓                  ↓                  ↓                │
│  ┌─────────────────────────────────────────────────────┐    │
│  │              Playwright Core (Live Browser)          │    │
│  └─────────────────────────────────────────────────────┘    │
│       ↓                  ↓                  ↓                │
│  CAPTCHA Solver    Human Behavior    Data Extractor          │
└──────────────────────────────────────────────────────────────┘
```

## Installation

```bash
pip install -r requirements.txt
playwright install chromium
```

## Quick Start

```python
from omega_agent import OmegaBrowserAgent

async def main():
    agent = OmegaBrowserAgent()
    await agent.initialize()
    
    # Navigate and interact
    await agent.goto("https://example.com")
    await agent.click("Get Started")
    await agent.fill("Search", "AI agents")
    
    # Extract data
    data = await agent.extract_content()
    print(data)
    
    await agent.close()
```

## CAPTCHA Handling

The agent supports multiple CAPTCHA solving strategies:
1. **Vision AI** - Uses multimodal models to solve visual CAPTCHAs
2. **API Services** - 2Captcha, Anti-Captcha integration
3. **Human-in-the-Loop** - Pauses for manual solving when needed

## Self-Learning

The agent learns from interactions:
- Remembers successful selectors and strategies
- Adapts to website changes
- Builds a knowledge base of common patterns
