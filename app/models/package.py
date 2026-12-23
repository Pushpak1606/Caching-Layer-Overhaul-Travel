"""TourPackage ORM model with constraints and query-optimised indexes."""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.destination import Destination


class TourPackage(Base):
    """Represents a group-tour departure package."""

    __tablename__ = "tour_packages"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_packages_price_non_negative"),
        CheckConstraint("total_seats > 0", name="ck_packages_total_seats_positive"),
        CheckConstraint("available_seats >= 0", name="ck_packages_available_seats_non_negative"),
        CheckConstraint(
            "available_seats <= total_seats",
            name="ck_packages_available_lte_total",
        ),
        CheckConstraint("duration_days > 0", name="ck_packages_duration_days_positive"),
        CheckConstraint("duration_nights >= 0", name="ck_packages_duration_nights_non_negative"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_packages_rating_range"),
        CheckConstraint("review_count >= 0", name="ck_packages_review_count_non_negative"),
        CheckConstraint("return_date > departure_date", name="ck_packages_return_after_departure"),
        Index("ix_packages_active_featured", "is_active", "is_featured"),
        Index("ix_packages_destination_active", "destination_id", "is_active"),
        Index("ix_packages_price", "price"),
        Index("ix_packages_departure_date", "departure_date"),
        Index("ix_packages_rating", "rating"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    package_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    description: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    destination_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("destinations.id", ondelete="RESTRICT"), nullable=False
    )
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_nights: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    available_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False, default=Decimal("4.00"))
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    return_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    destination: Mapped["Destination"] = relationship(
        "Destination", back_populates="packages", lazy="joined"
    )
