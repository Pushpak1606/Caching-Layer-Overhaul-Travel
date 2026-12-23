"""Dashboard aggregate summary service with versioned caching."""

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cache.cache_keys import build_cache_key
from app.cache.cache_service import cache_service
from app.cache.invalidation import (
    SCOPE_DASHBOARD,
    SCOPE_DESTINATIONS,
    SCOPE_PACKAGES,
    get_combined_revision,
)
from app.config import get_settings
from app.i18n.translator import localize_field
from app.models.destination import Destination
from app.models.package import TourPackage
from app.utils.formatting import format_decimal


def get_dashboard_summary(db: Session, *, lang: str) -> tuple[dict[str, Any], str]:
    settings = get_settings()

    def _load() -> dict[str, Any]:
        pkg_stats = db.execute(
            select(
                func.count(TourPackage.id),
                func.count(TourPackage.id).filter(TourPackage.is_featured.is_(True)),
                func.coalesce(func.sum(TourPackage.available_seats), 0),
                func.coalesce(func.avg(TourPackage.price), Decimal("0.00")),
            ).where(TourPackage.is_active.is_(True))
        ).one()

        active_destinations = int(
            db.scalar(select(func.count(Destination.id)).where(Destination.is_active.is_(True)))
            or 0
        )

        popular_rows = db.scalars(
            select(Destination)
            .where(Destination.is_active.is_(True))
            .order_by(Destination.popularity_score.desc(), Destination.id.asc())
            .limit(5)
        ).all()

        return {
            "total_active_packages": int(pkg_stats[0] or 0),
            "total_active_destinations": active_destinations,
            "featured_package_count": int(pkg_stats[1] or 0),
            "total_available_seats": int(pkg_stats[2] or 0),
            "average_package_price": format_decimal(pkg_stats[3]) or "0.00",
            "popular_destinations": [
                {
                    "id": d.id,
                    "name": localize_field(d.name, lang),
                    "state": localize_field(d.state, lang),
                    "country": localize_field(d.country, lang),
                }
                for d in popular_rows
            ],
        }

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    rev = get_combined_revision(db, [SCOPE_DASHBOARD, SCOPE_PACKAGES, SCOPE_DESTINATIONS])
    key = build_cache_key("dashboard", lang=lang, revision=rev)
    return cache_service.get_or_set(key, settings.cache_ttl_dashboard, _load)
