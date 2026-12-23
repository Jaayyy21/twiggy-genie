"""One chat turn from start to finish: load the chat, run the graph, stream events, save."""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator

from app.agent.graph import GRAPH, SORRY, TurnInput
from app.agent.toolbox import open_toolbox
from app.config import settings
from app.db import SessionLocal
from app.errors import AppError
from app.models import ChatMessage, ChatSession
from app.repositories import chats as repo
from app.schemas import ChatIn, ChatMessageOut, ProfileOut, UsualDish

logger = logging.getLogger(__name__)

HISTORY_MESSAGES = 10
CONFIRM_CLICK = "Yes, confirm this order."


def not_found() -> AppError:
    return AppError(
        "CHAT_NOT_FOUND", "You have no chat with this id.", "Start a new chat.", http_status=404
    )


async def history(user_id: uuid.UUID, session_id: uuid.UUID) -> list[ChatMessageOut]:
    async with SessionLocal() as session:
        if await repo.get(session, user_id, session_id) is None:
            raise not_found()
        rows = await repo.list_messages(session, session_id, limit=100)
        return [ChatMessageOut.model_validate(row) for row in rows]


async def start_turn(
    user_id: uuid.UUID, profile: ProfileOut, usual: list[UsualDish], data: ChatIn
) -> tuple[uuid.UUID, TurnInput]:
    """Load the chat (or create it) and save the user's message."""
    message = CONFIRM_CLICK if data.confirm_id else data.message
    if not message:
        raise AppError("INVALID_INPUT", "message: is empty", "Write a message.", http_status=422)
    async with SessionLocal() as session:
        if data.session_id:
            chat = await repo.get(session, user_id, data.session_id)
            if chat is None:
                raise not_found()
        else:
            chat = ChatSession(id=uuid.uuid4(), user_id=user_id, last_turn_was_question=False)
            session.add(chat)
            await session.flush()
        old = await repo.list_messages(session, chat.id, HISTORY_MESSAGES)
        last_trace = (old[-1].tool_trace or []) if old and old[-1].role == "assistant" else []
        turn = TurnInput(
            message=message,
            confirm_id=data.confirm_id,
            pending_id=chat.pending_preview_id,
            asked_last_turn=chat.last_turn_was_question,
            history=[{"role": row.role, "content": row.content} for row in old],
            seen_before="\n".join(
                step["result"]
                for step in last_trace
                if step["ok"] and step["tool"] in ("search_restaurants", "get_menu")
            ),
            profile=profile,
            usual=usual,
        )
        session.add(ChatMessage(session_id=chat.id, role="user", content=message))
        # Spent now, so a turn that breaks halfway can never leave an old yes waiting.
        chat.pending_preview_id = None
        await session.commit()
        return chat.id, turn


async def run_turn(session_id: uuid.UUID, turn: TurnInput, token: str) -> AsyncIterator[dict]:
    """Yield events for the page while the graph works. Always ends with one "done" event."""
    started = time.monotonic()
    yield {"type": "session", "session_id": str(session_id)}
    state = {"text": SORRY, "failed": True}
    trace: list[dict] = []
    preview = None
    try:
        async with (
            asyncio.timeout(settings.turn_timeout_seconds),
            open_toolbox(token) as toolbox,
        ):
            trace = toolbox.trace
            stream = GRAPH.astream(
                {"turn": turn, "toolbox": toolbox}, stream_mode=["custom", "values"], version="v2"
            )
            async for chunk in stream:
                if chunk["type"] == "custom":
                    yield chunk["data"]
                else:
                    state = chunk["data"]
            preview = toolbox.preview
    except Exception:
        # Whatever breaks, the user gets a friendly line, and the log gets the details.
        logger.exception("Chat turn failed")
        state = {"text": SORRY, "failed": True}
    text = state["text"] or SORRY
    asked = state.get("asked", False) or (preview is None and text.endswith("?"))
    usage = {
        "input_tokens": state.get("input_tokens", 0),
        "output_tokens": state.get("output_tokens", 0),
        "latency_ms": round((time.monotonic() - started) * 1000),
    }
    async with SessionLocal() as session:
        chat = await session.get(ChatSession, session_id)
        chat.pending_preview_id = preview["confirmation_id"] if preview else None
        chat.last_turn_was_question = asked
        session.add(
            ChatMessage(
                session_id=session_id,
                role="assistant",
                content=text,
                tool_trace=trace,
                **usage,
            )
        )
        await session.commit()
    failed = state.get("failed", False)
    logger.info("Turn: %s tool calls, %s, failed=%s", len(trace), usage, failed)
    yield {
        "type": "done",
        "text": text,
        "asked": asked,
        "failed": failed,
        "model": state.get("model"),
        "tool_calls": len(trace),
        **usage,
    }
