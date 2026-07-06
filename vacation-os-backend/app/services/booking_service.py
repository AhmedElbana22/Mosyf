import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.booking import Booking
from app.repositories.booking_repository import BookingRepository
from app.repositories.unit_repository import UnitRepository
from app.schemas.booking import BookingCreate

_WEEKEND_DAYS = {4, 5}  # Friday, Saturday - adjust here if your market's weekend differs


def _price_for_night(night: date, price_per_night: Decimal, weekend_price: Decimal | None) -> Decimal:
    if weekend_price is not None and night.weekday() in _WEEKEND_DAYS:
        return weekend_price
    return price_per_night


def calculate_total_price(
    check_in: date,
    check_out: date,
    price_per_night: Decimal,
    weekend_price: Decimal | None,
    cleaning_fee: Decimal,
) -> Decimal:
    nights = [check_in + timedelta(days=i) for i in range((check_out - check_in).days)]
    nightly_total = sum(
        (_price_for_night(night, price_per_night, weekend_price) for night in nights),
        start=Decimal("0"),
    )
    return nightly_total + cleaning_fee


class BookingService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.bookings = BookingRepository(db)
        self.units = UnitRepository(db)

    async def create_booking(self, customer_id: uuid.UUID, data: BookingCreate) -> Booking:
        unit = await self.units.get_by_id(data.unit_id)
        if unit is None or not unit.is_active:
            raise NotFoundError("Unit not found or no longer available")

        if data.guests_count > unit.max_guests:
            raise ValidationError(
                f"This unit sleeps a maximum of {unit.max_guests} guests"
            )

        # Friendly pre-check: catches the common case and avoids a raw DB
        # error for the normal "someone already booked this" scenario.
        conflicts = await self.bookings.find_overlapping(
            unit.id, data.check_in, data.check_out
        )
        if conflicts:
            raise ConflictError("This unit is not available for the selected dates")

        total_price = calculate_total_price(
            data.check_in,
            data.check_out,
            Decimal(str(unit.price_per_night)),
            Decimal(str(unit.weekend_price)) if unit.weekend_price is not None else None,
            Decimal(str(unit.cleaning_fee)),
        )

        booking = Booking(
            unit_id=unit.id,
            customer_id=customer_id,
            check_in=data.check_in,
            check_out=data.check_out,
            guests_count=data.guests_count,
            total_price=total_price,
        )

        try:
            booking = await self.bookings.create(booking)
            await self.db.commit()
        except IntegrityError as exc:
            # The real safety net: the DB-level EXCLUDE constraint rejected an
            # overlap that slipped past the pre-check due to a race condition.
            await self.db.rollback()
            raise ConflictError("This unit is not available for the selected dates") from exc

        return booking

    async def list_my_bookings(self, customer_id: uuid.UUID) -> list[Booking]:
        return await self.bookings.list_by_customer(customer_id)

    async def get_booking(self, booking_id: uuid.UUID) -> Booking:
        booking = await self.bookings.get_by_id(booking_id)
        if booking is None:
            raise NotFoundError("Booking not found")
        return booking
