"""Tests for Cache-Aside hits/misses, TTLs, key normalization, and non-caching of errors."""

from decimal import Decimal

import redis
from fastapi.testclient import TestClient

from app.cache.cache_keys import build_cache_key
from app.cache.cache_service import cache_service
from app.config import get_settings


def test_miss_then_hit_and_equivalent_data(client: TestClient, seeded_data: dict[str, int]) -> None:
    pid = seeded_data["goa_pkg_id"]
    r1 = client.get(f"/api/v1/packages/{pid}")
    assert r1.status_code == 200
    assert r1.headers["X-Cache"] == "MISS"

    r2 = client.get(f"/api/v1/packages/{pid}")
    assert r2.status_code == 200
    assert r2.headers["X-Cache"] == "HIT"
    assert r1.json()["data"] == r2.json()["data"]


def test_bypass_mode_when_cache_disabled(client: TestClient, seeded_data: dict[str, int]) -> None:
    settings = get_settings()
    settings.cache_enabled = False
    pid = seeded_data["goa_pkg_id"]
    r1 = client.get(f"/api/v1/packages/{pid}")
    r2 = client.get(f"/api/v1/packages/{pid}")
    assert r1.headers["X-Cache"] == "BYPASS"
    assert r2.headers["X-Cache"] == "BYPASS"
    assert r1.json()["data"] == r2.json()["data"]


def test_cache_key_ttl_is_set_and_regeneration(
    client: TestClient, seeded_data: dict[str, int], redis_client: redis.Redis
) -> None:
    pid = seeded_data["goa_pkg_id"]
    client.get(f"/api/v1/packages/{pid}")
    keys = list(redis_client.scan_iter("travel_test:v1:package:*"))
    assert len(keys) == 1
    ttl = redis_client.ttl(keys[0])
    assert 200 <= ttl <= 340

    # Delete key to simulate expiration and confirm regeneration.
    redis_client.delete(keys[0])
    r_after = client.get(f"/api/v1/packages/{pid}")
    assert r_after.status_code == 200
    assert r_after.headers["X-Cache"] == "MISS"


def test_errors_and_invalid_requests_are_not_cached(
    client: TestClient, redis_client: redis.Redis
) -> None:
    r_404 = client.get("/api/v1/packages/999999")
    assert r_404.status_code == 404
    r_422 = client.get("/api/v1/packages/not-a-number")
    assert r_422.status_code == 422
    assert list(redis_client.scan_iter("travel_test:*")) == []


def test_filter_order_normalization_and_pagination_isolation() -> None:
    k1 = build_cache_key(
        "packages",
        lang="en",
        revision=1,
        params={"min_price": Decimal("10000"), "max_price": Decimal("25000.00"), "page": 1},
    )
    k2 = build_cache_key(
        "packages",
        lang="en",
        revision=1,
        params={"page": 1, "max_price": Decimal("25000"), "min_price": Decimal("10000.00")},
    )
    k_page2 = build_cache_key(
        "packages",
        lang="en",
        revision=1,
        params={"page": 2, "max_price": Decimal("25000"), "min_price": Decimal("10000.00")},
    )
    assert k1 == k2
    assert k1 != k_page2
    assert cache_service.get(k1) == (None, "MISS")
