# Contributing to Omega Browser Agent

Thank you for your interest in contributing to Omega Browser Agent. This document explains how to set up your development environment, the coding standards we follow, and how to submit changes.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Project Structure](#project-structure)
- [Coding Standards](#coding-standards)
- [Testing](#testing)
- [Submitting Changes](#submitting-changes)
- [Reporting Issues](#reporting-issues)

## Code of Conduct

Be respectful, constructive, and professional. We are building software together and welcome contributions from everyone.

## Getting Started

### Prerequisites

- Python 3.8 or later
- Git
- pip

### Fork and Clone

```bash
# Fork the repository on GitHub, then:
git clone https://github.com/YOUR_USERNAME/omega-browser-agent.git
cd omega-browser-agent
git remote add upstream https://github.com/ORIGINAL_ORG/omega-browser-agent.git
```

## Development Setup

```bash
# Create a virtual environment
python -m venv venv
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate   # Windows

# Install in editable mode with dev dependencies
pip install -e ".[ai,dev]"

# Install Playwright browsers
playwright install chromium

# Copy environment config
cp .env.example .env
# Edit .env with your API keys

# Verify installation
python test_installation.py
```

## Project Structure

```
omega-browser-agent/
|-- omega_agent/               # Main package
|   |-- __init__.py            # Public API exports
|   |-- agent.py               # Main orchestrator
|   |-- browser_core.py        # Browser lifecycle, fingerprinting, stealth
|   |-- dom_reader.py          # DOM reading and element finding
|   |-- action_executor.py     # Human-like action execution
|   |-- decision_engine.py     # AI task planning
|   |-- ai_engine.py           # Multi-model AI integration
|   |-- captcha_solver.py      # CAPTCHA solving (v1)
|   |-- captcha_solver_v2.py   # CAPTCHA solving (v2)
|   |-- human_behavior.py      # Human simulation (v1)
|   |-- human_behavior_v2.py   # Human simulation (v2)
|   |-- data_extractor.py      # Content extraction (v1)
|   |-- data_extractor_v2.py   # Content extraction (v2)
|   |-- memory_system.py       # Persistent memory
|   |-- learning_engine.py     # Strategy optimization
|   |-- memory_learning.py     # Advanced learning
|   |-- workflow_engine.py     # Workflow automation
|   |-- monitoring.py          # Logging, metrics, dashboard
|   |-- integrations.py        # External services
|   |-- config.py              # Configuration system
|   |-- cli.py                 # Command-line interface
|   +-- ...                    # Additional modules
|-- tests/                     # Test suite
|-- docs/                      # Documentation
|-- main.py                    # Example usage
|-- setup.py                   # Package setup
|-- requirements.txt           # Dependencies
|-- Dockerfile                 # Docker build
|-- docker-compose.yml         # Docker services
+-- .github/workflows/         # CI/CD
```

## Coding Standards

### Python Style

- Follow PEP 8
- Use 4 spaces for indentation (no tabs)
- Maximum line length: 120 characters
- Use type hints for function signatures
- Use docstrings for all public classes and methods

### Type Hints

```python
from typing import Optional, Dict, Any, List

async def extract_content(self, content_type: str = "all") -> Dict[str, Any]:
    """Extract content from the current page."""
    ...
```

### Docstrings

Use Google-style docstrings:

```python
async def goto(self, url: str, wait_until: str = "domcontentloaded") -> None:
    """Navigate to a URL with human-like behavior.

    Args:
        url: The target URL to navigate to.
        wait_until: Playwright load state. One of "load",
            "domcontentloaded", or "networkidle".

    Raises:
        RuntimeError: If the agent has not been initialized.
    """
```

### Naming Conventions

- Classes: `PascalCase` (e.g., `OmegaBrowserAgent`, `CaptchaSolver`)
- Functions and methods: `snake_case` (e.g., `extract_content`, `get_page_state`)
- Private methods: `_leading_underscore` (e.g., `_inject_stealth`)
- Constants: `UPPER_SNAKE_CASE` (e.g., `DEFAULT_CONFIG`, `ENV_PREFIX`)
- Files: `snake_case.py`

### Imports

```python
# Standard library first
import asyncio
import json
from typing import Optional, Dict, Any

# Third-party second
from playwright.async_api import Page, ElementHandle
from bs4 import BeautifulSoup

# Local imports third
from .dom_reader import DOMReader
from .human_behavior import HumanBehavior
```

### Async Code

- All browser interaction methods must be `async`
- Use `asyncio.sleep()` for delays, never `time.sleep()`
- Use `async with` for resource management

### Error Handling

- Raise specific exceptions rather than generic `Exception`
- Document exceptions in docstrings
- Use try/except with specific exception types
- Log errors with context

## Testing

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=omega_agent

# Run specific test file
pytest tests/test_browser_integration.py

# Run with verbose output
pytest -v
```

### Writing Tests

Place tests in the `tests/` directory. Use `pytest-asyncio` for async tests:

```python
import pytest
from omega_agent import OmegaBrowserAgent

@pytest.mark.asyncio
async def test_goto():
    async with OmegaBrowserAgent() as agent:
        await agent.goto("https://example.com")
        title = await agent.get_page_title()
        assert "Example" in title
```

### Test Categories

- `tests/test_browser_integration.py`: Browser interaction tests
- `tests/test_advanced_features.py`: Advanced feature tests
- `tests/test_real_ai.py`: AI integration tests (requires API keys)
- `tests/test_all_features.py`: Comprehensive feature tests

## Submitting Changes

### Branch Naming

- Feature: `feature/description`
- Bug fix: `fix/description`
- Docs: `docs/description`

### Commit Messages

Write clear, descriptive commit messages:

```
Add proxy rotation support to BrowserCore

- Implement round-robin and random proxy selection
- Add failure tracking with automatic skip
- Support loading proxies from file
- Add tests for proxy management
```

### Pull Request Process

1. Create a feature branch from `master`:
   ```bash
   git checkout -b feature/my-feature
   ```
2. Make your changes
3. Add or update tests
4. Update documentation if needed
5. Run the test suite:
   ```bash
   pytest
   ```
6. Commit your changes with a descriptive message
7. Push to your fork:
   ```bash
   git push origin feature/my-feature
   ```
8. Open a pull request against `master`
9. Describe what your changes do and why
10. Link any related issues

### Pull Request Guidelines

- Keep PRs focused on a single change
- Include tests for new functionality
- Update documentation for user-facing changes
- Ensure all tests pass before submitting
- Be responsive to review feedback

## Reporting Issues

### Bug Reports

Include:
- Python version
- OS and version
- Steps to reproduce
- Expected behavior
- Actual behavior
- Error messages and tracebacks
- Relevant configuration

### Feature Requests

Include:
- The problem you are trying to solve
- Your proposed solution
- Alternatives you have considered
- Any relevant examples

## Areas for Contribution

High-impact areas where contributions are welcome:

- **New CAPTCHA solvers**: Support for additional CAPTCHA types
- **Browser compatibility**: Testing and fixes for Firefox and WebKit
- **Documentation**: Examples, guides, and API documentation
- **Testing**: Integration tests, edge case coverage
- **Performance**: Memory usage, speed optimizations
- **Stealth**: New anti-detection techniques
- **Integrations**: Additional external service connectors
