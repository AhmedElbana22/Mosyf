import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import CurrentUser, DbSession, require_role
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.user import UserRole
from app.schemas.booking import BookingCreate, BookingRead
from app.services.booking_service import BookingService

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post(
    "",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(UserRole.CUSTOMER, UserRole.ADMIN))],
)
async def create_booking(payload: BookingCreate, db: DbSession, user: CurrentUser) -> BookingRead:
    try:
        booking = await BookingService(db).create_booking(user.id, payload)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return BookingRead.model_validate(booking)


@router.get("/mine", response_model=list[BookingRead])
async def list_my_bookings(db: DbSession, user: CurrentUser) -> list[BookingRead]:
    bookings = await BookingService(db).list_my_bookings(user.id)
    return [BookingRead.model_validate(b) for b in bookings]


@router.get("/{booking_id}", response_model=BookingRead)
async def get_booking(booking_id: uuid.UUID, db: DbSession, user: CurrentUser) -> BookingRead:
    try:
        booking = await BookingService(db).get_booking(booking_id)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return BookingRead.model_validate(booking)
