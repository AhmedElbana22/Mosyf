import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.unit import UnitType


class UnitImageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    unit_id: uuid.UUID
    url: str
    display_order: int


class UnitCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = ""
    unit_type: UnitType
    village_name: str = Field(min_length=2, max_length=255)
    address: str = Field(min_length=3, max_length=500)
    latitude: float | None = None
    longitude: float | None = None
    bedrooms: int = Field(ge=0, default=1)
    bathrooms: int = Field(ge=0, default=1)
    max_guests: int = Field(ge=1, default=2)
    price_per_night: float = Field(gt=0)
    weekend_price: float | None = Field(default=None, gt=0)
    cleaning_fee: float = Field(ge=0, default=0)
    security_deposit: float = Field(ge=0, default=0)
    has_pool: bool = False
    sea_view: bool = False
    pet_friendly: bool = False
    amenities: list[str] = Field(default_factory=list)


class UnitUpdate(BaseModel):
    """All fields optional - partial update (PATCH semantics)."""

    title: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = None
    price_per_night: float | None = Field(default=None, gt=0)
    weekend_price: float | None = Field(default=None, gt=0)
    cleaning_fee: float | None = Field(default=None, ge=0)
    security_deposit: float | None = Field(default=None, ge=0)
    has_pool: bool | None = None
    sea_view: bool | None = None
    pet_friendly: bool | None = None
    amenities: list[str] | None = None
    is_active: bool | None = None


class UnitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    description: str
    unit_type: UnitType
    village_name: str
    address: str
    latitude: float | None
    longitude: float | None
    bedrooms: int
    bathrooms: int
    max_guests: int
    price_per_night: float
    weekend_price: float | None
    cleaning_fee: float
    security_deposit: float
    has_pool: bool
    sea_view: bool
    pet_friendly: bool
    amenities: list[str]
    is_active: bool
    images: list[UnitImageRead] = []


class UnitSearchParams(BaseModel):
    village_name: str | None = None
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    min_bedrooms: int | None = Field(default=None, ge=0)
    has_pool: bool | None = None
    sea_view: bool | None = None
    pet_friendly: bool | None = None
    guests: int | None = Field(default=None, ge=1)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
