"""Background loop that writes order_events while orders are on their way."""

import asyncio
import logging

from app.config import settings
from app.db import SessionLocal
from app.services.orders import record_due_events

logger = logging.getLogger(__name__)

# Set this when an order is placed. With no active order the loop waits here and makes no
# queries, so the free database can go to sleep.
order_placed = asyncio.Event()


async def run_ticker() -> None:
    while True:
        order_placed.clear()
        try:
            async with SessionLocal() as session:
                still_active = await record_due_events(session)
        except Exception:
            # Events are derived from timestamps, so the next round catches up on its own.
            logger.exception("Ticker round failed")
            still_active = 1
        if still_active:
            await asyncio.sleep(settings.ticker_seconds)
        else:
            await order_placed.wait()
