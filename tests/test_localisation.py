"""Tests for EN/HI/GU localisation, fallback rules, and cross-language cache isolation."""

from fastapi.testclient import TestClient

from app.i18n.translator import get_all_catalogs, normalize_language, translate


def test_translation_keys_consistent_across_all_languages() -> None:
    catalogs = get_all_catalogs()
    en_keys = set(catalogs["en"].keys())
    assert set(catalogs["hi"].keys()) == en_keys
    assert set(catalogs["gu"].keys()) == en_keys
    assert all(catalogs["hi"][k].strip() for k in en_keys)
    assert all(catalogs["gu"][k].strip() for k in en_keys)


def test_accept_language_negotiation_and_fallbacks() -> None:
    assert normalize_language("hi-IN,en;q=0.8") == "hi"
    assert normalize_language("gu-IN") == "gu"
    assert normalize_language("fr-FR;q=1.0,hi;q=0.7,en;q=0.5") == "hi"
    assert normalize_language("fr-FR,de;q=0.9") == "en"
    assert normalize_language(None) == "en"
    assert translate("missing.key.example", "hi") == "missing.key.example"


def test_cross_language_cache_isolation(client: TestClient, seeded_data: dict[str, int]) -> None:
    pid = seeded_data["goa_pkg_id"]

    r_en = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "en"})
    r_hi = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "hi-IN"})
    r_gu = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "gu-IN"})

    assert r_en.headers["Content-Language"] == "en"
    assert r_hi.headers["Content-Language"] == "hi"
    assert r_gu.headers["Content-Language"] == "gu"
    assert r_en.headers["Vary"] == "Accept-Language"

    assert r_en.json()["data"]["title"] == "Goa Beach Holiday"
    assert r_hi.json()["data"]["title"] == "गोवा समुद्र तट की छुट्टियाँ"
    assert r_gu.json()["data"]["title"] == "ગોવા બીચ રજા"

    # Second hits must remain strictly isolated per language.
    r_en_hit = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "en"})
    r_hi_hit = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "hi"})
    r_gu_hit = client.get(f"/api/v1/packages/{pid}", headers={"Accept-Language": "gu"})
    assert r_en_hit.headers["X-Cache"] == "HIT"
    assert r_hi_hit.headers["X-Cache"] == "HIT"
    assert r_gu_hit.headers["X-Cache"] == "HIT"
    assert r_en_hit.json()["data"]["title"] == "Goa Beach Holiday"
    assert r_hi_hit.json()["data"]["title"] == "गोवा समुद्र तट की छुट्टियाँ"
    assert r_gu_hit.json()["data"]["title"] == "ગોવા બીચ રજા"


def test_localised_not_found_and_validation_errors(client: TestClient) -> None:
    r_hi_404 = client.get("/api/v1/packages/999999", headers={"Accept-Language": "hi"})
    assert r_hi_404.status_code == 404
    assert r_hi_404.json()["error"]["message"] == "टूर पैकेज नहीं मिला"

    r_gu_422 = client.get(
        "/api/v1/packages?min_price=-5",
        headers={"Accept-Language": "gu"},
    )
    assert r_gu_422.status_code == 422
    assert r_gu_422.json()["error"]["message"] == "અમાન્ય વિનંતી ઇનપુટ"
