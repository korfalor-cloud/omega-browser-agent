"""
Caching system for Omega Browser Agent.

Provides multi-level caching (L1 in-memory LRU, L2 Redis), TTL support,
cache invalidation, decorators, and cache warming.
"""

import asyncio
import functools
import hashlib
import json
import logging
import pickle
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Cache entry
# ---------------------------------------------------------------------------

@dataclass
class CacheEntry:
    """Single cached item with metadata."""

    key: str
    value: Any
    created_at: float = field(default_factory=time.monotonic)
    ttl: Optional[float] = None  # seconds; None = no expiry
    hit_count: int = 0
    size_bytes: int = 0

    def is_expired(self) -> bool:
        if self.ttl is None:
            return False
        return (time.monotonic() - self.created_at) > self.ttl

    def touch(self) -> None:
        self.hit_count += 1


# ---------------------------------------------------------------------------
# L1 -- In-memory LRU cache
# ---------------------------------------------------------------------------

class LRUCache:
    """Thread-safe in-memory LRU cache with TTL and size limits."""

    def __init__(
        self,
        max_size: int = 1024,
        default_ttl: Optional[float] = 300.0,
        max_memory_bytes: int = 50 * 1024 * 1024,  # 50 MB
    ):
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._max_memory_bytes = max_memory_bytes
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        self._current_bytes = 0

        # Stats
        self.hits = 0
        self.misses = 0

    # -- core CRUD ----------------------------------------------------------

    def get(self, key: str) -> Tuple[bool, Any]:
        """Return (found, value). Evicts expired entries lazily."""
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                self.misses += 1
                return False, None
            if entry.is_expired():
                self._remove(key)
                self.misses += 1
                return False, None
            # Move to end (most recently used)
            self._cache.move_to_end(key)
            entry.touch()
            self.hits += 1
            return True, entry.value

    def put(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        ttl = ttl if ttl is not None else self._default_ttl
        size = self._estimate_size(value)
        with self._lock:
            if key in self._cache:
                old = self._cache[key]
                self._current_bytes -= old.size_bytes
                del self._cache[key]
            # Evict until we fit
            while len(self._cache) >= self._max_size or (
                self._current_bytes + size > self._max_memory_bytes and self._cache
            ):
                self._evict_one()
            self._cache[key] = CacheEntry(
                key=key, value=value, ttl=ttl, size_bytes=size
            )
            self._current_bytes += size

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._remove(key)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
            self._current_bytes = 0

    def contains(self, key: str) -> bool:
        found, _ = self.get(key)
        return found

    @property
    def size(self) -> int:
        return len(self._cache)

    # -- eviction -----------------------------------------------------------

    def _evict_one(self) -> None:
        if not self._cache:
            return
        # Evict the least recently used entry (front of the OrderedDict)
        key, entry = next(iter(self._cache.items()))
        self._current_bytes -= entry.size_bytes
        del self._cache[key]
        logger.debug("LRU evicted key=%s", key)

    def _remove(self, key: str) -> bool:
        entry = self._cache.pop(key, None)
        if entry is not None:
            self._current_bytes -= entry.size_bytes
            return True
        return False

    def evict_expired(self) -> int:
        """Remove all expired entries. Returns count removed."""
        removed = 0
        with self._lock:
            expired_keys = [k for k, v in self._cache.items() if v.is_expired()]
            for key in expired_keys:
                self._remove(key)
                removed += 1
        return removed

    # -- helpers ------------------------------------------------------------

    @staticmethod
    def _estimate_size(value: Any) -> int:
        try:
            return len(pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL))
        except Exception:
            return 64  # fallback estimate

    def stats(self) -> Dict[str, Any]:
        total = self.hits + self.misses
        return {
            "size": self.size,
            "max_size": self._max_size,
            "current_bytes": self._current_bytes,
            "max_bytes": self._max_memory_bytes,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": self.hits / total if total else 0.0,
        }


# ---------------------------------------------------------------------------
# L2 -- Redis cache
# ---------------------------------------------------------------------------

