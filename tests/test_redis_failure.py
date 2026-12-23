"""Tests for Redis outage fallback, corrupted cache entries, recovery, and DB outage."""

import redis
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError

from app.cache.redis_client import set_redis_client
from app.services import package_service


class _BrokenRedis:
    """Minimal stub simulating an unavailable Redis server."""

    def get(self, key: str) -> None:
        raise RedisConnectionError("Simulated Redis outage on GET")

    def setex(self, key: str, ttl: int, value: str) -> None:
        raise RedisConnectionError("Simulated Redis outage on SETEX")

    def set(self, *args, **kwargs) -> bool:
        raise RedisConnectionError("Simulated Redis outage on SET")

    def delete(self, key: str) -> int:
        raise RedisConnectionError("Simulated Redis outage on DELETE")

    def ping(self) -> bool:
        raise RedisConnectionError("Simulated Redis outage on PING")


def test_redis_outage_falls_back_gracefully_and_recovers(
    client: TestClient,
    seeded_data: dict[str, int],
    admin_headers: dict[str, str],
    redis_client: redis.Redis,
) -> None:
    pid = seeded_data["goa_pkg_id"]

    # Prime Redis first with old price ₹15,000.00
    assert client.get(f"/api/v1/packages/{pid}").json()["data"]["price"] == "15000.00"
    assert client.get(f"/api/v1/packages/{pid}").headers["X-Cache"] == "HIT"

    # Simulate Redis outage during both read and write
    set_redis_client(_BrokenRedis())  # type: ignore[arg-type]

    r_outage = client.get(f"/api/v1/packages/{pid}")
    assert r_outage.status_code == 200
    assert r_outage.headers["X-Cache"] == "ERROR"
    assert r_outage.json()["data"]["price"] == "15000.00"

    patch = client.patch(
        f"/api/v1/packages/{pid}/price",
        json={"price": "19000.00"},
        headers=admin_headers,
    )
    assert patch.status_code == 200

    # Simulate Redis recovery: old ₹15,000 key is still in Redis, MUST NOT be returned!
    set_redis_client(redis_client)
    r_recovered = client.get(f"/api/v1/packages/{pid}")
    assert r_recovered.status_code == 200
    assert r_recovered.json()["data"]["price"] == "19000.00"
    assert r_recovered.headers["X-Cache"] == "MISS"


def test_corrupted_redis_entry_is_recovered(
    client: TestClient,
    seeded_data: dict[str, int],
    redis_client: redis.Redis,
) -> None:
    pid = seeded_data["goa_pkg_id"]
    assert client.get(f"/api/v1/packages/{pid}").status_code == 200
    keys = list(redis_client.scan_iter("travel_test:v1:package:*"))
    assert len(keys) == 1

    # Corrupt the cached JSON payload
    redis_client.set(keys[0], "{not-valid-json")

    res = client.get(f"/api/v1/packages/{pid}")
    assert res.status_code == 200
    assert res.headers["X-Cache"] == "ERROR"
    assert res.json()["data"]["price"] == "15000.00"


def test_postgres_unavailable_returns_503(
    client: TestClient,
    seeded_data: dict[str, int],
    monkeypatch,
) -> None:
    pid = seeded_data["goa_pkg_id"]

    def _boom(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("DB down"))

    monkeypatch.setattr(package_service, "get_combined_revision", _boom)
    res = client.get(f"/api/v1/packages/{pid}")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
