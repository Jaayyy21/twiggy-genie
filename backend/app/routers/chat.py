import uuid

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.agent import chat
from app.rate_limit import limiter
from app.routers.deps import CurrentUser, RawToken, Session
from app.routers.sse import sse_response
from app.schemas import ChatIn, ChatMessageOut
from app.services import accounts, orders

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("")
async def send_message(
    data: ChatIn, user: CurrentUser, token: RawToken, session: Session
) -> StreamingResponse:
    """Streams server-sent events. Each has a "type"; the last one is "done"."""
    limiter.hit(f"chat:{user.id}", limit=20, window_seconds=60)
    usual = await orders.usual(session, user)
    # Give the database connection back now, not when the slow model has finished.
    await session.close()
    session_id, turn = await chat.start_turn(user.id, accounts.profile(user), usual, data)
    return sse_response(chat.run_turn(session_id, turn, token))


@router.get("/{session_id}")
async def read_history(session_id: uuid.UUID, user: CurrentUser) -> list[ChatMessageOut]:
    return await chat.history(user.id, session_id)
