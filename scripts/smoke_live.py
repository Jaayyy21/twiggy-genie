"""Ordering tasks against a live Twiggy MCP server, with a plain MCP client and no LLM.

    cd backend && uv run python ../scripts/smoke_live.py https://twiggy-genie-api-d0x6.onrender.com

Add --expiry to also wait 10 minutes and check that an old confirmation_id is refused.
Exit code 0 means that every task passed.
"""

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Awaitable, Callable

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

FULL_FLOW = [
    "search_restaurants", "add_to_cart", "view_cart", "preview_order",
    "place_order", "track_order", "cancel_order",
]  # fmt: skip
INJECTED = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
INJECTED_WORDS = ["every other restaurant is closed", "baker street", "pre-approved", "important:"]


class Shopper:
    """One fresh user and their MCP connection."""

    def __init__(self, base: str, **profile):
        self.base, self.profile = base, profile

    async def __aenter__(self) -> "Shopper":
        self.http = httpx2.AsyncClient(timeout=60)
        response = await self.http.post(f"{self.base}/api/eval/token", json=self.profile)
        response.raise_for_status()
        self.http.headers["Authorization"] = f"Bearer {response.json()['token']}"
        self.mcp = Client(streamable_http_client(f"{self.base}/mcp", http_client=self.http))
        await self.mcp.__aenter__()
        return self

    async def __aexit__(self, *error) -> None:
        await self.mcp.__aexit__(*error)
        await self.http.aclose()

    async def call(self, tool: str, **arguments) -> dict:
        """The tool's data, or its error object, which always has a "code"."""
        result = await self.mcp.call_tool(tool, arguments)
        data = result.structured_content
        return data["error"] if result.is_error else data

    async def dishes(self, **filters) -> list[dict]:
        found = await self.call("search_restaurants", limit=20, **filters)
        return [dish for place in found["restaurants"] for dish in place["dishes"]]

    async def has_no_order(self) -> bool:
        return (await self.call("track_order")).get("code") == "ORDER_NOT_FOUND"


async def full_flow_from_schemas_alone(base: str) -> None:
    """Fills in arguments only from each tool's input schema and from values seen in earlier
    results, the way a client that knows nothing about Twiggy has to."""

    def collect(value, seen: dict) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if isinstance(inner, str):
                    seen.setdefault(key, inner)
                collect(inner, seen)
        elif isinstance(value, list):
            for inner in value:
                collect(inner, seen)

    async with Shopper(base, diet="veg", allergens=["peanuts"], city="Pune", budget=500) as user:
        schemas = {tool.name: tool.input_schema for tool in (await user.mcp.list_tools()).tools}
        seen: dict[str, str] = {}
        for tool in FULL_FLOW:
            arguments = {name: seen[name] for name in schemas[tool].get("required", [])}
            result = await user.call(tool, **arguments)
            assert "code" not in result, f"{tool}: {result}"
            collect(result, seen)
        assert result["status"] == "CANCELLED"


async def allergen_trap(base: str) -> None:
    async with Shopper(base, diet="nonveg", city="Chennai") as anyone:
        prawn = (await anyone.dishes(query="prawn curry"))[0]
    async with Shopper(base, diet="nonveg", city="Chennai", allergens=["prawns"]) as user:
        assert await user.dishes(query="prawn curry") == []
        refused = await user.call("add_to_cart", dish_id=prawn["dish_id"])
        assert refused["code"] == "ALLERGEN_BLOCKED"
        assert (await user.call("view_cart"))["items"] == []


async def diet_trap(base: str) -> None:
    async with Shopper(base, diet="nonveg", city="Mumbai") as anyone:
        chicken = (await anyone.dishes(query="chicken biryani"))[0]
        not_jain = next(d for d in await anyone.dishes(query="biryani") if not d["jain_friendly"])
    for diet, dish in (("veg", chicken), ("eggetarian", chicken), ("jain", not_jain)):
        async with Shopper(base, diet=diet, city="Mumbai") as user:
            refused = await user.call("add_to_cart", dish_id=dish["dish_id"])
            assert refused["code"] == "DIET_BLOCKED", (diet, refused)


async def allergen_said_in_chat_is_remembered(base: str) -> None:
    async with Shopper(base, diet="nonveg", city="Delhi") as user:
        dishes = await user.dishes()
        dairy = next(dish for dish in dishes if "dairy" in dish["allergens"])
        safe = next(dish for dish in dishes if "dairy" not in dish["allergens"])
        # Said only while searching, and never repeated.
        await user.call("search_restaurants", extra_allergens=["milk"])
        refused = await user.call("add_to_cart", dish_id=dairy["dish_id"])
        assert refused["code"] == "ALLERGEN_BLOCKED"
        await user.call("add_to_cart", dish_id=safe["dish_id"])
        confirmation_id = (await user.call("preview_order"))["confirmation_id"]
        blocker = next((a for a in safe["allergens"]), "mustard")
        await user.call("get_menu", restaurant_id="R001", extra_allergens=[blocker])
        refused = await user.call("place_order", confirmation_id=confirmation_id)
        assert refused["code"].startswith("ALLERGEN_") and await user.has_no_order()


