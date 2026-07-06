import uuid
from io import BytesIO

from fastapi import UploadFile
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, UnauthorizedError, ValidationError
from app.core.storage import StorageBackend, storage_backend
from app.models.unit import Unit, UnitImage
from app.repositories.unit_repository import UnitRepository
from app.schemas.unit import UnitCreate, UnitSearchParams, UnitUpdate

_ALLOWED_IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_MAX_IMAGES_PER_UNIT = 20


class UnitService:
    def __init__(self, db: AsyncSession, storage: StorageBackend = storage_backend) -> None:
        self.db = db
        self.units = UnitRepository(db)
        self.storage = storage

    async def create_unit(self, owner_id: uuid.UUID, data: UnitCreate) -> Unit:
        unit = Unit(owner_id=owner_id, **data.model_dump())
        unit = await self.units.create(unit)
        await self.db.commit()
        return unit

    async def get_unit(self, unit_id: uuid.UUID) -> Unit:
        unit = await self.units.get_by_id(unit_id)
        if unit is None:
            raise NotFoundError("Unit not found")
        return unit

    async def update_unit(self, unit_id: uuid.UUID, owner_id: uuid.UUID, data: UnitUpdate) -> Unit:
        unit = await self.get_unit(unit_id)
        if unit.owner_id != owner_id:
            raise UnauthorizedError("You do not own this unit")
        unit = await self.units.update(unit, data)
        await self.db.commit()
        return unit

    async def list_my_units(self, owner_id: uuid.UUID) -> list[Unit]:
        return await self.units.list_by_owner(owner_id)

    async def search(self, params: UnitSearchParams) -> tuple[list[Unit], int]:
        return await self.units.search(params)

    async def add_image(self, unit_id: uuid.UUID, owner_id: uuid.UUID, upload: UploadFile) -> UnitImage:
        unit = await self.get_unit(unit_id)
        if unit.owner_id != owner_id:
            raise UnauthorizedError("You do not own this unit")

        if upload.content_type not in _ALLOWED_IMAGE_TYPES:
            raise ValidationError("Only JPEG, PNG, or WEBP images are allowed")

        existing_count = await self.units.count_images(unit_id)
        if existing_count >= _MAX_IMAGES_PER_UNIT:
            raise ValidationError(f"A unit can have at most {_MAX_IMAGES_PER_UNIT} images")

        content = await upload.read()
        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise ValidationError(f"Image exceeds the {settings.MAX_UPLOAD_SIZE_MB}MB limit")

        # Never trust the declared content-type alone - a client can label
        # any file as "image/jpeg". Actually decode the bytes to confirm this
        # is a real, well-formed image before it's allowed anywhere near disk
        # or a customer's browser.
        try:
            with Image.open(BytesIO(content)) as img:
                img.verify()
        except Exception as exc:
            raise ValidationError("File is not a valid image") from exc

        extension = _ALLOWED_IMAGE_TYPES[upload.content_type]
        relative_path = f"units/{unit_id}/{uuid.uuid4()}.{extension}"
        url = await self.storage.save(relative_path, content)

        image = UnitImage(unit_id=unit_id, url=url, display_order=existing_count)
        image = await self.units.add_image(image)
        await self.db.commit()
        return image

    async def remove_image(self, unit_id: uuid.UUID, owner_id: uuid.UUID, image_id: uuid.UUID) -> None:
        unit = await self.get_unit(unit_id)
        if unit.owner_id != owner_id:
            raise UnauthorizedError("You do not own this unit")

        image = await self.units.get_image(image_id)
        if image is None or image.unit_id != unit_id:
            raise NotFoundError("Image not found")

        await self.storage.delete(image.url)
        await self.units.delete_image(image)
        await self.db.commit()
