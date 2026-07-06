import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.unit import Unit, UnitImage
from app.schemas.unit import UnitSearchParams, UnitUpdate


class UnitRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, unit_id: uuid.UUID) -> Unit | None:
        # options=[selectinload(...)] on purpose, not the relationship's
        # default lazy='select': async SQLAlchemy can't lazy-load a
        # relationship via plain attribute access (there's no way to await
        # it), so anything that later serializes unit.images - like
        # UnitRead.model_validate() - would crash without this.
        return await self.db.get(Unit, unit_id, options=[selectinload(Unit.images)])

    async def create(self, unit: Unit) -> Unit:
        self.db.add(unit)
        await self.db.flush()
        # attribute_names=["images"] forces a real (empty) load for the new
        # unit's collection instead of leaving it in an ambiguous state.
        await self.db.refresh(unit, attribute_names=["images"])
        return unit

    async def update(self, unit: Unit, changes: UnitUpdate) -> Unit:
        for field, value in changes.model_dump(exclude_unset=True).items():
            setattr(unit, field, value)
        await self.db.flush()
        await self.db.refresh(unit, attribute_names=["images"])
        return unit

    async def list_by_owner(self, owner_id: uuid.UUID) -> list[Unit]:
        result = await self.db.execute(
            select(Unit).options(selectinload(Unit.images)).where(Unit.owner_id == owner_id)
        )
        return list(result.scalars().all())

    async def search(self, params: UnitSearchParams) -> tuple[list[Unit], int]:
        query = select(Unit).options(selectinload(Unit.images)).where(Unit.is_active.is_(True))

        if params.village_name:
            query = query.where(Unit.village_name.ilike(f"%{params.village_name}%"))
        if params.min_price is not None:
            query = query.where(Unit.price_per_night >= params.min_price)
        if params.max_price is not None:
            query = query.where(Unit.price_per_night <= params.max_price)
        if params.min_bedrooms is not None:
            query = query.where(Unit.bedrooms >= params.min_bedrooms)
        if params.has_pool is not None:
            query = query.where(Unit.has_pool.is_(params.has_pool))
        if params.sea_view is not None:
            query = query.where(Unit.sea_view.is_(params.sea_view))
        if params.pet_friendly is not None:
            query = query.where(Unit.pet_friendly.is_(params.pet_friendly))
        if params.guests is not None:
            query = query.where(Unit.max_guests >= params.guests)

        # MVP shortcut: counting via a full fetch is fine at low listing volume.
        # Replace with a `select(func.count()).select_from(query.subquery())`
        # once the units table grows past a few thousand rows.
        count_result = await self.db.execute(query)
        all_matches = count_result.scalars().all()
        total = len(all_matches)

        offset = (params.page - 1) * params.page_size
        paged_query = query.offset(offset).limit(params.page_size)
        result = await self.db.execute(paged_query)
        return list(result.scalars().all()), total

    async def count_images(self, unit_id: uuid.UUID) -> int:
        result = await self.db.execute(
            select(func.count()).select_from(UnitImage).where(UnitImage.unit_id == unit_id)
        )
        return result.scalar_one()

    async def add_image(self, image: UnitImage) -> UnitImage:
        self.db.add(image)
        await self.db.flush()
        await self.db.refresh(image)
        return image

    async def get_image(self, image_id: uuid.UUID) -> UnitImage | None:
        return await self.db.get(UnitImage, image_id)

    async def delete_image(self, image: UnitImage) -> None:
        await self.db.delete(image)
        await self.db.flush()
