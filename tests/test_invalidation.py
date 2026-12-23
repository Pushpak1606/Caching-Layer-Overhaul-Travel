"""Tests proving stale data is never served after committed writes (no TTL waiting)."""

from fastapi.testclient import TestClient


def test_mandatory_stale_data_price_update(
    client: TestClient,
    seeded_data: dict[str, int],
    admin_headers: dict[str, str],
) -> None:
    """Mandatory internship stale-data test across details, lists, featured, dashboard, and EN/HI/GU."""
    pid = seeded_data["goa_pkg_id"]

    # 1-4. Prime cache for all 3 languages and verify HITs at ₹15,000.00
    for lang in ("en", "hi", "gu"):
        headers = {"Accept-Language": lang}
        miss = client.get(f"/api/v1/packages/{pid}", headers=headers)
        assert miss.status_code == 200
        assert miss.json()["data"]["price"] == "15000.00"
        assert miss.headers["X-Cache"] == "MISS"

        hit = client.get(f"/api/v1/packages/{pid}", headers=headers)
        assert hit.status_code == 200
        assert hit.json()["data"]["price"] == "15000.00"
        assert hit.headers["X-Cache"] == "HIT"

    # Prime related lists, featured, filtered results, and dashboard
    assert client.get("/api/v1/packages?min_price=10000&max_price=20000").status_code == 200
    assert client.get("/api/v1/packages/featured").status_code == 200
    assert (
        client.get("/api/v1/dashboard/summary").json()["data"]["average_package_price"]
        == "21500.00"
    )

    # 5-6. Update price to ₹18,000.00
    patch = client.patch(
        f"/api/v1/packages/{pid}/price",
        json={"price": "18000.00"},
        headers=admin_headers,
    )
    assert patch.status_code == 200
    assert patch.json()["data"]["price"] == "18000.00"

    # 7-11. Immediately verify EVERY view and ALL 3 languages return ₹18,000.00
    for lang in ("en", "hi", "gu"):
        for _ in range(2):
            res = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": lang})
            assert res.status_code == 200
            assert res.json()["data"]["price"] == "18000.00"

    filtered = client.get("/api/v1/packages?min_price=10000&max_price=20000").json()["data"][
        "items"
    ]
    assert any(p["id"] == pid and p["price"] == "18000.00" for p in filtered)

    featured = client.get("/api/v1/packages/featured").json()["data"]
    assert any(p["id"] == pid and p["price"] == "18000.00" for p in featured)

    # New average of 18000 and 28000 is 23000.00
    dash = client.get("/api/v1/dashboard/summary").json()["data"]
    assert dash["average_package_price"] == "23000.00"


def test_seat_update_invalidation(
    client: TestClient,
    seeded_data: dict[str, int],
    admin_headers: dict[str, str],
) -> None:
    pid = seeded_data["goa_pkg_id"]
    assert client.get(f"/api/v1/packages/{pid}").json()["data"]["available_seats"] == 20
    assert client.get(f"/api/v1/packages/{pid}").headers["X-Cache"] == "HIT"

    patch = client.patch(
        f"/api/v1/packages/{pid}/seats",
        json={"available_seats": 15},
        headers=admin_headers,
    )
    assert patch.status_code == 200

    assert client.get(f"/api/v1/packages/{pid}").json()["data"]["available_seats"] == 15
    assert client.get("/api/v1/dashboard/summary").json()["data"]["total_available_seats"] == 27


def test_package_delete_and_create_invalidation(
    client: TestClient,
    seeded_data: dict[str, int],
    admin_headers: dict[str, str],
) -> None:
    pid = seeded_data["goa_pkg_id"]
    assert client.get(f"/api/v1/packages/{pid}").status_code == 200
    assert client.get("/api/v1/packages").json()["data"]["pagination"]["total"] == 2

    del_res = client.delete(f"/api/v1/packages/{pid}", headers=admin_headers)
    assert del_res.status_code == 200

    assert client.get(f"/api/v1/packages/{pid}").status_code == 404
    assert client.get("/api/v1/packages").json()["data"]["pagination"]["total"] == 1
    assert client.get("/api/v1/packages/featured").json()["data"] == []

    create_res = client.post(
        "/api/v1/packages",
        headers=admin_headers,
        json={
            "package_code": "NEW-001",
            "title": {"en": "New Tour", "hi": "नया टूर", "gu": "નવો ટૂર"},
            "description": {"en": "Fresh trip", "hi": "ताजा यात्रा", "gu": "નવી યાત્રા"},
            "destination_id": seeded_data["kashmir_id"],
            "duration_days": 5,
            "duration_nights": 4,
            "price": "22000.00",
            "total_seats": 20,
            "available_seats": 20,
            "rating": "4.50",
            "review_count": 10,
            "departure_date": "2027-04-01",
            "return_date": "2027-04-06",
            "is_featured": True,
        },
    )
    assert create_res.status_code == 201
    assert client.get("/api/v1/packages").json()["data"]["pagination"]["total"] == 2
    assert len(client.get("/api/v1/packages/featured").json()["data"]) == 1


def test_destination_update_refreshes_embedded_packages(
    client: TestClient,
    seeded_data: dict[str, int],
    admin_headers: dict[str, str],
) -> None:
    goa_id = seeded_data["goa_id"]
    pid = seeded_data["goa_pkg_id"]
    assert client.get(f"/api/v1/packages/{pid}").json()["data"]["destination"]["name"] == "Goa"

    patch = client.patch(
        f"/api/v1/destinations/{goa_id}",
        json={"name": {"en": "North Goa", "hi": "उत्तरी गोवा", "gu": "ઉત્તર ગોવા"}},
        headers=admin_headers,
    )
    assert patch.status_code == 200

    assert (
        client.get(f"/api/v1/packages/{pid}").json()["data"]["destination"]["name"] == "North Goa"
    )
    assert (
        client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "hi"}).json()["data"][
            "destination"
        ]["name"]
        == "उत्तरी गोवा"
    )
    assert (
        client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "gu"}).json()["data"][
            "destination"
        ]["name"]
        == "ઉત્તર ગોવા"
    )


def test_package_destination_move_invalidates_both_destinations(
    client: TestClient,
    seeded_data: dict[str, int],
    admin_headers: dict[str, str],
) -> None:
    pid = seeded_data["goa_pkg_id"]
    goa_id = seeded_data["goa_id"]
    kashmir_id = seeded_data["kashmir_id"]

    assert (
        client.get(f"/api/v1/packages?destination_id={goa_id}").json()["data"]["pagination"][
            "total"
        ]
        == 1
    )
    assert (
        client.get(f"/api/v1/packages?destination_id={kashmir_id}").json()["data"]["pagination"][
            "total"
        ]
        == 1
    )

    patch = client.patch(
        f"/api/v1/packages/{pid}",
        json={"destination_id": kashmir_id},
        headers=admin_headers,
    )
    assert patch.status_code == 200

    assert (
        client.get(f"/api/v1/packages?destination_id={goa_id}").json()["data"]["pagination"][
            "total"
        ]
        == 0
    )
    assert (
        client.get(f"/api/v1/packages?destination_id={kashmir_id}").json()["data"]["pagination"][
            "total"
        ]
        == 2
    )