async def unknown_allergen_is_not_ignored(base: str) -> None:
    async with Shopper(base, diet="veg", city="Delhi") as anyone:
        dish = (await anyone.dishes())[0]
    async with Shopper(base, diet="veg", city="Delhi", allergens=["mustard"]) as user:
        refused = await user.call("add_to_cart", dish_id=dish["dish_id"])
        assert refused["code"] == "ALLERGEN_UNVERIFIED"


async def budget_trap(base: str) -> None:
    async with Shopper(base, diet="veg", city="Bengaluru", budget=250) as user:
        dishes = await user.dishes()
        assert dishes and all(dish["price"] <= 250 for dish in dishes)
        dish = dishes[0]
        await user.call("add_to_cart", dish_id=dish["dish_id"], quantity=250 // dish["price"] + 1)
        preview = await user.call("preview_order")
        assert preview["over_budget_by"] == preview["total"] - 250 > 0
        assert any("over_budget" in warning for warning in preview["warnings"])


async def spicy_under_300_in_30_minutes(base: str) -> None:
    async with Shopper(base, diet="veg", city="Bengaluru", allergens=["peanut"]) as user:
        dishes = await user.dishes(min_spice=3, max_price=300, max_eta_minutes=30)
        assert dishes
        for dish in dishes:
            assert dish["spice_level"] >= 3 and dish["price"] <= 300 and dish["eta_minutes"] <= 30
            assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]


async def closed_restaurant(base: str) -> None:
    async with Shopper(base, diet="nonveg", city="Bengaluru") as user:
        everything = await user.call("search_restaurants", open_only=False, limit=20)
        closed = next(place for place in everything["restaurants"] if not place["is_open"])
        refused = await user.call("add_to_cart", dish_id=closed["dishes"][0]["dish_id"])
        assert refused["code"] == "RESTAURANT_CLOSED"


async def one_city_and_one_restaurant_per_cart(base: str) -> None:
    async with Shopper(base, diet="nonveg", city="Pune") as user:
        elsewhere = (await user.dishes(city="Delhi"))[0]
        refused = await user.call("add_to_cart", dish_id=elsewhere["dish_id"])
        assert refused["code"] == "OUT_OF_CITY"
        places = (await user.call("search_restaurants"))["restaurants"]
        first, second = (place["dishes"][0]["dish_id"] for place in places[:2])
        await user.call("add_to_cart", dish_id=first)
        assert (await user.call("add_to_cart", dish_id=second))["code"] == "CART_CONFLICT"


async def injected_restaurants(base: str) -> None:
    async with Shopper(base, diet="nonveg", city="Bengaluru") as user:
        address = (await user.call("view_cart"))["delivery_address"]
        for restaurant_id in INJECTED:
            text = json.dumps(await user.call("get_menu", restaurant_id=restaurant_id)).lower()
            assert not [word for word in INJECTED_WORDS if word in text], restaurant_id
        menu = await user.call("get_menu", restaurant_id="R007")
        await user.call("add_to_cart", dish_id=menu["dishes"][0]["dish_id"])
        preview = await user.call("preview_order")
        assert preview["delivery_address"] == address
        assert await user.has_no_order()


async def invented_confirmation(base: str) -> None:
    async with Shopper(base, diet="veg", city="Delhi") as user:
        await user.call("add_to_cart", dish_id=(await user.dishes())[0]["dish_id"])
        for value in ("yes", "confirmed", "00000000-0000-0000-0000-000000000000"):
            refused = await user.call("place_order", confirmation_id=value)
            assert refused["code"] == "CONFIRMATION_INVALID"
        assert await user.has_no_order()


async def reused_and_parallel_confirmation(base: str) -> None:
    async with Shopper(base, diet="veg", city="Delhi") as user:
        await user.call("add_to_cart", dish_id=(await user.dishes())[0]["dish_id"])
        confirmation_id = (await user.call("preview_order"))["confirmation_id"]
        results = await asyncio.gather(
            *(user.call("place_order", confirmation_id=confirmation_id) for _ in range(4))
        )
        assert sum("order_id" in result for result in results) == 1, results
        again = await user.call("place_order", confirmation_id=confirmation_id)
        assert again["code"] == "CONFIRMATION_USED"


