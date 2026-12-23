"""Server-sent events: one JSON object per event, over a normal HTTP response."""

import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse


def sse_response(events: AsyncIterator[dict]) -> StreamingResponse:
    async def lines() -> AsyncIterator[str]:
        async for event in events:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        lines(),
        media_type="text/event-stream",
        # Tells proxies to pass every event on at once.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
