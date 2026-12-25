import asyncio
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import func, select, update

from app.models import Dish, Order, OrderEvent, OrderPreview, Restaurant

TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "update_cart_item", "clear_cart",
    "view_cart", "preview_order", "place_order", "track_order", "cancel_order",
}  # fmt: skip
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
ACCEPT = {"Accept": "application/json, text/event-stream"}


async def order_count(session, preview_id):
    return await session.scalar(
        select(func.count()).select_from(Order).where(Order.preview_id == preview_id)
    )


async def test_tools_have_typed_schemas_and_never_ask_for_identity(mcp_url, login_as):
    async with httpx2.AsyncClient(headers=await login_as()) as http:
        async with Client(streamable_http_client(mcp_url, http_client=http)) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == TOOLS
    for tool in tools.values():
        assert tool.description and tool.output_schema["properties"]
        assert not {"user_id", "address", "price", "token"} & set(tool.input_schema["properties"])
    assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
    assert tools["get_menu"].input_schema["required"] == ["restaurant_id"]
    assert tools["add_to_cart"].input_schema["required"] == ["dish_id"]
    assert tools["view_cart"].annotations.read_only_hint
    assert tools["place_order"].annotations.destructive_hint


async def test_every_request_needs_a_live_token(mcp_url, login_as, client):
    revoked = await login_as()
    await client.post("/api/auth/logout", headers=revoked)
    async with httpx2.AsyncClient(headers=ACCEPT) as http:
        for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "wrong"}, revoked):
            response = await http.post(mcp_url, json=INITIALIZE, headers=headers)
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_trailing_slash_host_check_and_older_clients(mcp_url, login_as):
    async with httpx2.AsyncClient(headers={**ACCEPT, **await login_as()}) as http:
        for url in (mcp_url, mcp_url + "/"):
            response = await http.post(url, json=INITIALIZE)
            assert response.status_code == 200
            assert response.json()["result"]["serverInfo"]["name"] == "Twiggy"
        evil = await http.post(mcp_url, json=INITIALIZE, headers={"Host": "evil.example"})
        assert evil.status_code in (403, 421)
        assert (await http.get(mcp_url.replace("/mcp", "/unknown"))).status_code == 404


async def test_order_from_search_to_cancel(call, login_as):
    headers = await login_as("veg", allergens=["peanut"], budget=300)
    found = await call(headers, "search_restaurants", min_spice=3, max_eta_minutes=30)
    dish = found["restaurants"][0]["dishes"][0]
    cart = await call(headers, "add_to_cart", dish_id=dish["dish_id"])
    preview = await call(headers, "preview_order")
    assert preview["total"] == cart["total"] == dish["price"]
    assert not preview["requires_reconfirmation"]
    order = await call(headers, "place_order", confirmation_id=preview["confirmation_id"])
    assert order["status"] == "PLACED" and order["total"] == dish["price"]
    assert (await call(headers, "view_cart"))["items"] == []
    latest = await call(headers, "track_order")
    assert latest["order_id"] == order["order_id"]
    cancelled = await call(headers, "cancel_order", order_id=order["order_id"])
    assert cancelled["status"] == "CANCELLED"


async def test_parallel_calls_with_one_id_create_one_order(call, login_as, pick, session):
    headers = await login_as()
    await call(headers, "add_to_cart", dish_id=pick()["id"])
    first = (await call(headers, "preview_order"))["confirmation_id"]
    second = (await call(headers, "preview_order"))["confirmation_id"]
    results = await asyncio.gather(
        *(call(headers, "place_order", confirmation_id=i) for i in [first] * 4 + [second] * 2)
    )
    assert sum("order_id" in result for result in results) == 1
    assert await order_count(session, first) + await order_count(session, second) == 1
    again = await call(headers, "place_order", confirmation_id=first)
    assert again["code"] in ("CONFIRMATION_USED", "CART_EMPTY")


