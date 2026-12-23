import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Cart, Dish, Order, OrderEvent, OrderItem, OrderPreview, User
from app.repositories.accounts import get_user_by_token_hash
from app.security import hash_token
from app.services.lifecycle import ALLOWED_TRANSITIONS, STAGES, can_move, timeline
from app.services.orders import record_due_events

START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
ETA = 40


def statuses(minutes: float, cancelled_after: float | None = None, speed: float = 1):
    cancelled_at = None
    if cancelled_after is not None:
        cancelled_at = START + timedelta(minutes=cancelled_after)
    now = START + timedelta(minutes=minutes)
    return [status for status, _ in timeline(START, ETA, cancelled_at, now, speed)]


@pytest.mark.parametrize(
    "minutes, status",
    [
        (0, "PLACED"),
        (4, "ACCEPTED"),
        (12, "PREPARING"),
        (24, "OUT_FOR_DELIVERY"),
        (39.9, "OUT_FOR_DELIVERY"),
        (40, "DELIVERED"),
        (9999, "DELIVERED"),
    ],
)
def test_status_follows_the_clock(minutes, status):
    assert statuses(minutes)[-1] == status


def test_simulator_speed():
    assert statuses(4, speed=10)[-1] == "DELIVERED"


def test_cancelled_order_stops_moving():
    assert statuses(9999, cancelled_after=5) == ["PLACED", "ACCEPTED", "CANCELLED"]


def test_stages_only_make_allowed_moves():
    names = [status for status, _ in STAGES]
    assert all(can_move(a, b) for a, b in zip(names, names[1:], strict=False))
    assert not can_move("PLACED", "DELIVERED")
    cancellable = {status for status in ALLOWED_TRANSITIONS if can_move(status, "CANCELLED")}
    assert cancellable == {"PLACED", "ACCEPTED"}


@pytest.fixture
def place_order(session):
    """Insert an order directly, so that a test can choose how long ago it was placed."""

    async def place(headers, minutes_ago: float = 0) -> str:
        raw = headers["Authorization"].removeprefix("Bearer ")
        user: User = await get_user_by_token_hash(session, hash_token(raw))
        dish = await session.get(Dish, "D0001")
        placed_at = datetime.now(UTC) - timedelta(minutes=minutes_ago / settings.sim_speed)
        cart = Cart(id=uuid.uuid4(), user_id=user.id, status="ordered")
        session.add(cart)
        await session.flush()
        preview = OrderPreview(
            id=str(uuid.uuid4()), user_id=user.id, cart_id=cart.id, cart_hash="test",
            total=dish.price, step=1, expires_at=placed_at, consumed_at=placed_at,
        )  # fmt: skip
        session.add(preview)
        await session.flush()
        order = Order(
            id=uuid.uuid4(), user_id=user.id, preview_id=preview.id,
            restaurant_id=dish.restaurant_id, delivery_address=user.address,
            total=dish.price, eta_minutes=ETA, placed_at=placed_at,
        )  # fmt: skip
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                order_id=order.id, dish_id=dish.id, dish_name=dish.name,
                unit_price=dish.price, quantity=1,
            )
        )  # fmt: skip
        await session.commit()
        return str(order.id)

    return place


async def test_track_and_cancel(client, login_as, place_order):
    headers = await login_as()
    order_id = await place_order(headers)
    order = (await client.get(f"/api/orders/{order_id}", headers=headers)).json()
    assert order["status"] == "PLACED" and order["can_cancel"]
    assert order["items"][0]["dish_id"] == "D0001"
    cancelled = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.json()["status"] == "CANCELLED"
    again = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert again.status_code == 409


async def test_cannot_cancel_once_preparing(client, login_as, place_order):
    headers = await login_as()
    order_id = await place_order(headers, minutes_ago=13)
    response = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert response.json()["error"]["code"] == "CANNOT_CANCEL"
    order = (await client.get(f"/api/orders/{order_id}", headers=headers)).json()
    assert order["status"] == "PREPARING" and not order["can_cancel"]


async def test_orders_of_another_user_do_not_exist(client, login_as, place_order):
    order_id = await place_order(await login_as())
    stranger = await login_as()
    theirs = await client.get(f"/api/orders/{order_id}", headers=stranger)
    made_up = await client.get("/api/orders/not-an-id", headers=stranger)
    cancel = await client.post(f"/api/orders/{order_id}/cancel", headers=stranger)
    assert theirs.status_code == made_up.status_code == cancel.status_code == 404
    assert theirs.json() == made_up.json()
    assert (await client.get("/api/orders", headers=stranger)).json() == []


async def test_ticker_catches_up_and_never_repeats_an_event(login_as, place_order, session):
    order_id = await place_order(await login_as(), minutes_ago=25)
    await record_due_events(session)
    await record_due_events(session)
    saved = await session.scalars(
        select(OrderEvent.status)
        .where(OrderEvent.order_id == uuid.UUID(order_id))
        .order_by(OrderEvent.at)
    )
    assert list(saved) == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"]


async def test_status_changes_are_pushed_until_the_order_is_final(
    client, login_as, place_order, monkeypatch
):
    headers = await login_as()
    order_id = await place_order(headers)
    monkeypatch.setattr(settings, "ticker_seconds", 0.02)
    monkeypatch.setattr(settings, "sim_speed", ETA * 60)  # delivered in one second
    response = await client.get(f"/api/orders/{order_id}/events", headers=headers)
    assert response.headers["content-type"].startswith("text/event-stream")
    pushed = [json.loads(line[6:])["status"] for line in response.text.splitlines() if line]
    assert pushed[-1] == "DELIVERED" and 1 < len(pushed) == len(set(pushed))
    stranger = await login_as()
    assert (await client.get(f"/api/orders/{order_id}/events", headers=stranger)).status_code == 404
