"""Centralized FastAPI exception handlers with full i18n support."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppException
from app.i18n.translator import normalize_language, translate

logger = logging.getLogger(__name__)


def _resolve_lang(request: Request) -> str:
    return getattr(request.state, "language", None) or normalize_language(
        request.headers.get("Accept-Language")
    )


def _error_response(
    status_code: int,
    error_code: str,
    message: str,
    lang: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    payload: dict[str, object] = {
        "success": False,
        "error": {
            "code": error_code,
            "message": message,
        },
        "language": lang,
    }
    if details is not None:
        payload["error"]["details"] = details  # type: ignore[index]
    return JSONResponse(
        status_code=status_code,
        content=payload,
        headers={
            "Content-Language": lang,
            "Vary": "Accept-Language",
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    """Register all exception handlers on the FastAPI instance."""

    @app.exception_handler(AppException)
    async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
        lang = _resolve_lang(request)
        message = translate(exc.message_key, lang, **exc.params)
        return _error_response(exc.status_code, exc.error_code, message, lang)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        lang = _resolve_lang(request)
        details: list[dict[str, str]] = []
        for err in exc.errors():
            field = ".".join(str(loc) for loc in err.get("loc", ()) if loc != "body")
            err_type = err.get("type", "")
            msg = err.get("msg", "")
            if err_type == "missing":
                translated_detail = translate("validation.required_field", lang)
            elif "price" in field.lower():
                translated_detail = translate("validation.invalid_price", lang)
            elif "seat" in field.lower():
                translated_detail = translate("validation.invalid_seats", lang)
            elif "rating" in field.lower():
                translated_detail = translate("validation.invalid_rating", lang)
            elif "duration" in field.lower():
                translated_detail = translate("validation.invalid_duration", lang)
            elif "date" in field.lower():
                translated_detail = translate("validation.invalid_date", lang)
            else:
                translated_detail = translate(
                    "validation.field_error",
                    lang,
                    field=field or "input",
                    detail=msg,
                )
            details.append({"field": field or "body", "message": translated_detail})

        return _error_response(
            status_code=422,
            error_code="VALIDATION_ERROR",
            message=translate("validation.invalid_input", lang),
            lang=lang,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        lang = _resolve_lang(request)
        if exc.status_code == 404:
            key = "error.not_found"
            code = "NOT_FOUND"
        elif exc.status_code == 401:
            key = "error.unauthorized"
            code = "UNAUTHORIZED"
        elif exc.status_code == 503:
            key = "error.service_unavailable"
            code = "SERVICE_UNAVAILABLE"
        else:
            key = "error.bad_request"
            code = "HTTP_ERROR"
        return _error_response(exc.status_code, code, translate(key, lang), lang)

    @app.exception_handler(OperationalError)
    async def handle_db_operational_error(request: Request, exc: OperationalError) -> JSONResponse:
        logger.error("Database operational error: %s", exc)
        lang = _resolve_lang(request)
        return _error_response(
            status_code=503,
            error_code="SERVICE_UNAVAILABLE",
            message=translate("error.service_unavailable", lang),
            lang=lang,
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("Database error: %s", exc)
        lang = _resolve_lang(request)
        return _error_response(
            status_code=500,
            error_code="DATABASE_ERROR",
            message=translate("error.internal_server", lang),
            lang=lang,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", exc)
        lang = _resolve_lang(request)
        return _error_response(
            status_code=500,
            error_code="INTERNAL_SERVER_ERROR",
            message=translate("error.internal_server", lang),
            lang=lang,
        )
