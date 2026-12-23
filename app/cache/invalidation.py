"""Atomic PostgreSQL revision-based cache invalidation helpers."""

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.cache.metrics import metrics
from app.models.revision import CacheRevision

SCOPE_DESTINATIONS = "destinations"
SCOPE_PACKAGES = "packages"
SCOPE_FEATURED = "featured"
SCOPE_DASHBOARD = "dashboard"


def package_scope(package_id: int) -> str:
    return f"package:{package_id}"


def destination_scope(destination_id: int) -> str:
    return f"destination:{destination_id}"


def get_revisions(db: Session, scopes: Iterable[str]) -> dict[str, int]:
    """Read current authoritative revision counters from PostgreSQL."""
    scope_list = sorted(set(scopes))
    if not scope_list:
        return {}
    stmt = select(CacheRevision.scope, CacheRevision.revision).where(
        CacheRevision.scope.in_(scope_list)
    )
    rows = db.execute(stmt).all()
    found = {scope: int(rev) for scope, rev in rows}
    # Missing per-entity rows default to revision 1 until their first write bumps them.
    return {scope: found.get(scope, 1) for scope in scope_list}


def get_combined_revision(db: Session, scopes: Iterable[str]) -> int:
    """Return a single combined monotonic revision across related scopes."""
    revs = get_revisions(db, scopes)
    return sum(revs.values())


def bump_revisions(db: Session, scopes: Iterable[str]) -> None:
    """Atomically increment revision counters inside the caller's DB transaction.

    Uses PostgreSQL INSERT ... ON CONFLICT DO UPDATE so concurrent writes
    safely serialize on the scope row without losing increments.
    """
    scope_list = sorted(set(scopes))
    if not scope_list:
        return

    for scope in scope_list:
        stmt = (
            insert(CacheRevision)
            .values(scope=scope, revision=2)
            .on_conflict_do_update(
                index_elements=[CacheRevision.scope],
                set_={
                    "revision": CacheRevision.revision + 1,
                    "updated_at": func.now(),
                },
            )
        )
        db.execute(stmt)

    metrics.record_invalidation(len(scope_list))


def invalidate_package_scopes(
    db: Session,
    package_id: int,
    *,
    destination_id: int | None = None,
    previous_destination_id: int | None = None,
) -> None:
    """Invalidate all scopes affected by a package create/update/delete."""
    scopes = [
        package_scope(package_id),
        SCOPE_PACKAGES,
        SCOPE_FEATURED,
        SCOPE_DASHBOARD,
    ]
    if destination_id is not None:
        scopes.append(destination_scope(destination_id))
    if previous_destination_id is not None:
        scopes.append(destination_scope(previous_destination_id))
    bump_revisions(db, scopes)


def invalidate_destination_scopes(db: Session, destination_id: int) -> None:
    """Invalidate all scopes affected by a destination update.

    Because package responses embed destination names/states/countries,
    package, featured, and dashboard collections are also bumped.
    """
    scopes = [
        destination_scope(destination_id),
        SCOPE_DESTINATIONS,
        SCOPE_PACKAGES,
        SCOPE_FEATURED,
        SCOPE_DASHBOARD,
    ]
    bump_revisions(db, scopes)
