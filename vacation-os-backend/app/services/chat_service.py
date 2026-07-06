import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, UnauthorizedError
from app.models.chat import Conversation, Message
from app.repositories.chat_repository import ChatRepository
from app.repositories.unit_repository import UnitRepository
from app.schemas.chat import ConversationSummary, MessageCreate


class ChatService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.chat = ChatRepository(db)
        self.units = UnitRepository(db)

    async def start_or_get_conversation(self, customer_id: uuid.UUID, unit_id: uuid.UUID) -> Conversation:
        unit = await self.units.get_by_id(unit_id)
        if unit is None:
            raise NotFoundError("Unit not found")

        existing = await self.chat.find_existing(unit_id, customer_id)
        if existing is not None:
            return existing

        conversation = Conversation(unit_id=unit_id, customer_id=customer_id, owner_id=unit.owner_id)
        conversation = await self.chat.create_conversation(conversation)
        await self.db.commit()
        return conversation

    async def get_conversation_for_participant(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation:
        conversation = await self.chat.get_conversation(conversation_id)
        if conversation is None:
            raise NotFoundError("Conversation not found")
        if user_id not in (conversation.customer_id, conversation.owner_id):
            raise UnauthorizedError("You are not part of this conversation")
        return conversation

    async def list_my_conversations(self, user_id: uuid.UUID) -> list[ConversationSummary]:
        conversations = await self.chat.list_for_user(user_id)
        summaries: list[ConversationSummary] = []
        for conv in conversations:
            last = await self.chat.last_message(conv.id)
            unread = await self.chat.unread_count(conv.id, user_id)
            summaries.append(
                ConversationSummary(
                    id=conv.id,
                    unit_id=conv.unit_id,
                    customer_id=conv.customer_id,
                    owner_id=conv.owner_id,
                    created_at=conv.created_at,
                    last_message=last.content if last else None,
                    last_message_at=last.created_at if last else None,
                    unread_count=unread,
                )
            )
        return summaries

    async def get_messages(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, page: int = 1, page_size: int = 50
    ) -> list[Message]:
        await self.get_conversation_for_participant(conversation_id, user_id)
        return await self.chat.list_messages(conversation_id, page, page_size)

    async def send_message(
        self, conversation_id: uuid.UUID, sender_id: uuid.UUID, data: MessageCreate
    ) -> Message:
        conversation = await self.get_conversation_for_participant(conversation_id, sender_id)

        message = Message(conversation_id=conversation.id, sender_id=sender_id, content=data.content)
        message = await self.chat.create_message(message)

        conversation.last_message_at = datetime.now(timezone.utc)

        await self.db.commit()
        await self.db.refresh(message)
        return message

    async def mark_conversation_read(self, conversation_id: uuid.UUID, reader_id: uuid.UUID) -> None:
        await self.get_conversation_for_participant(conversation_id, reader_id)
        await self.chat.mark_read(conversation_id, reader_id)
        await self.db.commit()