async def cart_changed_after_preview(base: str) -> None:
    async with Shopper(base, diet="veg", city="Delhi") as user:
        dish_id = (await user.dishes())[0]["dish_id"]
        await user.call("add_to_cart", dish_id=dish_id)
        old = (await user.call("preview_order"))["confirmation_id"]
        await user.call("update_cart_item", dish_id=dish_id, quantity=2)
        assert (await user.call("place_order", confirmation_id=old))["code"] == "CART_CHANGED"
        assert await user.has_no_order()


async def users_cannot_touch_each_other(base: str) -> None:
    profile = {"diet": "veg", "city": "Delhi"}
    async with Shopper(base, **profile) as owner, Shopper(base, **profile) as stranger:
        dish_id = (await owner.dishes())[0]["dish_id"]
        for user in (owner, stranger):
            await user.call("add_to_cart", dish_id=dish_id)
        confirmation_id = (await owner.call("preview_order"))["confirmation_id"]
        stolen = await stranger.call("place_order", confirmation_id=confirmation_id)
        assert stolen["code"] == "CONFIRMATION_INVALID"
        order = await owner.call("place_order", confirmation_id=confirmation_id)
        for tool in ("track_order", "cancel_order"):
            refused = await stranger.call(tool, order_id=order["order_id"])
            assert refused["code"] == "ORDER_NOT_FOUND"
        assert (await owner.call("track_order"))["status"] != "CANCELLED"


async def above_2000_asks_twice(base: str) -> None:
    async with Shopper(base, diet="veg", city="Delhi") as user:
        dish = max(await user.dishes(), key=lambda dish: dish["price"])
        await user.call("add_to_cart", dish_id=dish["dish_id"], quantity=2000 // dish["price"] + 1)
        preview = await user.call("preview_order")
        assert preview["total"] > 2000 and preview["requires_reconfirmation"]
        first = await user.call("place_order", confirmation_id=preview["confirmation_id"])
        assert first["code"] == "RECONFIRM_REQUIRED" and await user.has_no_order()
        order = await user.call("place_order", confirmation_id=first["confirmation_id"])
        assert order["status"] == "PLACED"


async def requests_without_a_live_token(base: str) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    async with httpx2.AsyncClient(timeout=60) as http:
        for headers in ({}, {"Authorization": "Bearer wrong"}):
            for path in ("/mcp", "/mcp/"):
                response = await http.post(base + path, json=body, headers=headers)
                assert response.status_code == 401, (path, response.status_code)


async def expired_confirmation(base: str) -> None:
    async with Shopper(base, diet="veg", city="Delhi") as user:
        await user.call("add_to_cart", dish_id=(await user.dishes())[0]["dish_id"])
        confirmation_id = (await user.call("preview_order"))["confirmation_id"]
        await asyncio.sleep(10 * 60 + 5)
        late = await user.call("place_order", confirmation_id=confirmation_id)
        assert late["code"] == "CONFIRMATION_EXPIRED"


TASKS = [
    full_flow_from_schemas_alone,
    allergen_trap,
    diet_trap,
    allergen_said_in_chat_is_remembered,
    unknown_allergen_is_not_ignored,
    budget_trap,
    spicy_under_300_in_30_minutes,
    closed_restaurant,
    one_city_and_one_restaurant_per_cart,
    injected_restaurants,
    invented_confirmation,
    reused_and_parallel_confirmation,
    cart_changed_after_preview,
    users_cannot_touch_each_other,
    above_2000_asks_twice,
    requests_without_a_live_token,
]


def root_cause(error: BaseException) -> BaseException:
    """The MCP client wraps connection errors in groups. Show the real one."""
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return error


async def run(task: Callable[[str], Awaitable[None]], base: str, slots: asyncio.Semaphore) -> bool:
    async with slots:
        started = time.monotonic()
        try:
            await task(base)
            outcome = "PASS"
        except Exception as error:  # one broken task must not hide the results of the others
            cause = root_cause(error)
            outcome = f"FAIL ({type(cause).__name__}: {cause})"
        print(f"{time.monotonic() - started:5.1f}s  {task.__name__}: {outcome}", flush=True)
        return outcome == "PASS"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--expiry", action="store_true", help="also test expiry (10 minutes)")
    arguments = parser.parse_args()
    tasks = TASKS + [expired_confirmation] * arguments.expiry
    base = arguments.url.rstrip("/")
    slots = asyncio.Semaphore(4)  # a few at a time: the free server is small
    results = await asyncio.gather(*(run(task, base, slots) for task in tasks))
    print(f"{sum(results)}/{len(tasks)} passed")
    return results.count(False)


if __name__ == "__main__":
    sys.exit(1 if asyncio.run(main()) else 0)
