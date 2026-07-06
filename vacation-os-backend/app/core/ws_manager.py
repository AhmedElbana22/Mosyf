import uuid
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """
    Tracks active WebSocket connections per conversation, in-memory.

    NOTE: this is intentionally single-process. It works correctly as long as
    you run one API instance (fine for an MVP). The moment you scale to
    multiple instances behind a load balancer, a connection in process A can't
    see a message delivered to process B's socket - at that point, swap this
    for Redis pub/sub (publish on message send, each instance subscribes and
    forwards to its own local sockets). The repository/service layer below
    doesn't need to change at all when you make that swap.
    """

    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, list[WebSocket]] = defaultdict(list)

    async def connect(self, conversation_id: uuid.UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[conversation_id].append(websocket)

    def disconnect(self, conversation_id: uuid.UUID, websocket: WebSocket) -> None:
        sockets = self._connections.get(conversation_id)
        if sockets and websocket in sockets:
            sockets.remove(websocket)
        if sockets is not None and not sockets:
            self._connections.pop(conversation_id, None)

    async def broadcast(self, conversation_id: uuid.UUID, payload: str) -> None:
        dead_sockets: list[WebSocket] = []
        for socket in self._connections.get(conversation_id, []):
            try:
                await socket.send_text(payload)
            except Exception:
                dead_sockets.append(socket)
        for socket in dead_sockets:
            self.disconnect(conversation_id, socket)


connection_manager = ConnectionManager()
