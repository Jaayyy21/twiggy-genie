from typing import Annotated

from fastapi import APIRouter, Query

from app.routers.deps import CurrentUser, Session
from app.schemas import (
    AddItemIn,
    CartOut,
    MenuOut,
    OrderOut,
    SearchFilters,
    SearchOut,
    SetQuantityIn,
)
from app.services import carts, catalog, orders

router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/restaurants")
async def search_restaurants(
    filters: Annotated[SearchFilters, Query()], user: CurrentUser, session: Session
) -> SearchOut:
    return await catalog.search(session, user, filters)


@router.get("/restaurants/{restaurant_id}/menu")
async def get_menu(restaurant_id: str, user: CurrentUser, session: Session) -> MenuOut:
    return await catalog.menu(session, user, restaurant_id)


@router.get("/cart")
async def view_cart(user: CurrentUser, session: Session) -> CartOut:
    return await carts.view(session, user)


@router.post("/cart/items")
async def add_to_cart(data: AddItemIn, user: CurrentUser, session: Session) -> CartOut:
    return await carts.add_item(session, user, data.dish_id, data.quantity, data.replace_cart)


@router.put("/cart/items/{dish_id}")
async def set_quantity(
    dish_id: str, data: SetQuantityIn, user: CurrentUser, session: Session
) -> CartOut:
    return await carts.set_quantity(session, user, dish_id, data.quantity)


@router.delete("/cart")
async def clear_cart(user: CurrentUser, session: Session) -> CartOut:
    return await carts.clear(session, user)


@router.get("/orders")
async def list_orders(user: CurrentUser, session: Session) -> list[OrderOut]:
    return await orders.list_recent(session, user)


@router.get("/orders/{order_id}")
async def track_order(order_id: str, user: CurrentUser, session: Session) -> OrderOut:
    return await orders.track(session, user, order_id)


@router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: str, user: CurrentUser, session: Session) -> OrderOut:
    return await orders.cancel(session, user, order_id)
