# =============================================================================
# Omega Browser Agent - Multi-stage Docker Build
# =============================================================================

# --------------- Stage 1: Base image with system dependencies ---------------
FROM python:3.11-slim-bookworm AS base

# Prevent Python from writing .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system-level dependencies required by Playwright and Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Playwright browser dependencies
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libatspi2.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libwayland-client0 \
    # General utilities
    wget \
    curl \
    gnupg \
    && rm -rf /var/lib/apt/lists/*

# --------------- Stage 2: Python dependencies ---------------
FROM base AS deps

WORKDIR /app

# Copy only dependency files first for layer caching
COPY requirements.txt setup.py ./
COPY omega_agent/__init__.py omega_agent/__init__.py

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir \
    pytest \
    pytest-asyncio \
    pytest-cov

# --------------- Stage 3: Install Playwright browsers ---------------
FROM deps AS browsers

# Install Playwright browsers (Chromium, Firefox, WebKit)
RUN playwright install --with-deps chromium firefox webkit

# --------------- Stage 4: Application code ---------------
FROM browsers AS app

WORKDIR /app

# Copy the full application source
COPY . .

# Install the package itself in editable mode
RUN pip install --no-cache-dir -e ".[ai,dev]"

# Create directories for runtime data
RUN mkdir -p /app/.omega_memory /app/.omega_downloads /app/.omega_sessions

# Non-root user for security
RUN groupadd --gid 1000 omega && \
    useradd --uid 1000 --gid omega --shell /bin/bash --create-home omega && \
    chown -R omega:omega /app

USER omega

# Default environment
ENV HEADLESS=true \
    LOG_LEVEL=INFO \
    MEMORY_DIR=/app/.omega_memory

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import omega_agent; print('ok')" || exit 1

ENTRYPOINT ["python", "main.py"]

# --------------- Stage 5: Production (slim, no dev tools) ---------------
FROM app AS production

# Nothing extra needed -- app stage already has everything.
# This alias exists so docker-compose and CI can target "production" explicitly.
