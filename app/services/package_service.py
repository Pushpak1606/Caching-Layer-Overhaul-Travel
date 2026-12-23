"""Tour package service with filtering, pagination, and atomic revision invalidation."""

import math
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import asc, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.cache.cache_keys import build_cache_key
from app.cache.cache_service import cache_service
from app.cache.invalidation import (
    SCOPE_DESTINATIONS,
    SCOPE_FEATURED,
    SCOPE_PACKAGES,
    destination_scope,
    get_combined_revision,
    invalidate_package_scopes,
    package_scope,
)
from app.config import get_settings
from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    ValidationAppException,
)
from app.i18n.translator import localize_field
from app.models.destination import Destination
from app.models.package import TourPackage
from app.schemas.package import (
    PackageCreate,
    PackagePriceUpdate,
    PackageSeatsUpdate,
    PackageUpdate,
)
from app.utils.formatting import format_decimal

ALLOWED_SORT_FIELDS = {
    "price": TourPackage.price,
    "rating": TourPackage.rating,
    "departure_date": TourPackage.departure_date,
    "duration_days": TourPackage.duration_days,
    "created_at": TourPackage.created_at,
    "id": TourPackage.id,
}


def serialize_package(pkg: TourPackage, lang: str) -> dict[str, Any]:
    dest = pkg.destination
    return {
        "id": pkg.id,
        "package_code": pkg.package_code,
        "title": localize_field(pkg.title, lang),
        "description": localize_field(pkg.description, lang),
        "destination_id": pkg.destination_id,
        "destination": {
            "id": dest.id,
            "name": localize_field(dest.name, lang),
            "state": localize_field(dest.state, lang),
            "country": localize_field(dest.country, lang),
        },
        "duration_days": pkg.duration_days,
        "duration_nights": pkg.duration_nights,
        "price": format_decimal(pkg.price) or "0.00",
        "total_seats": pkg.total_seats,
        "available_seats": pkg.available_seats,
        "rating": format_decimal(pkg.rating) or "0.00",
        "review_count": pkg.review_count,
        "departure_date": pkg.departure_date.isoformat(),
        "return_date": pkg.return_date.isoformat(),
        "is_featured": pkg.is_featured,
        "is_active": pkg.is_active,
        "created_at": pkg.created_at.isoformat(),
        "updated_at": pkg.updated_at.isoformat(),
    }


def list_packages(
    db: Session,
    *,
    lang: str,
    destination_id: int | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    duration_days: int | None = None,
    departure_date: date | None = None,
    is_featured: bool | None = None,
    sort_by: str = "id",
    sort_order: str = "asc",
    page: int = 1,
    limit: int = 20,
) -> tuple[dict[str, Any], str]:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ValidationAppException("validation.invalid_price_range")
    if sort_by not in ALLOWED_SORT_FIELDS:
        raise ValidationAppException("validation.invalid_sort_field")

    settings = get_settings()

    def _load() -> dict[str, Any]:
        filters = [TourPackage.is_active.is_(True)]
        if destination_id is not None:
            filters.append(TourPackage.destination_id == destination_id)
        if min_price is not None:
            filters.append(TourPackage.price >= min_price)
        if max_price is not None:
            filters.append(TourPackage.price <= max_price)
        if duration_days is not None:
            filters.append(TourPackage.duration_days == duration_days)
        if departure_date is not None:
            filters.append(TourPackage.departure_date == departure_date)
        if is_featured is not None:
            filters.append(TourPackage.is_featured.is_(is_featured))

        total = int(db.scalar(select(func.count(TourPackage.id)).where(*filters)) or 0)
        order_col = ALLOWED_SORT_FIELDS[sort_by]
        order_expr = desc(order_col) if sort_order.lower() == "desc" else asc(order_col)
        offset = (page - 1) * limit

        rows = (
            db.scalars(
                select(TourPackage)
                .options(joinedload(TourPackage.destination))
                .where(*filters)
                .order_by(order_expr, TourPackage.id.asc())
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )

        return {
            "items": [serialize_package(p, lang) for p in rows],
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": math.ceil(total / limit) if total else 0,
            },
        }

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    scopes = [SCOPE_PACKAGES, SCOPE_DESTINATIONS]
    if destination_id is not None:
        scopes.append(destination_scope(destination_id))
    rev = get_combined_revision(db, scopes)
    key = build_cache_key(
        "packages",
        lang=lang,
        revision=rev,
        params={
            "destination_id": destination_id,
            "min_price": min_price,
            "max_price": max_price,
            "duration_days": duration_days,
            "departure_date": departure_date,
            "is_featured": is_featured,
            "sort_by": sort_by,
            "sort_order": sort_order.lower(),
            "page": page,
            "limit": limit,
        },
    )
    return cache_service.get_or_set(key, settings.cache_ttl_list, _load)


def get_featured_packages(
    db: Session,
    *,
    lang: str,
    limit: int = 10,
) -> tuple[list[dict[str, Any]], str]:
    settings = get_settings()

    def _load() -> list[dict[str, Any]]:
        rows = (
            db.scalars(
                select(TourPackage)
                .options(joinedload(TourPackage.destination))
                .where(TourPackage.is_active.is_(True), TourPackage.is_featured.is_(True))
                .order_by(
                    TourPackage.rating.desc(), TourPackage.review_count.desc(), TourPackage.id.asc()
                )
                .limit(limit)
            )
            .unique()
            .all()
        )
        return [serialize_package(p, lang) for p in rows]

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    rev = get_combined_revision(db, [SCOPE_FEATURED, SCOPE_PACKAGES, SCOPE_DESTINATIONS])
    key = build_cache_key(
        "featured",
        lang=lang,
        revision=rev,
        params={"limit": limit},
    )
    return cache_service.get_or_set(key, settings.cache_ttl_featured, _load)


