"""Deterministic concurrency, stale-writer race, and stampede protection tests."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from app.cache.cache_keys import build_cache_key
from app.cache.cache_service import cache_service
from app.cache.invalidation import SCOPE_DESTINATIONS, get_combined_revision, package_scope
from app.schemas.package import PackagePriceUpdate, PackageSeatsUpdate
from app.services import package_service
from tests.conftest import TestingSessionLocal


def test_stale_reader_cannot_overwrite_newer_revision(seeded_data: dict[str, int]) -> None:
    """Reproduce the classic Cache-Aside race deterministically with threading.Event."""
    pid = seeded_data["goa_pkg_id"]
    reader_got_old_rev = threading.Event()
    writer_committed = threading.Event()

    def slow_stale_reader() -> None:
        db = TestingSessionLocal()
        try:
            old_rev = get_combined_revision(db, [package_scope(pid), SCOPE_DESTINATIONS])
            old_key = build_cache_key("package", identifier=pid, lang="en", revision=old_rev)
            # Simulate reading old data before the writer commits.
            old_payload = {"id": pid, "price": "15000.00"}
            reader_got_old_rev.set()
            writer_committed.wait(timeout=5)
            # Old reader now tries to populate Redis after writer committed!
            cache_service.set(old_key, old_payload, 300)
        finally:
            db.close()

    def writer() -> None:
        assert reader_got_old_rev.wait(timeout=5)
        db = TestingSessionLocal()
        try:
            package_service.update_package_price(
                db, pid, PackagePriceUpdate(price=Decimal("18000.00")), lang="en"
            )
            writer_committed.set()
        finally:
            db.close()

    t_reader = threading.Thread(target=slow_stale_reader)
    t_writer = threading.Thread(target=writer)
    t_reader.start()
    t_writer.start()
    t_reader.join(timeout=5)
    t_writer.join(timeout=5)

    # Any new reader starting after the committed write MUST see ₹18,000.00.
    db_verify = TestingSessionLocal()
    try:
        fresh, _ = package_service.get_package_by_id(db_verify, pid, lang="en")
        assert fresh["price"] == "18000.00"
    finally:
        db_verify.close()


def test_stampede_protection_coalesces_concurrent_misses() -> None:
    """Only one thread should execute the DB loader for simultaneous misses."""
    calls = 0
    call_lock = threading.Lock()
    barrier = threading.Barrier(6)

    def expensive_loader() -> dict[str, str]:
        nonlocal calls
        with call_lock:
            calls += 1
        time.sleep(0.08)
        return {"value": "computed-once"}

    def worker(_: int) -> tuple[dict[str, str], str]:
        barrier.wait()
        return cache_service.get_or_set("travel_test:stampede:key", 60, expensive_loader)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(worker, range(6)))

    assert calls == 1
    assert all(data["value"] == "computed-once" for data, _ in results)
    statuses = [status for _, status in results]
    assert "MISS" in statuses
    assert "HIT" in statuses


def test_concurrent_seat_updates_stay_consistent(seeded_data: dict[str, int]) -> None:
    pid = seeded_data["goa_pkg_id"]
    seat_values = [18, 16, 14, 12]

    def update_seats(val: int) -> None:
        db = TestingSessionLocal()
        try:
            package_service.update_package_seats(
                db, pid, PackageSeatsUpdate(available_seats=val), lang="en"
            )
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(update_seats, seat_values))

    db_verify = TestingSessionLocal()
    try:
        final_pkg, _ = package_service.get_package_by_id(db_verify, pid, lang="en")
        assert final_pkg["available_seats"] in seat_values
    finally:
        db_verify.close()