class RedisCache:
    """Async Redis cache wrapper with serialization and TTL."""

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        prefix: str = "omega:cache:",
        default_ttl: Optional[float] = 600.0,
        serializer: str = "pickle",  # "pickle" | "json"
    ):
        self._redis_url = redis_url
        self._prefix = prefix
        self._default_ttl = default_ttl
        self._serializer = serializer
        self._redis = None  # lazy-initialized
        self._lock = asyncio.Lock()
        self.hits = 0
        self.misses = 0

    async def _ensure_client(self):
        if self._redis is None:
            async with self._lock:
                if self._redis is None:
                    try:
                        import redis.asyncio as aioredis
                        self._redis = aioredis.from_url(
                            self._redis_url,
                            decode_responses=False,
                        )
                        logger.info("Redis cache connected to %s", self._redis_url)
                    except ImportError:
                        logger.warning("redis package not installed; RedisCache disabled")
                        raise
                    except Exception as exc:
                        logger.error("Redis connection failed: %s", exc)
                        raise

    def _full_key(self, key: str) -> str:
        return f"{self._prefix}{key}"

    def _serialize(self, value: Any) -> bytes:
        if self._serializer == "json":
            return json.dumps(value, default=str).encode("utf-8")
        return pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)

    def _deserialize(self, data: bytes) -> Any:
        if self._serializer == "json":
            return json.loads(data.decode("utf-8"))
        return pickle.loads(data)

    async def get(self, key: str) -> Tuple[bool, Any]:
        try:
            await self._ensure_client()
            raw = await self._redis.get(self._full_key(key))
            if raw is None:
                self.misses += 1
                return False, None
            self.hits += 1
            return True, self._deserialize(raw)
        except Exception as exc:
            logger.error("Redis GET error for key=%s: %s", key, exc)
            return False, None

    async def put(self, key: str, value: Any, ttl: Optional[float] = None) -> bool:
        ttl = ttl if ttl is not None else self._default_ttl
        try:
            await self._ensure_client()
            data = self._serialize(value)
            full_key = self._full_key(key)
            if ttl is not None:
                await self._redis.setex(full_key, int(ttl), data)
            else:
                await self._redis.set(full_key, data)
            return True
        except Exception as exc:
            logger.error("Redis SET error for key=%s: %s", key, exc)
            return False

    async def delete(self, key: str) -> bool:
        try:
            await self._ensure_client()
            result = await self._redis.delete(self._full_key(key))
            return result > 0
        except Exception as exc:
            logger.error("Redis DEL error for key=%s: %s", key, exc)
            return False

    async def clear(self, pattern: Optional[str] = None) -> int:
        """Delete keys matching pattern (default: all keys with prefix)."""
        try:
            await self._ensure_client()
            pattern = pattern or f"{self._prefix}*"
            count = 0
            async for key in self._redis.scan_iter(match=pattern, count=500):
                await self._redis.delete(key)
                count += 1
            return count
        except Exception as exc:
            logger.error("Redis CLEAR error: %s", exc)
            return 0

    async def exists(self, key: str) -> bool:
        try:
            await self._ensure_client()
            return bool(await self._redis.exists(self._full_key(key)))
        except Exception:
            return False

    async def ttl_remaining(self, key: str) -> Optional[int]:
        try:
            await self._ensure_client()
            val = await self._redis.ttl(self._full_key(key))
            return val if val >= 0 else None
        except Exception:
            return None

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.close()
            self._redis = None

    def stats(self) -> Dict[str, Any]:
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": self.hits / total if total else 0.0,
        }


# ---------------------------------------------------------------------------
# Multi-level cache (L1 memory + L2 Redis)
# ---------------------------------------------------------------------------

class MultiLevelCache:
    """Two-tier cache: L1 in-memory LRU followed by L2 Redis."""

    def __init__(
        self,
        l1: Optional[LRUCache] = None,
        l2: Optional[RedisCache] = None,
        l1_ttl: float = 60.0,
        l2_ttl: float = 600.0,
        promote_on_l2_hit: bool = True,
    ):
        self.l1 = l1 or LRUCache(default_ttl=l1_ttl)
        self.l2 = l2 or RedisCache(default_ttl=l2_ttl)
        self._l1_ttl = l1_ttl
        self._l2_ttl = l2_ttl
        self._promote = promote_on_l2_hit

    async def get(self, key: str) -> Tuple[bool, Any]:
        # Check L1
        found, value = self.l1.get(key)
        if found:
            return True, value
        # Check L2
        found, value = await self.l2.get(key)
        if found:
            if self._promote:
                self.l1.put(key, value, ttl=self._l1_ttl)
            return True, value
        return False, None

    async def put(
        self, key: str, value: Any, ttl_l1: Optional[float] = None, ttl_l2: Optional[float] = None
    ) -> None:
        self.l1.put(key, value, ttl=ttl_l1 or self._l1_ttl)
        await self.l2.put(key, value, ttl=ttl_l2 or self._l2_ttl)

    async def delete(self, key: str) -> None:
        self.l1.delete(key)
        await self.l2.delete(key)

    async def clear(self) -> None:
        self.l1.clear()
        await self.l2.clear()

    def stats(self) -> Dict[str, Any]:
        return {"l1": self.l1.stats(), "l2": self.l2.stats()}


