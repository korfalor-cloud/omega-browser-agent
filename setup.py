from setuptools import setup, find_packages

setup(
    name="omega-browser-agent",
    version="0.1.0",
    description="A fully live, DOM-interactive AI browser agent",
    author="Omega Team",
    packages=find_packages(),
    python_requires=">=3.8",
    install_requires=[
        "playwright>=1.40.0",
        "asyncio",
        "aiohttp",
        "beautifulsoup4",
        "lxml",
        "Pillow",
        "numpy",
        "python-dotenv",
        "pydantic",
        "typing-extensions",
    ],
    extras_require={
        "ai": [
            "openai",
            "anthropic",
        ],
        "dev": [
            "pytest",
            "pytest-asyncio",
            "black",
            "flake8",
        ],
    },
    entry_points={
        "console_scripts": [
            "omega-agent=omega_agent.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
)
