import uuid

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, status
from jose import JWTError
from pydantic import ValidationError as PydanticValidationError

from app.api.deps import CurrentUser, DbSession
from app.core.database import AsyncSessionLocal
from app.core.exceptions import NotFoundError, UnauthorizedError
from app.core.security import decode_token
from app.core.ws_manager import connection_manager
from app.repositories.user_repository import UserRepository
from app.schemas.chat import (
    ConversationCreate,
    ConversationRead,
    ConversationSummary,
    MessageCreate,
    MessageRead,
    WebSocketMessage,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/conversations", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def start_conversation(
    payload: ConversationCreate, db: DbSession, user: CurrentUser
) -> ConversationRead:
    try:
        conversation = await ChatService(db).start_or_get_conversation(user.id, payload.unit_id)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ConversationRead.model_validate(conversation)


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(db: DbSession, user: CurrentUser) -> list[ConversationSummary]:
    return await ChatService(db).list_my_conversations(user.id)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageRead])
async def get_messages(
    conversation_id: uuid.UUID, db: DbSession, user: CurrentUser, page: int = 1, page_size: int = 50
) -> list[MessageRead]:
    try:
        messages = await ChatService(db).get_messages(conversation_id, user.id, page, page_size)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UnauthorizedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return [MessageRead.model_validate(m) for m in messages]


@router.post(
    "/conversations/{conversation_id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def mark_read(conversation_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    try:
        await ChatService(db).mark_conversation_read(conversation_id, user.id)
    except NotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UnauthorizedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.websocket("/ws/{conversation_id}")
async def chat_websocket(websocket: WebSocket, conversation_id: uuid.UUID) -> None:
    """
    Real-time chat channel for a single conversation.

    Auth: browsers can't attach custom headers to a WebSocket handshake, so
    the access token is passed as a query param: /ws/{id}?token=...
    This is standard practice for WS auth, but it does mean access tokens can
    end up in server access logs - keep access-token lifetimes short (the
    default here is 30 minutes) and never log query strings in production.
    """
    token = websocket.query_params.get("token")
    if token is None:
        await websocket.close(code=4401)
        return

    try:
        user_id = decode_token(token, expected_type="access")
    except JWTError:
        await websocket.close(code=4401)
        return

    async with AsyncSessionLocal() as db:
        user = await UserRepository(db).get_by_id(user_id)
        if user is None or not user.is_active:
            await websocket.close(code=4401)
            return

        service = ChatService(db)
        try:
            await service.get_conversation_for_participant(conversation_id, user.id)
        except NotFoundError:
            await websocket.close(code=4404)
            return
        except UnauthorizedError:
            await websocket.close(code=4403)
            return

        # Capture this before the rollback below - rollback() expires every
        # object in the session (user included), and a plain attribute
        # access on an expired object after that point would try to lazy-load
        # synchronously and crash under async SQLAlchemy.
        user_id = user.id

        # Root-cause fix: the check above ran a read-only SELECT, which
        # silently opened a transaction that would otherwise stay open for
        # the life of the socket. Postgres's now()/CURRENT_TIMESTAMP reflects
        # *transaction start time*, not statement time - so any message sent
        # later in that same open transaction would get stamped with roughly
        # "when the socket connected" instead of "when it was actually sent".
        # Closing it here means every send_message() call below starts its
        # own fresh transaction with an accurate clock.
        await db.rollback()

        await connection_manager.connect(conversation_id, websocket)
        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    payload = MessageCreate.model_validate_json(raw)
                except PydanticValidationError:
                    await websocket.send_json({"type": "error", "detail": "Invalid message format"})
                    continue

                message = await service.send_message(conversation_id, user_id, payload)
                envelope = WebSocketMessage(data=MessageRead.model_validate(message))
                await connection_manager.broadcast(conversation_id, envelope.model_dump_json())
        except (WebSocketDisconnect, RuntimeError):
            # RuntimeError covers the case where the client already dropped
            # the connection but the receive loop hadn't yet been told -
            # treat it the same as a clean disconnect rather than a crash.
            pass
        finally:
            connection_manager.disconnect(conversation_id, websocket)
