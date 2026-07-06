import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.api.deps import CurrentUser, DbSession, require_role
from app.core.exceptions import NotFoundError, UnauthorizedError, ValidationError
from app.models.user import User, UserRole
from app.schemas.unit import UnitCreate, UnitImageRead, UnitRead, UnitSearchParams, UnitUpdate
from app.services.unit_service import UnitService

router = APIRouter(prefix="/units", tags=["units"])


@router.post(
    "",
    response_model=UnitRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(UserRole.OWNER, UserRole.ADMIN))],
)
async def create_unit(payload: UnitCreate, db: DbSession, user: CurrentUser) -> UnitRead:
    unit = await UnitService(db).create_unit(user.id, payload)
    return UnitRead.model_validate(unit)


@router.get("/search", response_model=list[UnitRead])
async def search_units(db: DbSession, params: UnitSearchParams = Depends()) -> list[UnitRead]:
    units, _total = await UnitService(db).search(params)
    return [UnitRead.model_validate(u) for u in units]


@router.get("/mine", response_model=list[UnitRead])
async def list_my_units(
    db: DbSession, user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN))
) -> list[UnitRead]:
    units = await UnitService(db).list_my_units(user.id)
    return [UnitRead.model_validate(u) for u in units]


@router.get("/{unit_id}", response_model=UnitRead)
async def get_unit(unit_id: uuid.UUID, db: DbSession) -> UnitRead:
    try:
        unit = await UnitService(db).get_unit(unit_id)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return UnitRead.model_validate(unit)


@router.patch("/{unit_id}", response_model=UnitRead)
async def update_unit(
    unit_id: uuid.UUID,
    payload: UnitUpdate,
    db: DbSession,
    user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN)),
) -> UnitRead:
    try:
        unit = await UnitService(db).update_unit(unit_id, user.id, payload)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UnauthorizedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return UnitRead.model_validate(unit)


@router.post(
    "/{unit_id}/images",
    response_model=UnitImageRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_unit_image(
    unit_id: uuid.UUID,
    db: DbSession,
    file: UploadFile = File(...),
    user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN)),
) -> UnitImageRead:
    try:
        image = await UnitService(db).add_image(unit_id, user.id, file)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UnauthorizedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return UnitImageRead.model_validate(image)


@router.delete("/{unit_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_unit_image(
    unit_id: uuid.UUID,
    image_id: uuid.UUID,
    db: DbSession,
    user: User = Depends(require_role(UserRole.OWNER, UserRole.ADMIN)),
) -> None:
    try:
        await UnitService(db).remove_image(unit_id, user.id, image_id)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UnauthorizedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
