from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.routers.deps import CurrentUser, Session
from app.routers.sse import sse_response
from app.schemas import (
    AddItemIn,
    CartOut,
    FoodExtras,
    MenuOut,
    OrderOut,
    PlaceOrderIn,
    PreviewOut,
    RestaurantPageOut,
    SearchFilters,
    SearchOut,
    SetQuantityIn,
    UsualDish,
)
from app.services import carts, catalog, checkout, orders

router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/restaurants")
async def search_restaurants(
    filters: Annotated[SearchFilters, Query()], user: CurrentUser, session: Session
) -> SearchOut:
    return await catalog.search(session, user, filters)


@router.get("/restaurants/{restaurant_id}")
async def restaurant_page(
    restaurant_id: str, user: CurrentUser, session: Session
) -> RestaurantPageOut:
    return await catalog.restaurant_page(session, user, restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu")
async def get_menu(
    restaurant_id: str, extras: Annotated[FoodExtras, Query()], user: CurrentUser, session: Session
) -> MenuOut:
    return await catalog.menu(session, user, restaurant_id, extras)


@router.get("/cart")
async def view_cart(user: CurrentUser, session: Session) -> CartOut:
    return await carts.view(session, user)


@router.post("/cart/items")
async def add_to_cart(data: AddItemIn, user: CurrentUser, session: Session) -> CartOut:
    return await carts.add_item(session, user, data)


@router.put("/cart/items/{dish_id}")
async def set_quantity(
    dish_id: str, data: SetQuantityIn, user: CurrentUser, session: Session
) -> CartOut:
    return await carts.set_quantity(session, user, dish_id, data)


@router.delete("/cart")
async def clear_cart(user: CurrentUser, session: Session) -> CartOut:
    return await carts.clear(session, user)


@router.post("/orders/preview")
async def preview_order(user: CurrentUser, session: Session) -> PreviewOut:
    return await checkout.preview(session, user, FoodExtras())


@router.post("/orders", status_code=201)
async def place_order(data: PlaceOrderIn, user: CurrentUser, session: Session) -> OrderOut:
    return await checkout.place(session, user, data.confirmation_id)


@router.get("/orders")
async def list_orders(user: CurrentUser, session: Session) -> list[OrderOut]:
    return await orders.list_recent(session, user)


@router.get("/usual")
async def usual(user: CurrentUser, session: Session) -> list[UsualDish]:
    return await orders.usual(session, user)


@router.get("/orders/{order_id}")
async def track_order(order_id: str, user: CurrentUser, session: Session) -> OrderOut:
    return await orders.track(session, user, order_id)


@router.get("/orders/{order_id}/events")
async def follow_order(order_id: str, user: CurrentUser, session: Session) -> StreamingResponse:
    """Pushes the order each time its status changes, until it is delivered or cancelled."""
    await orders.track(session, user, order_id)  # a wrong id gives a normal 404, not a stream
    await session.close()
    updates = orders.follow(user, order_id)
    return sse_response(order.model_dump(mode="json") async for order in updates)


@router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: str, user: CurrentUser, session: Session) -> OrderOut:
    return await orders.cancel(session, user, order_id)
