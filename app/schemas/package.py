"""Tour package request and response schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, model_validator


class PackageDestinationSummary(BaseModel):
    """Compact localised destination embedded in package responses."""

    id: int
    name: str
    state: str
    country: str


class PackageOut(BaseModel):
    """Localised tour package response model."""

    id: int
    package_code: str
    title: str
    description: str
    destination_id: int
    destination: PackageDestinationSummary
    duration_days: int
    duration_nights: int
    price: str
    total_seats: int
    available_seats: int
    rating: str
    review_count: int
    departure_date: date
    return_date: date
    is_featured: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PackageCreate(BaseModel):
    """Payload to create a new tour package."""

    package_code: str = Field(min_length=2, max_length=64)
    title: dict[str, Any]
    description: dict[str, Any]
    destination_id: int = Field(gt=0)
    duration_days: int = Field(gt=0)
    duration_nights: int = Field(ge=0)
    price: Decimal = Field(ge=0)
    total_seats: int = Field(gt=0)
    available_seats: int = Field(ge=0)
    rating: Decimal = Field(default=Decimal("4.00"), ge=0, le=5)
    review_count: int = Field(default=0, ge=0)
    departure_date: date
    return_date: date
    is_featured: bool = False
    is_active: bool = True

    @model_validator(mode="after")
    def validate_business_rules(self) -> "PackageCreate":
        if self.available_seats > self.total_seats:
            raise ValueError("available_seats cannot exceed total_seats")
        if self.return_date <= self.departure_date:
            raise ValueError("return_date must be after departure_date")
        return self


class PackageUpdate(BaseModel):
    """Partial update payload for a tour package."""

    title: dict[str, Any] | None = None
    description: dict[str, Any] | None = None
    destination_id: int | None = Field(default=None, gt=0)
    duration_days: int | None = Field(default=None, gt=0)
    duration_nights: int | None = Field(default=None, ge=0)
    price: Decimal | None = Field(default=None, ge=0)
    total_seats: int | None = Field(default=None, gt=0)
    available_seats: int | None = Field(default=None, ge=0)
    rating: Decimal | None = Field(default=None, ge=0, le=5)
    review_count: int | None = Field(default=None, ge=0)
    departure_date: date | None = None
    return_date: date | None = None
    is_featured: bool | None = None
    is_active: bool | None = None


class PackagePriceUpdate(BaseModel):
    """Focused payload for updating a package price."""

    price: Decimal = Field(ge=0)


class PackageSeatsUpdate(BaseModel):
    """Focused payload for updating available seats."""

    available_seats: int = Field(ge=0)


class DashboardSummaryOut(BaseModel):
    """Aggregate statistics for the agency dashboard."""

    total_active_packages: int
    total_active_destinations: int
    featured_package_count: int
    total_available_seats: int
    average_package_price: str
    popular_destinations: list[PackageDestinationSummary]