def get_package_by_id(
    db: Session,
    package_id: int,
    *,
    lang: str,
) -> tuple[dict[str, Any], str]:
    settings = get_settings()

    def _load() -> dict[str, Any]:
        pkg = db.scalar(
            select(TourPackage)
            .options(joinedload(TourPackage.destination))
            .where(TourPackage.id == package_id, TourPackage.is_active.is_(True))
        )
        if pkg is None:
            raise NotFoundException("package.not_found", error_code="PACKAGE_NOT_FOUND")
        return serialize_package(pkg, lang)

    if not settings.cache_enabled:
        return cache_service.get_or_set("", 0, _load)

    rev = get_combined_revision(db, [package_scope(package_id), SCOPE_DESTINATIONS])
    key = build_cache_key(
        "package",
        identifier=package_id,
        lang=lang,
        revision=rev,
    )
    return cache_service.get_or_set(key, settings.cache_ttl_package, _load)


def create_package(
    db: Session,
    payload: PackageCreate,
    *,
    lang: str,
) -> dict[str, Any]:
    dest = db.get(Destination, payload.destination_id)
    if dest is None or not dest.is_active:
        raise NotFoundException("destination.not_found", error_code="DESTINATION_NOT_FOUND")

    pkg = TourPackage(**payload.model_dump())
    db.add(pkg)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictException("package.code_exists", error_code="PACKAGE_CODE_EXISTS") from exc

    invalidate_package_scopes(db, pkg.id, destination_id=pkg.destination_id)
    db.commit()
    db.refresh(pkg)
    pkg.destination = dest
    return serialize_package(pkg, lang)


def update_package(
    db: Session,
    package_id: int,
    payload: PackageUpdate,
    *,
    lang: str,
) -> dict[str, Any]:
    pkg = db.scalar(
        select(TourPackage)
        .options(joinedload(TourPackage.destination))
        .where(TourPackage.id == package_id)
    )
    if pkg is None or not pkg.is_active:
        raise NotFoundException("package.not_found", error_code="PACKAGE_NOT_FOUND")

    previous_destination_id = pkg.destination_id
    updates = payload.model_dump(exclude_unset=True)

    new_destination_id = updates.get("destination_id")
    if new_destination_id is not None and new_destination_id != previous_destination_id:
        dest = db.get(Destination, new_destination_id)
        if dest is None or not dest.is_active:
            raise NotFoundException("destination.not_found", error_code="DESTINATION_NOT_FOUND")

    new_total = updates.get("total_seats", pkg.total_seats)
    new_available = updates.get("available_seats", pkg.available_seats)
    if new_available < 0 or new_available > new_total:
        raise ValidationAppException("validation.invalid_seats")

    new_dep = updates.get("departure_date", pkg.departure_date)
    new_ret = updates.get("return_date", pkg.return_date)
    if new_ret <= new_dep:
        raise ValidationAppException("validation.invalid_date")

    for field_name, value in updates.items():
        if value is not None:
            setattr(pkg, field_name, value)

    invalidate_package_scopes(
        db,
        pkg.id,
        destination_id=pkg.destination_id,
        previous_destination_id=(
            previous_destination_id if previous_destination_id != pkg.destination_id else None
        ),
    )
    db.commit()
    db.refresh(pkg)
    pkg = db.scalar(
        select(TourPackage)
        .options(joinedload(TourPackage.destination))
        .where(TourPackage.id == package_id)
    )
    assert pkg is not None
    return serialize_package(pkg, lang)


def update_package_price(
    db: Session,
    package_id: int,
    payload: PackagePriceUpdate,
    *,
    lang: str,
) -> dict[str, Any]:
    pkg = db.scalar(
        select(TourPackage)
        .options(joinedload(TourPackage.destination))
        .where(TourPackage.id == package_id, TourPackage.is_active.is_(True))
    )
    if pkg is None:
        raise NotFoundException("package.not_found", error_code="PACKAGE_NOT_FOUND")

    pkg.price = payload.price
    invalidate_package_scopes(db, pkg.id, destination_id=pkg.destination_id)
    db.commit()
    db.refresh(pkg)
    return serialize_package(pkg, lang)


def update_package_seats(
    db: Session,
    package_id: int,
    payload: PackageSeatsUpdate,
    *,
    lang: str,
) -> dict[str, Any]:
    pkg = db.scalar(
        select(TourPackage)
        .options(joinedload(TourPackage.destination))
        .where(TourPackage.id == package_id, TourPackage.is_active.is_(True))
    )
    if pkg is None:
        raise NotFoundException("package.not_found", error_code="PACKAGE_NOT_FOUND")

    if payload.available_seats > pkg.total_seats:
        raise ValidationAppException("validation.invalid_seats")

    pkg.available_seats = payload.available_seats
    invalidate_package_scopes(db, pkg.id, destination_id=pkg.destination_id)
    db.commit()
    db.refresh(pkg)
    return serialize_package(pkg, lang)


def delete_package(db: Session, package_id: int) -> None:
    pkg = db.get(TourPackage, package_id)
    if pkg is None:
        raise NotFoundException("package.not_found", error_code="PACKAGE_NOT_FOUND")

    destination_id = pkg.destination_id
    db.delete(pkg)
    invalidate_package_scopes(db, package_id, destination_id=destination_id)
    db.commit()
