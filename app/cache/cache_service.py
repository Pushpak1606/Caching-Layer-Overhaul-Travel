"""Redis Cache-Aside service with stampede protection and safe fallbacks."""

import logging
import random
import time
import uuid
from collections.abc import Callable
from typing import Any

from redis.exceptions import RedisError

from app.cache.cache_keys import build_lock_key
from app.cache.metrics import metrics
from app.cache.redis_client import get_redis_client
from app.config import get_settings
from app.utils.formatting import from_json, to_json

logger = logging.getLogger(__name__)

# Atomic compare-and-delete Lua script so only the lock owner can release a lock.
_RELEASE_LOCK_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


def _apply_jitter(ttl_seconds: int, jitter_ratio: float) -> int:
    if ttl_seconds <= 1 or jitter_ratio <= 0:
        return max(1, ttl_seconds)
    spread = ttl_seconds * jitter_ratio
    jittered = ttl_seconds + random.uniform(-spread, spread)
    return max(1, int(round(jittered)))


class CacheService:
    """Provides safe, version-aware Cache-Aside operations over Redis."""

    def get(self, key: str) -> tuple[Any | None, str]:
        """Fetch a cached JSON value.

        Returns ``(value, status)`` where status is ``HIT``, ``MISS``, or ``ERROR``.
        """
        start = time.perf_counter()
        try:
            client = get_redis_client()
            raw = client.get(key)
            elapsed_ms = (time.perf_counter() - start) * 1000
            if raw is None:
                metrics.record_miss(elapsed_ms)
                return None, "MISS"
            try:
                value = from_json(raw)
            except (ValueError, TypeError) as exc:
                logger.warning("Corrupted cache entry for key '%s': %s", key, exc)
                self.delete(key)
                metrics.record_error()
                return None, "ERROR"
            metrics.record_hit(elapsed_ms)
            return value, "HIT"
        except RedisError as exc:
            logger.warning("Redis GET failed for key '%s': %s", key, exc)
            metrics.record_error()
            return None, "ERROR"

    def set(self, key: str, value: Any, ttl_seconds: int) -> bool:
        """Store a JSON-serialized value in Redis with jittered TTL."""
        settings = get_settings()
        ttl = _apply_jitter(ttl_seconds, settings.cache_ttl_jitter_ratio)
        start = time.perf_counter()
        try:
            payload = to_json(value)
            client = get_redis_client()
            client.setex(key, ttl, payload)
            elapsed_ms = (time.perf_counter() - start) * 1000
            metrics.record_write(elapsed_ms)
            return True
        except RedisError as exc:
            logger.warning("Redis SETEX failed for key '%s': %s", key, exc)
            metrics.record_error()
            return False

    def delete(self, key: str) -> bool:
        """Delete a single cache key safely (never uses KEYS/FLUSHDB)."""
        try:
            client = get_redis_client()
            client.delete(key)
            return True
        except RedisError as exc:
            logger.warning("Redis DELETE failed for key '%s': %s", key, exc)
            metrics.record_error()
            return False

    def _acquire_lock(self, lock_key: str, token: str, ttl_seconds: int) -> bool:
        try:
            client = get_redis_client()
            return bool(client.set(lock_key, token, nx=True, ex=ttl_seconds))
        except RedisError as exc:
            logger.warning("Redis lock acquire failed for '%s': %s", lock_key, exc)
            return False

    def _release_lock(self, lock_key: str, token: str) -> None:
        try:
            client = get_redis_client()
            client.eval(_RELEASE_LOCK_SCRIPT, 1, lock_key, token)
        except RedisError as exc:
            logger.warning("Redis lock release failed for '%s': %s", lock_key, exc)

    def get_or_set(
        self,
        key: str,
        ttl_seconds: int,
        loader: Callable[[], Any],
        *,
        use_stampede_lock: bool = True,
    ) -> tuple[Any, str]:
        """Cache-Aside read with optional per-key stampede lock and double-check.

        Returns ``(data, cache_status)`` where ``cache_status`` is one of
        ``HIT``, ``MISS``, ``BYPASS``, or ``ERROR``.
        """
        settings = get_settings()
        if not settings.cache_enabled:
            metrics.record_bypass()
            return loader(), "BYPASS"

        cached, status = self.get(key)
        if status == "HIT":
            return cached, "HIT"
        if status == "ERROR":
            # Redis unavailable or corrupted: fall back to PostgreSQL cleanly.
            return loader(), "ERROR"

        if not use_stampede_lock:
            value = loader()
            self.set(key, value, ttl_seconds)
            return value, "MISS"

        lock_key = build_lock_key(key)
        token = str(uuid.uuid4())
        acquired = self._acquire_lock(lock_key, token, settings.cache_lock_ttl_seconds)

        if acquired:
            try:
                # Double-check after acquiring lock in case another worker just filled it.
                recheck, recheck_status = self.get(key)
                if recheck_status == "HIT":
                    return recheck, "HIT"
                value = loader()
                self.set(key, value, ttl_seconds)
                return value, "MISS"
            finally:
                self._release_lock(lock_key, token)

        # Wait briefly for the lock holder to populate the cache.
        deadline = time.monotonic() + settings.cache_lock_wait_seconds
        while time.monotonic() < deadline:
            time.sleep(0.02)
            waited_value, waited_status = self.get(key)
            if waited_status == "HIT":
                return waited_value, "HIT"
            if waited_status == "ERROR":
                break

        # Bounded wait expired: fall back safely to PostgreSQL.
        value = loader()
        self.set(key, value, ttl_seconds)
        return value, "MISS"


cache_service = CacheService()