# ---------------------------------------------------------------------------
# Cache invalidation
# ---------------------------------------------------------------------------

class CacheInvalidator:
    """Tag-based and pattern-based cache invalidation."""

    def __init__(self, cache: MultiLevelCache):
        self._cache = cache
        self._tag_index: Dict[str, Set[str]] = {}  # tag -> set of keys
        self._key_tags: Dict[str, Set[str]] = {}  # key -> set of tags
        self._lock = threading.Lock()

    def tag(self, key: str, tags: Union[str, List[str]]) -> None:
        if isinstance(tags, str):
            tags = [tags]
        with self._lock:
            for tag in tags:
                self._tag_index.setdefault(tag, set()).add(key)
                self._key_tags.setdefault(key, set()).add(tag)

    async def invalidate_tag(self, tag: str) -> int:
        with self._lock:
            keys = list(self._tag_index.get(tag, set()))
        for key in keys:
            await self._cache.delete(key)
            with self._lock:
                for t in self._key_tags.pop(key, set()):
                    if t in self._tag_index:
                        self._tag_index[t].discard(key)
        return len(keys)

    async def invalidate_key(self, key: str) -> None:
        await self._cache.delete(key)
        with self._lock:
            for t in self._key_tags.pop(key, set()):
                if t in self._tag_index:
                    self._tag_index[t].discard(key)

    async def invalidate_all(self) -> None:
        await self._cache.clear()
        with self._lock:
            self._tag_index.clear()
            self._key_tags.clear()


# ---------------------------------------------------------------------------
# Cache warming
# ---------------------------------------------------------------------------

class CacheWarmer:
    """Pre-loads cache entries from a data source."""

    def __init__(self, cache: MultiLevelCache):
        self._cache = cache
        self._warmup_registry: List[Tuple[str, Callable, Optional[float]]] = []

    def register(self, key: str, loader: Callable, ttl: Optional[float] = None) -> None:
        """Register a key + async/sync loader for warming."""
        self._warmup_registry.append((key, loader, ttl))

    async def warm_up(self, concurrency: int = 10) -> int:
        """Execute all registered loaders and populate the cache."""
        sem = asyncio.Semaphore(concurrency)
        loaded = 0

        async def _load(key: str, loader: Callable, ttl: Optional[float]):
            nonlocal loaded
            async with sem:
                try:
                    if asyncio.iscoroutinefunction(loader):
                        value = await loader()
                    else:
                        value = loader()
                    await self._cache.put(key, value, ttl_l2=ttl)
                    loaded += 1
                except Exception as exc:
                    logger.warning("Cache warm-up failed for key=%s: %s", key, exc)

        tasks = [asyncio.create_task(_load(k, l, t)) for k, l, t in self._warmup_registry]
        await asyncio.gather(*tasks)
        logger.info("Cache warm-up complete: %d/%d entries loaded", loaded, len(self._warmup_registry))
        return loaded


# ---------------------------------------------------------------------------
# Decorators
# ---------------------------------------------------------------------------

def make_cache_key(func: Callable, args: tuple, kwargs: dict) -> str:
    """Build a deterministic cache key from function name + arguments."""
    raw = f"{func.__module__}.{func.__qualname__}:{args}:{sorted(kwargs.items())}"
    return hashlib.sha256(raw.encode()).hexdigest()


def cached(
    cache: Optional[MultiLevelCache] = None,
    ttl: Optional[float] = None,
    key_builder: Optional[Callable] = None,
    prefix: str = "",
):
    """Decorator that caches synchronous function results in a MultiLevelCache.

    Falls back to a module-level LRU if no cache instance is supplied.
    """
    _cache = cache or MultiLevelCache()

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            kb = key_builder or make_cache_key
            cache_key = prefix + kb(func, args, kwargs)
            # Check L1 synchronously
            found, value = _cache.l1.get(cache_key)
            if found:
                return value
            result = func(*args, **kwargs)
            _cache.l1.put(cache_key, result, ttl=ttl)
            return result

        wrapper._cache = _cache
        return wrapper

    return decorator


def async_cached(
    cache: Optional[MultiLevelCache] = None,
    ttl: Optional[float] = None,
    key_builder: Optional[Callable] = None,
    prefix: str = "",
):
    """Decorator that caches async function results through the full multi-level cache."""
    _cache = cache or MultiLevelCache()

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            kb = key_builder or make_cache_key
            cache_key = prefix + kb(func, args, kwargs)
            found, value = await _cache.get(cache_key)
            if found:
                return value
            result = await func(*args, **kwargs)
            await _cache.put(cache_key, result, ttl_l2=ttl)
            return result

        wrapper._cache = _cache
        return wrapper

    return decorator
