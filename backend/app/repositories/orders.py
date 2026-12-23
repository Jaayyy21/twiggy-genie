import uuid
from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order, OrderEvent, OrderItem, OrderPreview


async def lock_preview(
    session: AsyncSession, user_id: uuid.UUID, preview_id: str
) -> OrderPreview | None:
    return await session.scalar(
        select(OrderPreview)
        .where(OrderPreview.id == preview_id, OrderPreview.user_id == user_id)
        .with_for_update()
    )


async def get(
    session: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID, lock: bool = False
) -> Order | None:
    statement = select(Order).where(Order.id == order_id, Order.user_id == user_id)
    if lock:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def list_recent(session: AsyncSession, user_id: uuid.UUID, limit: int) -> list[Order]:
    rows = await session.scalars(
        select(Order).where(Order.user_id == user_id).order_by(Order.placed_at.desc()).limit(limit)
    )
    return list(rows)


async def list_items(session: AsyncSession, order_id: uuid.UUID) -> list[OrderItem]:
    rows = await session.scalars(
        select(OrderItem).where(OrderItem.order_id == order_id).order_by(OrderItem.dish_id)
    )
    return list(rows)


async def most_ordered_dishes(
    session: AsyncSession, user_id: uuid.UUID, limit: int
) -> list[tuple[str, int]]:
    """Dish ids with the number of orders they were in, most frequent first."""
    times = func.count()
    rows = await session.execute(
        select(OrderItem.dish_id, times)
        .join(Order, OrderItem.order_id == Order.id)
        .where(Order.user_id == user_id, Order.cancelled_at.is_(None))
        .group_by(OrderItem.dish_id)
        .order_by(times.desc(), func.max(Order.placed_at).desc())
        .limit(limit)
    )
    return [(dish_id, count) for dish_id, count in rows]


async def list_unfinished(session: AsyncSession) -> list[Order]:
    """Orders with no final event yet, for any user. Only the ticker uses this. The lock makes
    it wait for a cancellation in progress, instead of saving a step that never happened."""
    finished = exists().where(
        OrderEvent.order_id == Order.id, OrderEvent.status.in_(("DELIVERED", "CANCELLED"))
    )
    return list(await session.scalars(select(Order).where(~finished).with_for_update()))


async def add_events(
    session: AsyncSession, order_id: uuid.UUID, events: list[tuple[str, datetime]]
) -> None:
    """Save events, skipping the ones already saved."""
    rows = [
        {"id": uuid.uuid4(), "order_id": order_id, "status": status, "at": at}
        for status, at in events
    ]
    await session.execute(
        insert(OrderEvent).on_conflict_do_nothing(index_elements=["order_id", "status"]), rows
    )
