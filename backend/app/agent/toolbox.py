"""The agent's hands: every call goes through a real MCP client to /mcp with the user's token."""

import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from langgraph.config import get_stream_writer
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.agent.asking import ASK_TOOL, says_nothing_usable
from app.config import settings
from app.services.food_rules import strictest_diet
from app.vocabulary import DIETS_BY_STRICTNESS, normalise_diet

# The model may prepare an order but never place one. See gate.py.
NEVER_FOR_THE_MODEL = {"place_order"}
CART_CHANGES = {"add_to_cart", "update_cart_item", "clear_cart"}
RETURNS_CART = CART_CHANGES | {"view_cart", "preview_order"}


class Toolbox:
    """Runs tools for one turn and remembers what they did."""

    def __init__(self, client: Client, tools: list):
        self._client = client
        self._properties = {tool.name: tool.input_schema["properties"] for tool in tools}
        self._specs = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            }
            for tool in tools
            if tool.name not in NEVER_FOR_THE_MODEL
        ] + [ASK_TOOL]
        self.trace: list[dict] = []
        self.cart: dict = {}
        self.cart_changed = False
        self.preview: dict | None = None
        self.order: dict | None = None  # the last one a tool returned in this turn
        self._said_allergens: set[str] = set()
        self._said_diet: str | None = None
        self.unsaved_limits = False  # heard in this turn, but no tool call has saved them yet
        self._similar: dict[str, set[str]] = {}  # a name that does not exist: ids of close ones
        self._restaurant_of: dict[str, str] = {}
        self._name_of: dict[str, str] = {}
        self._unavailable: set[str] = set()  # food that exists, but not here for this user
        self._found_by: dict[str, set[str]] = {}  # dish: the queries that found it

    def for_model(self) -> list[dict]:
        """preview_order is offered only for a cart from an earlier turn. A cart that changes in
        this turn is previewed by the graph, which saves a slow model call."""
        if self.cart.get("items") and not self.cart_changed:
            return self._specs
        return [spec for spec in self._specs if spec["function"]["name"] != "preview_order"]

    async def call(self, name: str, arguments: dict[str, Any]) -> dict:
        """The tool's data, or {"error": {...}} when the server refused."""
        limits_were_unsaved = self.unsaved_limits
        self._pass_limits_on(name, arguments)
        started = time.monotonic()
        result = await self._client.call_tool(name, arguments)
        data = result.structured_content or {
            "error": {"code": "TOOL_FAILED", "message": "The tool failed.", "next_step": "Stop."}
        }
        if not result.is_error:
            self._remember(name, data)
            self._remember_places(name, arguments, data)
        if data.get("error", {}).get("code") == "INVALID_INPUT":
            self.unsaved_limits = limits_were_unsaved
        step = {
            "tool": name,
            "arguments": arguments,
            "ok": not result.is_error,
            "result": compact(name, data),
            "ms": round((time.monotonic() - started) * 1000),
        }
        self.trace.append(step)
        get_stream_writer()({"type": "tool", **step})
        return data

    def hear_limits(self, arguments: dict[str, Any]) -> None:
        """Remember the allergens and diet in anything the model calls, even in a question or in
        an add that code refuses. The next tool call saves them on the server."""
        allergens = arguments.get("extra_allergens") or []
        allergens = allergens if isinstance(allergens, list) else [allergens]
        diet = normalise_diet(arguments.get("stricter_diet") or arguments.get("diet"))
        self._said_allergens.update(str(allergen) for allergen in allergens)
        if diet in DIETS_BY_STRICTNESS:
            self._said_diet = strictest_diet(self._said_diet, diet)
        self.unsaved_limits |= bool(allergens or diet in DIETS_BY_STRICTNESS)

    def _pass_limits_on(self, name: str, arguments: dict[str, Any]) -> None:
        if "extra_allergens" not in self._properties.get(name, {}):
            return
        if self._said_allergens:
            arguments["extra_allergens"] = sorted(self._said_allergens)
        if self._said_diet:
            arguments["diet" if name == "search_restaurants" else "stricter_diet"] = self._said_diet
        self.unsaved_limits = False

    def _remember_places(self, name: str, arguments: dict, data: dict) -> None:
        if name == "get_menu":
            place_id = data["restaurant"]["restaurant_id"]
            self._restaurant_of |= {dish["dish_id"]: place_id for dish in data["dishes"]}
            self._name_of |= {dish["dish_id"]: dish["name"].lower() for dish in data["dishes"]}
        if name == "search_restaurants":
            query = (arguments.get("query") or "").lower()
            for place in data["restaurants"]:
                for dish in place["dishes"]:
                    self._restaurant_of[dish["dish_id"]] = place["restaurant_id"]
                    self._name_of[dish["dish_id"]] = dish["name"].lower()
                    self._found_by.setdefault(dish["dish_id"], set()).add(query)
            # "food" is part of a cuisine name, but nobody names a dish that way.
            if data["unavailable_here"] and not says_nothing_usable(query):
                self._unavailable.add(query)
            if data["similar_names"]:
                close = {place["restaurant_id"] for place in data["similar_names"]}
                self._similar[query] = close

    def is_substitute(self, dish_id: str, message: str) -> bool:
        """True if the user named a restaurant that does not exist and this dish is from one with
        a similar name, or named a dish they cannot have here and this is another one. The user
        must agree to that first, in a later message."""
        message = message.lower()
        place = self._restaurant_of.get(dish_id)
        if any(name in message and place in close for name, close in self._similar.items()):
            return True
        missing = [query for query in self._unavailable if query in message]
        name = self._name_of.get(dish_id, "")
        if not missing or any(all(word in name for word in q.split()) for q in missing):
            return False
        # What else did they name? Without "egg fried rice", "fried rice" is no longer in there.
        for query in sorted(missing, key=len, reverse=True):
            message = message.replace(query, " ")
        return not any(query and query in message for query in self._found_by.get(dish_id, ()))

    def _remember(self, name: str, data: dict) -> None:
        if name in RETURNS_CART:
            self.cart = data
            get_stream_writer()({"type": "cart", "cart": data})
        if name in CART_CHANGES:
            self.cart_changed = True
            self.preview = None  # it no longer matches the cart
        if name == "preview_order":
            self.preview = data
        if name == "place_order":
            self.cart = {}
            get_stream_writer()({"type": "cart", "cart": None})
        if name in ("place_order", "track_order", "cancel_order"):
            self.order = data
            get_stream_writer()({"type": "order", "order": data})


