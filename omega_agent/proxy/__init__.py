"""
Omega Browser Agent - Advanced Proxy Management

Provides proxy pool management, health checking, automatic rotation,
failure tracking, geographic routing, and multi-protocol support.
"""

from .manager import (
    ProxyConfig,
    ProxyEntry,
    ProxyProtocol,
    ProxyStatus,
    ProxyManager,
)
from .providers import (
    ProxyProvider,
    BrightDataProvider,
    OxylabsProvider,
    SmartproxyProvider,
    CustomListProvider,
    ScrapedProvider,
    ProviderManager,
)
from .strategies import (
    RotationStrategy,
    RoundRobinStrategy,
    RandomStrategy,
    LeastUsedStrategy,
    FastestResponseStrategy,
    GeographicStrategy,
    SessionPersistenceStrategy,
    StickySessionStrategy,
    StrategyFactory,
)
from .monitoring import (
    ProxyMonitor,
    ProxyMetrics,
    AlertLevel,
    Alert,
    ProxyReport,
)

__all__ = [
    # Manager
    "ProxyConfig",
    "ProxyEntry",
    "ProxyProtocol",
    "ProxyStatus",
    "ProxyManager",
    # Providers
    "ProxyProvider",
    "BrightDataProvider",
    "OxylabsProvider",
    "SmartproxyProvider",
    "CustomListProvider",
    "ScrapedProvider",
    "ProviderManager",
    # Strategies
    "RotationStrategy",
    "RoundRobinStrategy",
    "RandomStrategy",
    "LeastUsedStrategy",
    "FastestResponseStrategy",
    "GeographicStrategy",
    "SessionPersistenceStrategy",
    "StickySessionStrategy",
    "StrategyFactory",
    # Monitoring
    "ProxyMonitor",
    "ProxyMetrics",
    "AlertLevel",
    "Alert",
    "ProxyReport",
]
