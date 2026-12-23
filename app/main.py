"""FastAPI application entrypoint with i18n, metrics, and error handling middleware."""

import logging
import time

from fastapi import FastAPI, Request, Response

from app.api import dashboard, destinations, health, packages
from app.cache.metrics import metrics
from app.config import get_settings
from app.core.error_handlers import register_error_handlers
from app.database import db_query_counter
from app.i18n.translator import normalize_language

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Boutique group-tour travel backend demonstrating strongly consistent "
        "Redis Cache-Aside caching with EN/HI/GU localisation."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

register_error_handlers(app)


@app.middleware("http")
async def i18n_and_metrics_middleware(request: Request, call_next) -> Response:
    lang = normalize_language(request.headers.get("Accept-Language"))
    request.state.language = lang

    counter = [0]
    token = db_query_counter.set(counter)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        duration_ms = (time.perf_counter() - start) * 1000
        query_count = counter[0]
        db_query_counter.reset(token)

    if request.url.path.startswith("/api/v1/") and "/internal/" not in request.url.path:
        metrics.record_request(db_queries=query_count, duration_ms=duration_ms)

    response.headers["Content-Language"] = lang
    response.headers["Vary"] = "Accept-Language"
    response.headers["X-DB-Queries"] = str(query_count)
    return response


app.include_router(health.router)
app.include_router(destinations.router)
app.include_router(packages.router)
app.include_router(dashboard.router)
