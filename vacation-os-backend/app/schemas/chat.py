import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    unit_id: uuid.UUID


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    unit_id: uuid.UUID
    customer_id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime


class ConversationSummary(ConversationRead):
    """Conversation plus a preview of the last message, for a chat list screen."""

    last_message: str | None = None
    last_message_at: datetime | None = None
    unread_count: int = 0


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID
    content: str
    is_read: bool
    created_at: datetime


class WebSocketMessage(BaseModel):
    """Envelope for messages sent/received over the WebSocket connection."""

    type: str = "message"
    data: MessageRead
