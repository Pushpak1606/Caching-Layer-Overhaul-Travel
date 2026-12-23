"""Reusable Redis connection pool manager."""

import logging
import threading

import redis

from app.config import get_settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    """Return a shared synchronous Redis client backed by a connection pool."""
    global _client
    if _client is not None:
        return _client
    with _lock:
        if _client is None:
            settings = get_settings()
            pool = redis.ConnectionPool.from_url(
                settings.redis_url,
                max_connections=settings.redis_max_connections,
                socket_connect_timeout=settings.redis_connect_timeout,
                socket_timeout=settings.redis_socket_timeout,
                decode_responses=True,
            )
            _client = redis.Redis(connection_pool=pool)
    return _client


def set_redis_client(client: redis.Redis | None) -> None:
    """Override the global Redis client (used by tests)."""
    global _client
    with _lock:
        _client = client


def check_redis_health() -> tuple[bool, str | None]:
    """Ping Redis and return ``(is_healthy, error_message)``."""
    try:
        client = get_redis_client()
        ok = bool(client.ping())
        return ok, None if ok else "ping returned false"
    except Exception as exc:
        logger.warning("Redis health check failed: %s", exc)
        return False, str(exc)
