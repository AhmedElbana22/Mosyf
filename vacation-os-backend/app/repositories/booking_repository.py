import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking, BookingStatus


class BookingRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, booking_id: uuid.UUID) -> Booking | None:
        return await self.db.get(Booking, booking_id)

    async def create(self, booking: Booking) -> Booking:
        self.db.add(booking)
        await self.db.flush()
        await self.db.refresh(booking)
        return booking

    async def list_by_customer(self, customer_id: uuid.UUID) -> list[Booking]:
        result = await self.db.execute(
            select(Booking).where(Booking.customer_id == customer_id)
        )
        return list(result.scalars().all())

    async def find_overlapping(
        self, unit_id: uuid.UUID, check_in: date, check_out: date
    ) -> list[Booking]:
        """
        Fast, friendly pre-check for the service layer. This is NOT the
        source of truth against race conditions - two requests could pass
        this check at the same instant. The real guarantee comes from the
        Postgres EXCLUDE constraint defined in the initial migration.
        """
        active_statuses = (BookingStatus.PENDING, BookingStatus.CONFIRMED)
        query = select(Booking).where(
            Booking.unit_id == unit_id,
            Booking.status.in_(active_statuses),
            Booking.check_in < check_out,
            Booking.check_out > check_in,
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())
