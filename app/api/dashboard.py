"""Dashboard summary and internal cache metrics endpoints."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.cache.metrics import metrics
from app.cache.redis_client import get_redis_client
from app.config import get_settings
from app.core.security import require_admin_api_key
from app.database import get_db
from app.i18n.translator import translate
from app.services import dashboard_service

router = APIRouter(prefix="/api/v1", tags=["Dashboard"])


@router.get("/dashboard/summary", summary="Get travel agency dashboard summary statistics")
def dashboard_summary(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    lang = request.state.language
    data, cache_status = dashboard_service.get_dashboard_summary(db, lang=lang)
    response.headers["X-Cache"] = cache_status
    return {
        "success": True,
        "message": translate("dashboard.summary_success", lang),
        "language": lang,
        "data": data,
    }


@router.get(
    "/internal/cache/stats",
    summary="Get per-process cache and DB query metrics (Admin)",
    tags=["Internal"],
    dependencies=[Depends(require_admin_api_key)],
)
def cache_stats(request: Request) -> dict[str, object]:
    lang = request.state.language
    stats = metrics.snapshot()
    settings = get_settings()
    redis_memory: str | None = None
    try:
        info = get_redis_client().info("memory")
        redis_memory = info.get("used_memory_human")
    except Exception:
        redis_memory = None

    return {
        "success": True,
        "message": translate("cache.stats_success", lang),
        "language": lang,
        "data": {
            "cache_enabled": settings.cache_enabled,
            "namespace": settings.cache_namespace,
            "redis_used_memory": redis_memory,
            **stats,
        },
    }


@router.post(
    "/internal/cache/stats/reset",
    summary="Reset per-process cache metrics (Admin)",
    tags=["Internal"],
    dependencies=[Depends(require_admin_api_key)],
)
def reset_cache_stats(request: Request) -> dict[str, object]:
    lang = request.state.language
    metrics.reset()
    return {
        "success": True,
        "message": translate("cache.stats_success", lang),
        "language": lang,
        "data": metrics.snapshot(),
    }
