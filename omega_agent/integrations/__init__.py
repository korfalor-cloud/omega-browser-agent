"""
Omega Browser Agent - Enhanced Integrations Package

Provides modular integrations for Slack, Email, Webhooks, and Zapier.
"""

from .slack import SlackIntegration
from .email import EmailIntegration
from .webhook import WebhookSystem
from .zapier import ZapierIntegration

__all__ = [
    "SlackIntegration",
    "EmailIntegration",
    "WebhookSystem",
    "ZapierIntegration",
]
