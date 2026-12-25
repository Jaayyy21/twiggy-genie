"""Turning a cart into an order. An order needs a confirmation_id, which only a preview creates."""

import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError
from app.models import Cart, CartItem, Dish, Order, OrderItem, OrderPreview, Restaurant, User
from app.repositories import carts as cart_repo
from app.repositories import catalog as catalog_repo
from app.repositories import orders as repo
from app.schemas import CartOut, FoodExtras, OrderOut, PreviewOut
from app.services import carts
from app.services.eta import eta_minutes, travel_minutes
from app.services.food_rules import rules_for
from app.services.limits import tighten
from app.services.orders import order_out, order_timeline
from app.ticker import order_placed


def hash_cart(user: User, restaurant: Restaurant, rows: list[tuple[CartItem, Dish]]) -> str:
    """Changes when anything the user agreed to changes."""
    agreed = {
        "restaurant": restaurant.id,
        "address": user.address,
        "items": [[dish.id, item.quantity, dish.price] for item, dish in rows],
    }
    return hashlib.sha256(json.dumps(agreed).encode()).hexdigest()


async def load_valid_cart(
    session: AsyncSession, user: User
) -> tuple[Cart, Restaurant, list[tuple[CartItem, Dish]]]:
    """Lock the active cart and check every rule again, against today's profile."""
    cart = await cart_repo.lock_active(session, user.id)
    rows = await cart_repo.list_items(session, cart.id)
    if not rows:
        raise AppError("CART_EMPTY", "The cart is empty.", "Add a dish with add_to_cart first.")
    restaurant = await catalog_repo.get_restaurant(session, cart.restaurant_id)
    rules = rules_for(user, cart)
    for _, dish in rows:
        carts.check_can_order(user, rules, dish, restaurant)
    return cart, restaurant, rows


def new_preview(user: User, cart: Cart, cart_hash: str, total: int, step: int) -> OrderPreview:
    return OrderPreview(
        id=secrets.token_urlsafe(24),
        user_id=user.id,
        cart_id=cart.id,
        cart_hash=cart_hash,
        total=total,
        step=step,
        expires_at=datetime.now(UTC) + timedelta(minutes=settings.confirmation_minutes),
    )


def cart_total(rows: list[tuple[CartItem, Dish]]) -> int:
    return sum(item.quantity * dish.price for item, dish in rows)


async def preview(session: AsyncSession, user: User, extras: FoodExtras) -> PreviewOut:
    await tighten(session, user, extras)
    cart, restaurant, rows = await load_valid_cart(session, user)
    total = cart_total(rows)
    record = new_preview(user, cart, hash_cart(user, restaurant, rows), total, step=1)
    session.add(record)
    await session.commit()
    return preview_out(record, await carts.cart_out(session, user, cart))


def preview_out(record: OrderPreview, cart: CartOut) -> PreviewOut:
    needs_second_yes = record.total > settings.reconfirm_above
    message = (
        "Nothing is ordered yet. Show this to the user and wait for a clear yes, then call "
        "place_order with this confirmation_id."
    )
    if needs_second_yes:
        message += (
            f" The total is above ₹{settings.reconfirm_above}, so that call will not order yet: "
            "it returns RECONFIRM_REQUIRED with a new confirmation_id. Ask the user a second "
            "time and call place_order again with the new one."
        )
    return PreviewOut(
        **cart.model_dump(),
        confirmation_id=record.id,
        expires_at=record.expires_at,
        requires_reconfirmation=needs_second_yes,
        message=message,
    )


async def place(session: AsyncSession, user: User, confirmation_id: str) -> OrderOut:
    """One transaction. The row lock makes a second call with the same id wait, and then find
    it already used."""
    record = await repo.lock_preview(session, user.id, confirmation_id)
    if record is None:
        raise AppError(
            "CONFIRMATION_INVALID",
            "This confirmation_id does not exist for this user.",
            "Call preview_order, show the preview to the user and use the id it returns.",
        )
    if record.consumed_at:
        raise AppError(
            "CONFIRMATION_USED",
            "This confirmation_id was already used. No new order was placed.",
            "Use track_order to see the last order, or preview_order to start a new one.",
        )
    if record.expires_at <= datetime.now(UTC):
        raise AppError(
            "CONFIRMATION_EXPIRED",
            f"This confirmation_id is older than {settings.confirmation_minutes} minutes.",
            "Call preview_order again and ask the user to confirm the new preview.",
        )
    cart, restaurant, rows = await load_valid_cart(session, user)
    if cart.id != record.cart_id or hash_cart(user, restaurant, rows) != record.cart_hash:
        raise AppError(
            "CART_CHANGED",
            "The cart, a price or the address changed after this preview.",
            "Call preview_order again and ask the user to confirm the new preview.",
        )

    record.consumed_at = datetime.now(UTC)
    if record.total > settings.reconfirm_above and record.step == 1:
        second = new_preview(user, cart, record.cart_hash, record.total, step=2)
        session.add(second)
        await session.commit()
        raise AppError(
            "RECONFIRM_REQUIRED",
            f"Not ordered yet. ₹{record.total} is above ₹{settings.reconfirm_above}, so the user "
            "must confirm a second time.",
            f"Tell the user the total is ₹{record.total} and ask again. Only after a second clear "
            "yes, call place_order with the new confirmation_id given here.",
            details={
                "confirmation_id": second.id,
                "total": second.total,
                "expires_at": second.expires_at.isoformat(),
            },
        )

    now = datetime.now(UTC)
    order = Order(
        id=uuid.uuid4(),
        user_id=user.id,
        preview_id=record.id,
        restaurant_id=restaurant.id,
        delivery_address=user.address,
        total=record.total,
        eta_minutes=eta_minutes(
            [dish.prep_minutes for _, dish in rows], travel_minutes(user, restaurant)
        ),
        placed_at=now,
    )
    session.add(order)
    await session.flush()
    session.add_all(
        OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            dish_name=dish.safe_name,
            unit_price=dish.price,
            quantity=item.quantity,
        )
        for item, dish in rows
    )
    cart.status = "ordered"
    await repo.add_events(session, order.id, order_timeline(order))
    await session.commit()
    order_placed.set()
    return await order_out(session, order)
