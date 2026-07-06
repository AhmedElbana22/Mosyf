import enum
import uuid

from sqlalchemy import Boolean, Enum, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class UnitType(str, enum.Enum):
    CHALET = "chalet"
    STUDIO = "studio"
    VILLA = "villa"
    APARTMENT = "apartment"


class Unit(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "units"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unit_type: Mapped[UnitType] = mapped_column(
        Enum(UnitType, name="unit_type", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )

    village_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_guests: Mapped[int] = mapped_column(Integer, nullable=False, default=2)

    price_per_night: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    weekend_price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    cleaning_fee: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    security_deposit: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)

    has_pool: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sea_view: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pet_friendly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    amenities: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    owner: Mapped["User"] = relationship(back_populates="units")
    images: Mapped[list["UnitImage"]] = relationship(
        back_populates="unit", cascade="all, delete-orphan", order_by="UnitImage.display_order"
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="unit")


class UnitImage(Base, UUIDMixin):
    __tablename__ = "unit_images"

    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    unit: Mapped["Unit"] = relationship(back_populates="images")
