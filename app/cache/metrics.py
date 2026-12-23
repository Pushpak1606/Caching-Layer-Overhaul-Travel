"""Thread-safe lightweight cache observability metrics (per-process)."""

import threading
from typing import Any


class CacheMetrics:
    """Tracks cache hits, misses, bypasses, errors, invalidations, and latencies."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.hits = 0
            self.misses = 0
            self.bypasses = 0
            self.errors = 0
            self.writes = 0
            self.invalidations = 0
            self.total_db_queries = 0
            self.total_requests = 0
            self.redis_op_time_ms = 0.0
            self.redis_ops = 0
            self.api_response_time_ms = 0.0

    def record_hit(self, redis_ms: float = 0.0) -> None:
        with self._lock:
            self.hits += 1
            self.redis_op_time_ms += redis_ms
            self.redis_ops += 1

    def record_miss(self, redis_ms: float = 0.0) -> None:
        with self._lock:
            self.misses += 1
            self.redis_op_time_ms += redis_ms
            self.redis_ops += 1

    def record_bypass(self) -> None:
        with self._lock:
            self.bypasses += 1

    def record_error(self) -> None:
        with self._lock:
            self.errors += 1

    def record_write(self, redis_ms: float = 0.0) -> None:
        with self._lock:
            self.writes += 1
            self.redis_op_time_ms += redis_ms
            self.redis_ops += 1

    def record_invalidation(self, count: int = 1) -> None:
        with self._lock:
            self.invalidations += count

    def record_request(self, db_queries: int, duration_ms: float) -> None:
        with self._lock:
            self.total_requests += 1
            self.total_db_queries += db_queries
            self.api_response_time_ms += duration_ms

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            lookups = self.hits + self.misses
            hit_ratio = round((self.hits / lookups) * 100, 2) if lookups > 0 else 0.0
            avg_db_queries = (
                round(self.total_db_queries / self.total_requests, 3)
                if self.total_requests > 0
                else 0.0
            )
            avg_redis_ms = (
                round(self.redis_op_time_ms / self.redis_ops, 3) if self.redis_ops > 0 else 0.0
            )
            avg_api_ms = (
                round(self.api_response_time_ms / self.total_requests, 3)
                if self.total_requests > 0
                else 0.0
            )
            return {
                "hits": self.hits,
                "misses": self.misses,
                "bypasses": self.bypasses,
                "errors": self.errors,
                "writes": self.writes,
                "invalidations": self.invalidations,
                "hit_ratio_percent": hit_ratio,
                "total_requests": self.total_requests,
                "total_db_queries": self.total_db_queries,
                "db_queries_per_request": avg_db_queries,
                "avg_redis_op_ms": avg_redis_ms,
                "avg_api_response_ms": avg_api_ms,
                "scope": "per-process",
            }


metrics = CacheMetrics()
