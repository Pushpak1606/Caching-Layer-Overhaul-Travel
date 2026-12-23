"""System health check endpoint."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cache.redis_client import check_redis_health
from app.config import get_settings
from app.database import get_db
from app.i18n.translator import translate

router = APIRouter(tags=["System"])


@router.get("/health", summary="Check application, PostgreSQL, and Redis health")
def health_check(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    settings = get_settings()

    db_ok = True
    db_error: str | None = None
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_error = str(exc)

    redis_ok, redis_error = check_redis_health()

    overall_status = "healthy" if db_ok else "unhealthy"
    if db_ok and settings.cache_enabled and not redis_ok:
        overall_status = "degraded"

    message_key = (
        "app.health_ok"
        if overall_status == "healthy"
        else (
            "app.health_degraded" if overall_status == "degraded" else "error.service_unavailable"
        )
    )
    if not db_ok:
        response.status_code = 503

    return {
        "status": overall_status,
        "message": translate(message_key, lang),
        "language": lang,
        "cache_enabled": settings.cache_enabled,
        "services": {
            "database": {"status": "up" if db_ok else "down", "error": db_error},
            "redis": {"status": "up" if redis_ok else "down", "error": redis_error},
        },
    }
