"""Simple environment-configured API key protection for admin endpoints."""

import secrets

from fastapi import Header

from app.config import get_settings
from app.core.exceptions import UnauthorizedException


def require_admin_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> str:
    """Validate the X-API-Key header against ADMIN_API_KEY."""
    expected = get_settings().admin_api_key
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise UnauthorizedException()
    return x_api_key
