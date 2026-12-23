import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal
from app.errors import AppError
from app.models import Order, User
from app.repositories import catalog as catalog_repo
from app.repositories import orders as repo
from app.schemas import OrderEventOut, OrderLine, OrderOut, UsualDish
from app.services.carts import check_can_order
from app.services.food_rules import rules_for
from app.services.lifecycle import can_move, timeline


def order_timeline(order: Order) -> list[tuple[str, datetime]]:
    # An order placed a moment ago can be ahead of this server's clock by a hair, because the
    # database sets placed_at. Never look at a time before the order existed.
    now = max(datetime.now(UTC), order.placed_at)
    return timeline(order.placed_at, order.eta_minutes, order.cancelled_at, now, settings.sim_speed)


async def order_out(session: AsyncSession, order: Order) -> OrderOut:
    events = order_timeline(order)
    status = events[-1][0]
    restaurant = await catalog_repo.get_restaurant(session, order.restaurant_id)
    return OrderOut(
        order_id=order.id,
        status=status,
        can_cancel=can_move(status, "CANCELLED"),
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.safe_name,
        delivery_address=order.delivery_address,
        total=order.total,
        eta_minutes=order.eta_minutes,
        items=[
            OrderLine(
                dish_id=item.dish_id,
                name=item.dish_name,
                unit_price=item.unit_price,
                quantity=item.quantity,
            )
            for item in await repo.list_items(session, order.id)
        ],
        timeline=[OrderEventOut(status=status, at=at) for status, at in events],
    )


async def _get_own_order(
    session: AsyncSession, user: User, order_id: str, lock: bool = False
) -> Order:
    """Someone else's order and a made-up id give the same answer, so ids leak nothing."""
    try:
        order = await repo.get(session, user.id, uuid.UUID(order_id), lock)
    except ValueError:
        order = None
    if order is None:
        raise AppError(
            "ORDER_NOT_FOUND",
            "You have no order with this id.",
            "Check the order_id that was returned when the order was placed.",
            http_status=404,
        )
    return order


async def track(session: AsyncSession, user: User, order_id: str | None = None) -> OrderOut:
    """Without an id: the user's latest order."""
    if order_id is not None:
        return await order_out(session, await _get_own_order(session, user, order_id))
    latest = await repo.list_recent(session, user.id, limit=1)
    if not latest:
        raise AppError(
            "ORDER_NOT_FOUND",
            "You have no orders yet.",
            "Place an order first.",
            http_status=404,
        )
    return await order_out(session, latest[0])


async def follow(user: User, order_id: str) -> AsyncIterator[OrderOut]:
    """The order now, and again each time its status changes, until it is final. Opens a
    short database session per look, so a page left open holds no connection."""
    last_status = None
    while last_status not in ("DELIVERED", "CANCELLED"):
        async with SessionLocal() as session:
            order = await track(session, user, order_id)
        if order.status != last_status:
            last_status = order.status
            yield order
        await asyncio.sleep(settings.ticker_seconds)


async def list_recent(session: AsyncSession, user: User) -> list[OrderOut]:
    return [
        await order_out(session, order)
        for order in await repo.list_recent(session, user.id, limit=10)
    ]


async def usual(session: AsyncSession, user: User) -> list[UsualDish]:
    """What this user orders most. A dish that was fine last month may break today's profile."""
    rules = rules_for(user, None)
    dishes = []
    for dish_id, times in await repo.most_ordered_dishes(session, user.id, limit=3):
        dish = await catalog_repo.get_dish(session, dish_id)
        restaurant = await catalog_repo.get_restaurant(session, dish.restaurant_id)
        try:
            check_can_order(user, rules, dish, restaurant)
            problem = None
        except AppError as error:
            problem = error.message
        dishes.append(
            UsualDish(
                dish_id=dish.id,
                name=dish.safe_name,
                restaurant_name=restaurant.safe_name,
                price=dish.price,
                times_ordered=times,
                blocked_reason=problem,
            )
        )
    return dishes


async def cancel(session: AsyncSession, user: User, order_id: str) -> OrderOut:
    order = await _get_own_order(session, user, order_id, lock=True)
    status = order_timeline(order)[-1][0]
    if not can_move(status, "CANCELLED"):
        raise AppError(
            "CANNOT_CANCEL",
            f"This order is {status}. Orders can be cancelled only before PREPARING.",
            "Track the order instead.",
        )
    order.cancelled_at = max(datetime.now(UTC), order.placed_at)
    await repo.add_events(session, order.id, order_timeline(order))
    await session.commit()
    return await order_out(session, order)


async def record_due_events(session: AsyncSession) -> int:
    """Save the statuses that unfinished orders have reached. Returns how many orders are
    still on their way."""
    still_active = 0
    for order in await repo.list_unfinished(session):
        events = order_timeline(order)
        await repo.add_events(session, order.id, events)
        if events[-1][0] not in ("DELIVERED", "CANCELLED"):
            still_active += 1
    await session.commit()
    return still_active
