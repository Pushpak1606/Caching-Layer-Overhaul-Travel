"""Tour packages REST API endpoints."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import require_admin_api_key
from app.database import get_db
from app.i18n.translator import translate
from app.schemas.package import (
    PackageCreate,
    PackagePriceUpdate,
    PackageSeatsUpdate,
    PackageUpdate,
)
from app.services import package_service

router = APIRouter(prefix="/api/v1/packages", tags=["Tour Packages"])


@router.get("", summary="List and filter tour packages")
def list_packages(
    request: Request,
    response: Response,
    destination_id: int | None = Query(default=None, gt=0),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    duration_days: int | None = Query(default=None, gt=0),
    departure_date: date | None = Query(default=None),
    is_featured: bool | None = Query(default=None),
    sort_by: str = Query(default="id"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = package_service.list_packages(
        db,
        lang=lang,
        destination_id=destination_id,
        min_price=min_price,
        max_price=max_price,
        duration_days=duration_days,
        departure_date=departure_date,
        is_featured=is_featured,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        limit=limit,
    )
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("package.list_success", lang),
        "language": lang,
        "data": data,
    }


@router.get("/featured", summary="List featured tour packages")
def featured_packages(
    request: Request,
    response: Response,
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = package_service.get_featured_packages(db, lang=lang, limit=limit)
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("package.featured_success", lang),
        "language": lang,
        "data": data,
    }


@router.get("/{package_id}", summary="Get tour package details by ID")
def get_package(
    request: Request,
    response: Response,
    package_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = package_service.get_package_by_id(db, package_id, lang=lang)
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("package.fetch_success", lang),
        "language": lang,
        "data": data,
    }


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new tour package (Admin)",
    dependencies=[Depends(require_admin_api_key)],
)
def create_package(
    request: Request,
    payload: PackageCreate,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data = package_service.create_package(db, payload, lang=lang)
    return {
        "success": True,
        "message": translate("package.created", lang),
        "language": lang,
        "data": data,
    }


@router.patch(
    "/{package_id}",
    summary="Update a tour package (Admin)",
    dependencies=[Depends(require_admin_api_key)],
)
def update_package(
    request: Request,
    payload: PackageUpdate,
    package_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data = package_service.update_package(db, package_id, payload, lang=lang)
    return {
        "success": True,
        "message": translate("package.updated", lang),
        "language": lang,
        "data": data,
    }


@router.patch(
    "/{package_id}/price",
    summary="Update tour package price (Admin)",
    dependencies=[Depends(require_admin_api_key)],
)
def update_package_price(
    request: Request,
    payload: PackagePriceUpdate,
    package_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data = package_service.update_package_price(db, package_id, payload, lang=lang)
    return {
        "success": True,
        "message": translate("package.price_updated", lang),
        "language": lang,
        "data": data,
    }


@router.patch(
    "/{package_id}/seats",
    summary="Update tour package available seats (Admin)",
    dependencies=[Depends(require_admin_api_key)],
)
def update_package_seats(
    request: Request,
    payload: PackageSeatsUpdate,
    package_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data = package_service.update_package_seats(db, package_id, payload, lang=lang)
    return {
        "success": True,
        "message": translate("package.seats_updated", lang),
        "language": lang,
        "data": data,
    }


@router.delete(
    "/{package_id}",
    summary="Delete a tour package (Admin)",
    dependencies=[Depends(require_admin_api_key)],
)
def delete_package(
    request: Request,
    package_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    package_service.delete_package(db, package_id)
    return {
        "success": True,
        "message": translate("package.deleted", lang),
        "language": lang,
        "data": {"id": package_id},
    }
