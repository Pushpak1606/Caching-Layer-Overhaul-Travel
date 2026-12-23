"""Initial schema for destinations, tour_packages, and cache_revisions.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "destinations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("country", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("popularity_score", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "popularity_score >= 0", name="ck_destinations_popularity_non_negative"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_destinations_active_popularity",
        "destinations",
        ["is_active", "popularity_score"],
        unique=False,
    )

    op.create_table(
        "tour_packages",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("package_code", sa.String(length=64), nullable=False),
        sa.Column("title", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("destination_id", sa.BigInteger(), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("duration_nights", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_seats", sa.Integer(), nullable=False),
        sa.Column("available_seats", sa.Integer(), nullable=False),
        sa.Column(
            "rating",
            sa.Numeric(precision=3, scale=2),
            nullable=False,
            server_default="4.00",
        ),
        sa.Column("review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("departure_date", sa.Date(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("price >= 0", name="ck_packages_price_non_negative"),
        sa.CheckConstraint("total_seats > 0", name="ck_packages_total_seats_positive"),
        sa.CheckConstraint("available_seats >= 0", name="ck_packages_available_seats_non_negative"),
        sa.CheckConstraint("available_seats <= total_seats", name="ck_packages_available_lte_total"),
        sa.CheckConstraint("duration_days > 0", name="ck_packages_duration_days_positive"),
        sa.CheckConstraint(
            "duration_nights >= 0", name="ck_packages_duration_nights_non_negative"
        ),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name="ck_packages_rating_range"),
        sa.CheckConstraint("review_count >= 0", name="ck_packages_review_count_non_negative"),
        sa.CheckConstraint(
            "return_date > departure_date", name="ck_packages_return_after_departure"
        ),
        sa.ForeignKeyConstraint(["destination_id"], ["destinations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_code"),
    )
    op.create_index("ix_tour_packages_package_code", "tour_packages", ["package_code"], unique=True)
    op.create_index(
        "ix_packages_active_featured",
        "tour_packages",
        ["is_active", "is_featured"],
        unique=False,
    )
    op.create_index(
        "ix_packages_destination_active",
        "tour_packages",
        ["destination_id", "is_active"],
        unique=False,
    )
    op.create_index("ix_packages_price", "tour_packages", ["price"], unique=False)
    op.create_index("ix_packages_departure_date", "tour_packages", ["departure_date"], unique=False)
    op.create_index("ix_packages_rating", "tour_packages", ["rating"], unique=False)

    op.create_table(
        "cache_revisions",
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("scope"),
    )

    op.execute(
        """
        INSERT INTO cache_revisions (scope, revision) VALUES
            ('destinations', 1),
            ('packages', 1),
            ('featured', 1),
            ('dashboard', 1)
        ON CONFLICT (scope) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.drop_table("cache_revisions")
    op.drop_index("ix_packages_rating", table_name="tour_packages")
    op.drop_index("ix_packages_departure_date", table_name="tour_packages")
    op.drop_index("ix_packages_price", table_name="tour_packages")
    op.drop_index("ix_packages_destination_active", table_name="tour_packages")
    op.drop_index("ix_packages_active_featured", table_name="tour_packages")
    op.drop_index("ix_tour_packages_package_code", table_name="tour_packages")
    op.drop_table("tour_packages")
    op.drop_index("ix_destinations_active_popularity", table_name="destinations")
    op.drop_table("destinations")
