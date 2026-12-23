"""Destination REST API endpoints."""

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.security import require_admin_api_key
from app.database import get_db
from app.i18n.translator import translate
from app.schemas.destination import DestinationUpdate
from app.services import destination_service

router = APIRouter(prefix="/api/v1/destinations", tags=["Destinations"])


@router.get("", summary="List active destinations")
def list_destinations(
    request: Request,
    response: Response,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = destination_service.list_destinations(
        db, lang=lang, page=page, limit=limit
    )
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("destination.list_success", lang),
        "language": lang,
        "data": data,
    }


@router.get("/popular", summary="List popular destinations")
def popular_destinations(
    request: Request,
    response: Response,
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = destination_service.get_popular_destinations(db, lang=lang, limit=limit)
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("destination.popular_success", lang),
        "language": lang,
        "data": data,
    }


@router.get("/{destination_id}", summary="Get destination details by ID")
def get_destination(
    request: Request,
    response: Response,
    destination_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = destination_service.get_destination_by_id(db, destination_id, lang=lang)
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("destination.fetch_success", lang),
        "language": lang,
        "data": data,
    }


@router.patch(
    "/{destination_id}",
    summary="Update destination details (Admin)",
    dependencies=[Depends(require_admin_api_key)],
)
def update_destination(
    request: Request,
    payload: DestinationUpdate,
    destination_id: int = Path(gt=0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data = destination_service.update_destination(db, destination_id, payload, lang=lang)
    return {
        "success": True,
        "message": translate("destination.updated", lang),
        "language": lang,
        "data": data,
    }
