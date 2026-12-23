"""Basic CRUD, filtering, pagination, and auth tests for packages & destinations."""

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["services"]["database"]["status"] == "up"
    assert body["services"]["redis"]["status"] == "up"


def test_list_and_filter_packages(client: TestClient, seeded_data: dict[str, int]) -> None:
    res = client.get("/api/v1/packages?min_price=20000&sort_by=price&sort_order=desc")
    assert res.status_code == 200
    items = res.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["id"] == seeded_data["kashmir_pkg_id"]


def test_admin_write_requires_api_key(client: TestClient, seeded_data: dict[str, int]) -> None:
    res = client.patch(
        f"/api/v1/packages/{seeded_data['goa_pkg_id']}/price",
        json={"price": "18000.00"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_invalid_price_range_returns_422(client: TestClient, seeded_data: dict[str, int]) -> None:
    res = client.get("/api/v1/packages?min_price=50000&max_price=10000")
    assert res.status_code == 422


def test_dashboard_summary_accuracy(client: TestClient, seeded_data: dict[str, int]) -> None:
    res = client.get("/api/v1/dashboard/summary")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total_active_packages"] == 2
    assert data["total_active_destinations"] == 2
    assert data["featured_package_count"] == 1
    assert data["total_available_seats"] == 32
    assert data["average_package_price"] == "21500.00"
