"""Destination request and response schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DestinationOut(BaseModel):
    """Localised destination view returned to clients."""

    id: int
    name: str
    state: str
    country: str
    description: str
    popularity_score: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DestinationUpdate(BaseModel):
    """Payload for updating destination metadata or translations."""

    name: dict[str, Any] | None = None
    state: dict[str, Any] | None = None
    country: dict[str, Any] | None = None
    description: dict[str, Any] | None = None
    popularity_score: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
