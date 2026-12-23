"""Pytest fixtures backed by real isolated PostgreSQL and Redis instances."""

import os
from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://travel_user:travel_pass@localhost:5432/travel_test_db",
)
TEST_REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1")
TEST_ADMIN_KEY = "test-admin-key"
TEST_NAMESPACE = "travel_test"

# Configure environment before importing app modules so settings pick up test defaults.
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["REDIS_URL"] = TEST_REDIS_URL
os.environ["CACHE_ENABLED"] = "true"
os.environ["CACHE_NAMESPACE"] = TEST_NAMESPACE
os.environ["ADMIN_API_KEY"] = TEST_ADMIN_KEY

from app.cache.metrics import metrics  # noqa: E402
from app.cache.redis_client import set_redis_client  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.destination import Destination  # noqa: E402
from app.models.package import TourPackage  # noqa: E402

get_settings.cache_clear()

test_engine = create_engine(TEST_DB_URL, pool_pre_ping=True, future=True)
TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema() -> Generator[None, None, None]:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture(autouse=True)
def clean_state() -> Generator[None, None, None]:
    # Truncate test tables and reset revision counters.
    with test_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE tour_packages, destinations, cache_revisions RESTART IDENTITY CASCADE"
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO cache_revisions (scope, revision) VALUES
                    ('destinations', 1),
                    ('packages', 1),
                    ('featured', 1),
                    ('dashboard', 1)
                """
            )
        )

    r_client = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    r_client.flushdb()
    set_redis_client(r_client)

    settings = get_settings()
    settings.cache_enabled = True
    settings.cache_namespace = TEST_NAMESPACE
    settings.admin_api_key = TEST_ADMIN_KEY
    metrics.reset()

    yield

    r_client.flushdb()
    r_client.close()


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def redis_client() -> redis.Redis:
    client = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    return client


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return {"X-API-Key": TEST_ADMIN_KEY, "Accept-Language": "en"}


@pytest.fixture
def seeded_data(db_session: Session) -> dict[str, int]:
    goa = Destination(
        name={"en": "Goa", "hi": "गोवा", "gu": "ગોવા"},
        state={"en": "Goa", "hi": "गोवा", "gu": "ગોવા"},
        country={"en": "India", "hi": "भारत", "gu": "ભારત"},
        description={
            "en": "Sun-kissed beaches and vibrant culture.",
            "hi": "खूबसूरत समुद्र तट और जीवंत संस्कृति।",
            "gu": "સુંદર દરિયાકિનારા અને જીવંત સંસ્કૃતિ.",
        },
        popularity_score=98,
        is_active=True,
    )
    kashmir = Destination(
        name={"en": "Kashmir", "hi": "कश्मीर", "gu": "કાશ્મીર"},
        state={"en": "Jammu & Kashmir", "hi": "जम्मू और कश्मीर", "gu": "જમ્મુ અને કાશ્મીર"},
        country={"en": "India", "hi": "भारत", "gu": "ભારત"},
        description={
            "en": "Snow-capped mountains and serene lakes.",
            "hi": "बर्फ से ढके पहाड़ और शांत झीलें।",
            "gu": "બરફથી ઢંકાયેલા પર્વતો અને શાંત તળાવો.",
        },
        popularity_score=95,
        is_active=True,
    )
    db_session.add_all([goa, kashmir])
    db_session.flush()

    dep = date(2027, 2, 15)
    pkg1 = TourPackage(
        package_code="GOA-001",
        title={
            "en": "Goa Beach Holiday",
            "hi": "गोवा समुद्र तट की छुट्टियाँ",
            "gu": "ગોવા બીચ રજા",
        },
        description={
            "en": "Relaxing 4-day beach getaway.",
            "hi": "4 दिनों की आरामदायक बीच यात्रा।",
            "gu": "4 દિવસની આરામદાયક બીચ રજા.",
        },
        destination_id=goa.id,
        duration_days=4,
        duration_nights=3,
        price=Decimal("15000.00"),
        total_seats=30,
        available_seats=20,
        rating=Decimal("4.60"),
        review_count=120,
        departure_date=dep,
        return_date=dep + timedelta(days=4),
        is_featured=True,
        is_active=True,
    )
    pkg2 = TourPackage(
        package_code="KSH-001",
        title={
            "en": "Kashmir Paradise Tour",
            "hi": "कश्मीर पैराडाइज टूर",
            "gu": "કાશ્મીર પેરાડાઇઝ ટૂર",
        },
        description={
            "en": "Scenic 6-day Himalayan journey.",
            "hi": "6 दिनों की मनोरम हिमालयी यात्रा।",
            "gu": "6 દિવસની સુંદર હિમાલયન યાત્રા.",
        },
        destination_id=kashmir.id,
        duration_days=6,
        duration_nights=5,
        price=Decimal("28000.00"),
        total_seats=25,
        available_seats=12,
        rating=Decimal("4.85"),
        review_count=210,
        departure_date=dep + timedelta(days=10),
        return_date=dep + timedelta(days=16),
        is_featured=False,
        is_active=True,
    )
    db_session.add_all([pkg1, pkg2])
    db_session.commit()
    return {
        "goa_id": goa.id,
        "kashmir_id": kashmir.id,
        "goa_pkg_id": pkg1.id,
        "kashmir_pkg_id": pkg2.id,
    }
