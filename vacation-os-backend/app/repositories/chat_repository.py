import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import Conversation, Message


class ChatRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_conversation(self, conversation_id: uuid.UUID) -> Conversation | None:
        return await self.db.get(Conversation, conversation_id)

    async def find_existing(
        self, unit_id: uuid.UUID, customer_id: uuid.UUID
    ) -> Conversation | None:
        result = await self.db.execute(
            select(Conversation).where(
                Conversation.unit_id == unit_id, Conversation.customer_id == customer_id
            )
        )
        return result.scalar_one_or_none()

    async def create_conversation(self, conversation: Conversation) -> Conversation:
        self.db.add(conversation)
        await self.db.flush()
        await self.db.refresh(conversation)
        return conversation

    async def list_for_user(self, user_id: uuid.UUID) -> list[Conversation]:
        result = await self.db.execute(
            select(Conversation)
            .where(or_(Conversation.customer_id == user_id, Conversation.owner_id == user_id))
            .order_by(Conversation.last_message_at.desc().nulls_last(), Conversation.created_at.desc())
        )
        return list(result.scalars().all())

    async def create_message(self, message: Message) -> Message:
        self.db.add(message)
        await self.db.flush()
        await self.db.refresh(message)
        return message

    async def list_messages(
        self, conversation_id: uuid.UUID, page: int = 1, page_size: int = 50
    ) -> list[Message]:
        offset = (page - 1) * page_size
        result = await self.db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .offset(offset)
            .limit(page_size)
        )
        return list(result.scalars().all())

    async def last_message(self, conversation_id: uuid.UUID) -> Message | None:
        result = await self.db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def unread_count(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> int:
        result = await self.db.execute(
            select(func.count()).where(
                Message.conversation_id == conversation_id,
                Message.sender_id != user_id,
                Message.is_read.is_(False),
            )
        )
        return result.scalar_one()

    async def mark_read(self, conversation_id: uuid.UUID, reader_id: uuid.UUID) -> None:
        result = await self.db.execute(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.sender_id != reader_id,
                Message.is_read.is_(False),
            )
        )
        for message in result.scalars().all():
            message.is_read = True
        await self.db.flush()
