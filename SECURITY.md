# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 0.2.x   | Yes                |
| 0.1.x   | No                 |
| < 0.1   | No                 |

## Reporting a Vulnerability

If you discover a security vulnerability in Omega Browser Agent, please report it responsibly.

**Do not open a public GitHub issue for security vulnerabilities.**

### How to Report

Send an email to the project maintainers with:

1. A description of the vulnerability
2. Steps to reproduce
3. Potential impact
4. Suggested fix (if you have one)

### What to Expect

- Acknowledgment of your report within 48 hours
- An assessment of the vulnerability within 7 days
- A fix or mitigation plan within 30 days (for confirmed vulnerabilities)
- Credit in the release notes (unless you prefer to remain anonymous)

## Security Considerations

### API Keys and Credentials

Omega Browser Agent handles several types of sensitive credentials:

- **AI API keys** (OpenAI, Anthropic)
- **CAPTCHA service keys** (2Captcha, Anti-Captcha)
- **Proxy credentials** (username/password)
- **SMTP credentials** (email notifications)
- **Cloud storage keys** (AWS, GCS)
- **Webhook URLs** (Slack, Zapier)

**Best practices:**

- Never commit API keys or credentials to version control
- Use environment variables or `.env` files (excluded via `.gitignore`)
- Use the configuration system's environment variable support (`OMEGA_` prefix)
- Rotate keys periodically
- Use the minimum required permissions for each key

### Session Data

The agent stores session data on disk:

- `.omega_sessions/` -- Browser session state (cookies, localStorage)
- `.omega_memory/` -- Learned strategies and patterns
- `.omega_workflows/` -- Workflow definitions
- `.omega_logs/` -- Action logs
- `.omega_downloads/` -- Downloaded files

**Protect these directories** from unauthorized access, as they may contain authentication cookies and session tokens.

### Stealth and Anti-Detection

The agent includes stealth features designed to make browser automation appear more human-like. These features are intended for legitimate use cases such as:

- Testing your own websites
- Automating tasks on sites you have authorization to access
- Research and data collection within legal boundaries

Users are responsible for ensuring their use complies with the terms of service of the websites they interact with and all applicable laws.

### Network Security

- The agent makes HTTP requests to external services (AI APIs, CAPTCHA services, notification webhooks)
- All API communication should use HTTPS
- Proxy connections should use authenticated proxies when possible
- The web dashboard (`localhost:8080`) should not be exposed to the public internet

### Docker Security

The Docker image:

- Runs as a non-root user (`omega`)
- Uses resource limits (memory, CPU)
- Includes a health check
- Does not store secrets in the image

When deploying with Docker:

- Use Docker secrets or environment variables for credentials
- Do not expose internal ports to the public internet
- Use the provided `docker-compose.yml` resource limits
- Keep the base image updated

### Dependencies

The project depends on third-party packages. To minimize supply chain risk:

- Dependencies are pinned in `requirements.txt`
- Run `pip audit` or use GitHub Dependabot to check for known vulnerabilities
- Review dependency changes in pull requests

### Configuration Validation

The configuration system validates inputs to prevent:

- Invalid timeout values that could cause hangs
- Out-of-range port numbers
- Invalid log levels
- Missing required fields

Validation errors raise `ValidationError` with descriptive messages.

## Responsible Use

This tool interacts with web browsers and websites. Users must:

- Comply with the terms of service of websites they interact with
- Respect `robots.txt` and rate limits
- Obtain proper authorization before automating interactions with third-party services
- Handle personal data in accordance with applicable privacy laws
- Not use this tool for unauthorized access, credential stuffing, or other malicious purposes

## Security Updates

Security fixes are released as patch versions (e.g., 0.2.1) and documented in the [CHANGELOG](CHANGELOG.md). Subscribe to repository releases to stay informed.