@asynccontextmanager
async def open_toolbox(token: str) -> AsyncIterator[Toolbox]:
    headers = {"Authorization": f"Bearer {token}"}
    url = f"http://127.0.0.1:{settings.port}/mcp"
    async with httpx2.AsyncClient(headers=headers, timeout=20) as http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            yield Toolbox(client, (await client.list_tools()).tools)


def dish_line(dish: dict) -> str:
    allergens = ",".join(dish["allergens"]) or "none"
    line = (
        f"{dish['dish_id']} {dish['name']} ₹{dish['price']} spice {dish['spice_level']}/5 "
        f"{dish['veg_type']}{' jain' if dish['jain_friendly'] else ''} "
        f"rated {dish['rating']} eta {dish['eta_minutes']} min allergens: {allergens}"
    )
    return line + (f" BLOCKED: {dish['blocked_reason']}" if dish.get("blocked_reason") else "")


def compact(name: str, data: dict) -> str:
    """The same facts in far fewer tokens. This is what the model reads."""
    if "error" in data:
        return json.dumps(data, ensure_ascii=False)
    if name == "search_restaurants":
        lines = []
        for place in data["restaurants"]:
            state = "open" if place["is_open"] else "CLOSED"
            lines.append(f"{place['restaurant_id']} {place['name']} ({place['cuisine']}, {state})")
            lines += [f"  {dish_line(dish)}" for dish in place["dishes"]]
        facts = {
            key: data[key]
            for key in ("max_price", "total_restaurants", "hidden_dishes", "similar_names",
                        "unverified_allergens", "cuisines_in_city")
            if data[key]
        }  # fmt: skip
        return "\n".join([*lines, json.dumps(facts, ensure_ascii=False)])
    if name == "get_menu":
        place = data["restaurant"]
        state = "open" if place["is_open"] else "CLOSED"
        title = f"{place['restaurant_id']} {place['name']} ({place['cuisine']}, {state})"
        return "\n".join([title, *(f"  {dish_line(dish)}" for dish in data["dishes"])])
    if name in RETURNS_CART:
        items = [
            f"{item['quantity']} x {item['dish_id']} {item['name']} at ₹{item['unit_price']}"
            for item in data["items"]
        ]
        limits = [f"no {allergen}" for allergen in data["extra_allergens"]]
        limits += [data["stricter_diet"]] if data["stricter_diet"] else []
        said = f" Limits said in chat, still in force: {', '.join(limits)}." if limits else ""
        if not items:
            return f"The cart is empty.{said}"
        return (
            f"{'; '.join(items)}. From {data['restaurant']['name']}. Total ₹{data['total']}, "
            f"eta {data['eta_minutes']} min. {' '.join(data['warnings'])}"
        ).strip() + said
    items = ", ".join(f"{item['quantity']} x {item['name']}" for item in data["items"])
    return (
        f"Order {data['order_id']}: {data['status']}, {items} from {data['restaurant_name']}, "
        f"₹{data['total']}, eta {data['eta_minutes']} min, can_cancel={data['can_cancel']}"
    )
