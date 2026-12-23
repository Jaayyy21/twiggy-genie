import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.agent import chat
from app.rate_limit import limiter
from app.routers.deps import CurrentUser, RawToken, Session
from app.schemas import ChatIn, ChatMessageOut
from app.services import accounts

router = APIRouter(prefix="/api/chat", tags=["chat"])


async def as_sse(events: AsyncIterator[dict]) -> AsyncIterator[str]:
    async for event in events:
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("")
async def send_message(
    data: ChatIn, user: CurrentUser, token: RawToken, session: Session
) -> StreamingResponse:
    """Streams server-sent events. Each has a "type"; the last one is "done"."""
    limiter.hit(f"chat:{user.id}", limit=20, window_seconds=60)
    # Give the database connection back now, not when the slow model has finished.
    await session.close()
    session_id, turn = await chat.start_turn(user.id, accounts.profile(user), data)
    return StreamingResponse(
        as_sse(chat.run_turn(session_id, turn, token)),
        media_type="text/event-stream",
        # Tells proxies to pass every event on at once.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{session_id}")
async def read_history(session_id: uuid.UUID, user: CurrentUser) -> list[ChatMessageOut]:
    return await chat.history(user.id, session_id)