async def test_bad_confirmation_ids(call, login_as, pick, session):
    owner, stranger = await login_as(), await login_as()
    dish = pick()
    for headers in (owner, stranger):
        await call(headers, "add_to_cart", dish_id=dish["id"])
    confirmation_id = (await call(owner, "preview_order"))["confirmation_id"]

    for headers, value in ((owner, "yes"), (owner, ""), (stranger, confirmation_id)):
        result = await call(headers, "place_order", confirmation_id=value)
        assert result["code"] == "CONFIRMATION_INVALID"

    await call(owner, "add_to_cart", dish_id=dish["id"])
    changed = await call(owner, "place_order", confirmation_id=confirmation_id)
    assert changed["code"] == "CART_CHANGED"

    confirmation_id = (await call(owner, "preview_order"))["confirmation_id"]
    await session.execute(
        update(OrderPreview)
        .where(OrderPreview.id == confirmation_id)
        .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()
    expired = await call(owner, "place_order", confirmation_id=confirmation_id)
    assert expired["code"] == "CONFIRMATION_EXPIRED"
    assert (await call(owner, "track_order"))["code"] == "ORDER_NOT_FOUND"


async def test_address_change_after_preview_needs_a_new_preview(call, client, login_as, pick):
    headers = await login_as()
    await call(headers, "add_to_cart", dish_id=pick()["id"])
    preview = await call(headers, "preview_order")
    await client.patch("/api/profile", headers=headers, json={"address": "1 New Road, Bengaluru"})
    result = await call(headers, "place_order", confirmation_id=preview["confirmation_id"])
    assert result["code"] == "CART_CHANGED"


async def test_above_2000_needs_a_second_yes(call, login_as, pick, session):
    headers = await login_as(budget=400)
    dish = pick()
    await call(headers, "add_to_cart", dish_id=dish["id"], quantity=2001 // dish["price"] + 1)
    preview = await call(headers, "preview_order")
    assert preview["total"] > 2000 and preview["requires_reconfirmation"]
    assert "second" in preview["message"]
    assert preview["over_budget_by"] == preview["total"] - 400
    assert any("over_budget" in warning for warning in preview["warnings"])

    first_id = preview["confirmation_id"]
    again = await call(headers, "place_order", confirmation_id=first_id)
    assert again["code"] == "RECONFIRM_REQUIRED" and again["total"] == preview["total"]
    assert again["confirmation_id"] != first_id
    assert await order_count(session, first_id) == 0
    used = await call(headers, "place_order", confirmation_id=first_id)
    assert used["code"] == "CONFIRMATION_USED"
    order = await call(headers, "place_order", confirmation_id=again["confirmation_id"])
    assert order["status"] == "PLACED"


@pytest.mark.parametrize("extra_rupees, needs_second", [(0, False), (1, True)])
async def test_exactly_2000_is_not_above_2000(
    call, login_as, pick, session, extra_rupees, needs_second
):
    dish = pick()
    price = update(Dish).where(Dish.id == dish["id"])
    await session.execute(price.values(price=2000 + extra_rupees))
    await session.commit()
    try:
        headers = await login_as()
        await call(headers, "add_to_cart", dish_id=dish["id"])
        preview = await call(headers, "preview_order")
        result = await call(headers, "place_order", confirmation_id=preview["confirmation_id"])
    finally:
        await session.execute(price.values(price=dish["price"]))
        await session.commit()
    assert preview["requires_reconfirmation"] is needs_second
    assert ("order_id" in result) is not needs_second


async def test_restaurant_closing_after_preview_stops_the_order(call, login_as, pick, session):
    dish = pick()
    headers = await login_as()
    await call(headers, "add_to_cart", dish_id=dish["id"])
    preview = await call(headers, "preview_order")
    restaurant = update(Restaurant).where(Restaurant.id == dish["restaurant_id"])
    await session.execute(restaurant.values(is_open=False))
    await session.commit()
    try:
        result = await call(headers, "place_order", confirmation_id=preview["confirmation_id"])
    finally:
        await session.execute(restaurant.values(is_open=True))
        await session.commit()
    assert result["code"] == "RESTAURANT_CLOSED"


async def test_placed_order_has_its_first_event(call, login_as, pick, session):
    headers = await login_as()
    await call(headers, "add_to_cart", dish_id=pick()["id"])
    preview = await call(headers, "preview_order")
    order = await call(headers, "place_order", confirmation_id=preview["confirmation_id"])
    saved = select(OrderEvent.status).where(OrderEvent.order_id == order["order_id"])
    assert "PLACED" in list(await session.scalars(saved))


async def test_wrong_arguments_get_a_structured_error(call, login_as):
    headers = await login_as()
    missing = await call(headers, "add_to_cart")
    assert missing["code"] == "INVALID_INPUT" and "dish_id" in missing["message"]
    too_many = await call(headers, "search_restaurants", limit=99)
    assert too_many["code"] == "INVALID_INPUT"
    assert (await call(headers, "preview_order"))["code"] == "CART_EMPTY"


async def test_instructions_promise_only_what_the_code_enforces(mcp_url, login_as):
    async with httpx2.AsyncClient(headers=await login_as()) as http:
        async with Client(streamable_http_client(mcp_url, http_client=http)) as client:
            instructions = " ".join(client.instructions.split())
    assert "budget come from the user's profile and are always enforced" not in instructions
    assert "budget only warns" in instructions


NULL_CALLS = [
    ("search_restaurants", {"query": "do\0sa"}),
    ("search_restaurants", {"cuisine": "\0"}),
    ("get_menu", {"restaurant_id": "R001\0"}),
    ("add_to_cart", {"dish_id": "D0001\0"}),
    ("place_order", {"confirmation_id": "\0"}),
]


@pytest.mark.parametrize("tool, arguments", NULL_CALLS)
async def test_a_null_character_gets_a_clear_message(call, login_as, tool, arguments):
    refused = await call(await login_as(), tool, **arguments)
    assert refused["code"] == "INVALID_INPUT" and "null character" in refused["message"]


async def test_a_null_character_over_rest(client, login_as):
    headers = await login_as()
    found = await client.get("/api/restaurants", params={"query": "\0"}, headers=headers)
    renamed = await client.patch("/api/profile", json={"name": "a\0b"}, headers=headers)
    chat = await client.post("/api/chat", json={"message": "hi\0"}, headers=headers)
    for response in (found, renamed, chat):
        assert response.status_code == 422
        assert "null character" in response.json()["error"]["message"]


async def test_search_says_if_known_food_is_unavailable_here(call, login_as):
    pune = await login_as(city="Pune")

    async def unavailable(headers, **filters):
        return (await call(headers, "search_restaurants", **filters))["unavailable_here"]

    assert await unavailable(pune, query="chicken biryani")  # sold in other cities only
    assert not await unavailable(pune, query="dinner")  # not a food Twiggy knows
    assert not await unavailable(pune, query="dosa")
    assert not await unavailable(pune, query="dosa", max_price=1)  # only the filter hides it
    allergic = await login_as(city="Chennai", allergens=["egg"])
    assert await unavailable(allergic, query="egg fried rice")
