import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.booking import BookingStatus


class BookingCreate(BaseModel):
    unit_id: uuid.UUID
    check_in: date
    check_out: date
    guests_count: int = Field(ge=1, default=1)

    @model_validator(mode="after")
    def validate_date_range(self) -> "BookingCreate":
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    unit_id: uuid.UUID
    customer_id: uuid.UUID
    check_in: date
    check_out: date
    guests_count: int
    total_price: float
    status: BookingStatus
