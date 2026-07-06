"""initial schema: users, units, unit_images, bookings

Revision ID: 0001
Revises:
Create Date: 2026-07-06

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Required for the GIST-based EXCLUDE constraint on (unit_id, daterange).
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    user_role = postgresql.ENUM("customer", "owner", "admin", name="user_role")
    unit_type = postgresql.ENUM("chalet", "studio", "villa", "apartment", name="unit_type")
    booking_status = postgresql.ENUM(
        "pending", "confirmed", "cancelled", "completed", name="booking_status"
    )
    # Note: these ENUM types are created implicitly the first time they're
    # used as a column type below (e.g. in the `users` table). We don't call
    # .create() here to avoid a duplicate-type error.

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("phone", sa.String(32), unique=True, nullable=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False, server_default="customer"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("is_verified", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_phone", "users", ["phone"])

    op.create_table(
        "units",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("unit_type", unit_type, nullable=False),
        sa.Column("village_name", sa.String(255), nullable=False),
        sa.Column("address", sa.String(500), nullable=False),
        sa.Column("latitude", sa.Float, nullable=True),
        sa.Column("longitude", sa.Float, nullable=True),
        sa.Column("bedrooms", sa.Integer, nullable=False, server_default="1"),
        sa.Column("bathrooms", sa.Integer, nullable=False, server_default="1"),
        sa.Column("max_guests", sa.Integer, nullable=False, server_default="2"),
        sa.Column("price_per_night", sa.Numeric(10, 2), nullable=False),
        sa.Column("weekend_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("cleaning_fee", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("security_deposit", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("has_pool", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("sea_view", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("pet_friendly", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("amenities", postgresql.ARRAY(sa.String), nullable=False, server_default="{}"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_units_owner_id", "units", ["owner_id"])
    op.create_index("ix_units_village_name", "units", ["village_name"])

    op.create_table(
        "unit_images",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("units.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("display_order", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_index("ix_unit_images_unit_id", "unit_images", ["unit_id"])

    op.create_table(
        "bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("units.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("check_in", sa.Date, nullable=False),
        sa.Column("check_out", sa.Date, nullable=False),
        sa.Column("guests_count", sa.Integer, nullable=False, server_default="1"),
        sa.Column("total_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("status", booking_status, nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("check_out > check_in", name="ck_booking_dates_valid"),
        sa.CheckConstraint("guests_count > 0", name="ck_booking_guests_positive"),
    )
    op.create_index("ix_bookings_unit_id", "bookings", ["unit_id"])
    op.create_index("ix_bookings_customer_id", "bookings", ["customer_id"])

    # THE critical constraint: no two active bookings for the same unit may
    # have overlapping [check_in, check_out) ranges. This is enforced by
    # Postgres itself, so it holds even under concurrent requests where an
    # application-level check-then-insert would otherwise race.
    op.execute(
        """
        ALTER TABLE bookings
        ADD CONSTRAINT ex_no_overlapping_active_bookings
        EXCLUDE USING gist (
            unit_id WITH =,
            daterange(check_in, check_out, '[)') WITH &&
        )
        WHERE (status IN ('pending', 'confirmed'))
        """
    )


def downgrade() -> None:
    op.drop_table("bookings")
    op.drop_table("unit_images")
    op.drop_table("units")
    op.drop_table("users")
    op.execute("DROP TYPE IF EXISTS booking_status")
    op.execute("DROP TYPE IF EXISTS unit_type")
    op.execute("DROP TYPE IF EXISTS user_role")
    op.execute("DROP EXTENSION IF EXISTS btree_gist")
