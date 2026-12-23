"""Destination service with localisation and versioned caching."""

import math
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cache.cache_keys import build_cache_key
from app.cache.cache_service import cache_service
from app.cache.invalidation import (
    SCOPE_DESTINATIONS,
    destination_scope,
    get_combined_revision,
    invalidate_destination_scopes,
)
from app.config import get_settings
from app.core.exceptions import NotFoundException
from app.i18n.translator import localize_field
from app.models.destination import Destination
from app.schemas.destination import DestinationUpdate


def serialize_destination(dest: Destination, lang: str) -> dict[str, Any]:
    return {
        "id": dest.id,
        "name": localize_field(dest.name, lang),
        "state": localize_field(dest.state, lang),
        "country": localize_field(dest.country, lang),
        "description": localize_field(dest.description, lang),
        "popularity_score": dest.popularity_score,
        "is_active": dest.is_active,
        "created_at": dest.created_at.isoformat(),
        "updated_at": dest.updated_at.isoformat(),
    }


def list_destinations(
    db: Session,
    *,
    lang: str,
    page: int = 1,
    limit: int = 20,
) -> tuple[dict[str, Any], str]:
    settings = get_settings()

    def _load() -> dict[str, Any]:
        total = db.scalar(select(func.count(Destination.id)).where(Destination.is_active.is_(True)))
        total_int = int(total or 0)
        offset = (page - 1) * limit
        rows = db.scalars(
            select(Destination)
            .where(Destination.is_active.is_(True))
            .order_by(Destination.popularity_score.desc(), Destination.id.asc())
            .offset(offset)
            .limit(limit)
        ).all()
        return {
            "items": [serialize_destination(d, lang) for d in rows],
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total_int,
                "total_pages": math.ceil(total_int / limit) if total_int else 0,
            },
        }

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    rev = get_combined_revision(db, [SCOPE_DESTINATIONS])
    key = build_cache_key(
        "destinations",
        lang=lang,
        revision=rev,
        params={"page": page, "limit": limit},
    )
    return cache_service.get_or_set(key, settings.cache_ttl_destination, _load)


def get_popular_destinations(
    db: Session,
    *,
    lang: str,
    limit: int = 10,
) -> tuple[list[dict[str, Any]], str]:
    settings = get_settings()

    def _load() -> list[dict[str, Any]]:
        rows = db.scalars(
            select(Destination)
            .where(Destination.is_active.is_(True))
            .order_by(Destination.popularity_score.desc(), Destination.id.asc())
            .limit(limit)
        ).all()
        return [serialize_destination(d, lang) for d in rows]

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    rev = get_combined_revision(db, [SCOPE_DESTINATIONS])
    key = build_cache_key(
        "destinations:popular",
        lang=lang,
        revision=rev,
        params={"limit": limit},
    )
    return cache_service.get_or_set(key, settings.cache_ttl_popular_destination, _load)


def get_destination_by_id(
    db: Session,
    destination_id: int,
    *,
    lang: str,
) -> tuple[dict[str, Any], str]:
    settings = get_settings()

    def _load() -> dict[str, Any]:
        dest = db.get(Destination, destination_id)
        if dest is None or not dest.is_active:
            raise NotFoundException("destination.not_found", error_code="DESTINATION_NOT_FOUND")
        return serialize_destination(dest, lang)

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    rev = get_combined_revision(db, [SCOPE_DESTINATIONS, destination_scope(destination_id)])
    key = build_cache_key(
        "destination",
        identifier=destination_id,
        lang=lang,
        revision=rev,
    )
    return cache_service.get_or_set(key, settings.cache_ttl_destination, _load)


def update_destination(
    db: Session,
    destination_id: int,
    payload: DestinationUpdate,
    *,
    lang: str,
) -> dict[str, Any]:
    dest = db.get(Destination, destination_id)
    if dest is None:
        raise NotFoundException("destination.not_found", error_code="DESTINATION_NOT_FOUND")

    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        if value is not None:
            setattr(dest, field_name, value)

    invalidate_destination_scopes(db, destination_id)
    db.commit()
    db.refresh(dest)
    return serialize_destination(dest, lang)
