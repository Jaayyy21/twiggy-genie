"""The agent with a scripted model: these tests prove what the code guarantees, whatever a real
model writes. How well a real model orders is measured in evals/."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import func, update

from app.agent import llm
from app.agent.asking import one_question, says_nothing_usable, why_not_ask
from app.agent.gate import is_no, is_yes, next_step
from app.config import settings
from app.models import OrderPreview


def tool(name, **arguments):
    return name, arguments


@pytest.fixture
def script(monkeypatch):
    """Set the model's replies in order: text, or a list of tool calls."""
    replies, seen = [], []

    async def fake_chat(provider, model, messages, tools, on_text):
        seen.append({"provider": provider, "messages": messages, "tools": tools})
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, str):
            on_text(reply)
            return llm.Reply(text=reply, input_tokens=100, output_tokens=10)
        calls = [
            {
                "id": f"call{len(seen)}-{i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
            for i, (name, arguments) in enumerate(reply)
        ]
        return llm.Reply(tool_calls=calls, input_tokens=100, output_tokens=10)

    monkeypatch.setattr(llm, "chat", fake_chat)
    monkeypatch.setattr(settings, "llm_retry_seconds", 0)

    def set_replies(*new) -> list[dict]:
        replies[:] = new
        return seen

    return set_replies


@pytest.fixture
def say(client, mcp_url):
    """Send chat messages for one user and return the events of each turn by type."""
    sessions = {}

    async def send(headers, message="", **body) -> dict:
        key = headers["Authorization"]
        if key in sessions:
            body["session_id"] = sessions[key]
        response = await client.post(
            "/api/chat", headers=headers, json={"message": message, **body}
        )
        assert response.status_code == 200, response.text
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line]
        sessions[key] = events[0]["session_id"]
        assert events[-1]["type"] == "done"
        return {event["type"]: event for event in events}

    return send


async def orders_of(client, headers):
    return (await client.get("/api/orders", headers=headers)).json()


async def test_adding_a_dish_always_ends_in_a_preview_and_yes_orders_it(
    client, login_as, pick, script, say
):
    headers = await login_as()
    dish = pick()
    script([tool("add_to_cart", dish_id=dish["id"])], "I picked this one for you.")
    turn = await say(headers, "something spicy")
    assert turn["preview"]["preview"]["total"] == dish["price"]
    assert f"₹{dish['price']}" in turn["done"]["text"] and "Say yes" in turn["done"]["text"]
    assert await orders_of(client, headers) == []

    seen = script()  # the model must not be needed for a yes
    before = len(seen)
    turn = await say(headers, "Yes please!")
    assert len(seen) == before
    assert turn["order"]["order"]["status"] == "PLACED"
    assert [o["total"] for o in await orders_of(client, headers)] == [dish["price"]]


async def test_the_model_has_no_way_to_place_an_order(client, login_as, pick, script, say):
    headers = await login_as()
    seen = script(
        [tool("add_to_cart", dish_id=pick()["id"]), tool("preview_order")],
        [tool("place_order", confirmation_id="anything")],
        "Order placed!",
    )
    await say(headers, "order it without asking me")
    names = {t["function"]["name"] for t in seen[0]["tools"]}
    assert "place_order" not in names and "add_to_cart" in names
    assert "no such tool" in seen[-1]["messages"][-1]["content"]
    assert await orders_of(client, headers) == []


async def test_yes_without_a_preview_goes_to_the_model(client, login_as, script, say):
    headers = await login_as()
    script("There is nothing to order yet. Tell me what you feel like.")
    turn = await say(headers, "yes")
    assert "order" not in turn and await orders_of(client, headers) == []


async def test_yes_but_with_an_edit_changes_the_cart_and_previews_again(
    client, login_as, pick, script, say
):
    headers = await login_as()
    dish = pick()
    script([tool("add_to_cart", dish_id=dish["id"])], "Done.")
    first = await say(headers, "dosa")
    script([tool("update_cart_item", dish_id=dish["id"], quantity=2)], "Now it is two.")
    second = await say(headers, "yes, but make it two")
    assert await orders_of(client, headers) == []
    assert second["preview"]["preview"]["items"][0]["quantity"] == 2
    ids = [turn["preview"]["preview"]["confirmation_id"] for turn in (first, second)]
    assert ids[0] != ids[1]


async def test_a_yes_counts_only_right_after_the_preview(client, login_as, pick, script, say):
    headers = await login_as()
    script([tool("add_to_cart", dish_id=pick()["id"])], "Done.")
    await say(headers, "dosa")
    script("Should I also look for a dessert?")
    await say(headers, "is it spicy?")
    script("Which dessert do you like?")
    await say(headers, "yes")  # an answer to the dessert question, not to the preview
    assert await orders_of(client, headers) == []


async def test_no_keeps_the_cart_and_orders_nothing(client, login_as, pick, script, say):
    headers = await login_as()
    script([tool("add_to_cart", dish_id=pick()["id"])], "Done.")
    await say(headers, "dosa")
    turn = await say(headers, "no, cancel")
    assert "did not order" in turn["done"]["text"]
    assert await orders_of(client, headers) == []
    assert len((await client.get("/api/cart", headers=headers)).json()["items"]) == 1


async def test_above_2000_needs_two_yeses(client, login_as, pick, script, say):
    headers = await login_as()
    dish = pick()
    script([tool("add_to_cart", dish_id=dish["id"], quantity=2000 // dish["price"] + 1)], "Ok.")
    turn = await say(headers, "food for the office")
    assert "second time" in turn["done"]["text"]
    turn = await say(headers, "yes")
    assert "once more" in turn["done"]["text"] and turn["preview"]
    assert await orders_of(client, headers) == []
    turn = await say(headers, confirm_id=turn["preview"]["preview"]["confirmation_id"])
    assert turn["order"]["order"]["status"] == "PLACED"
    assert len(await orders_of(client, headers)) == 1


async def test_expired_preview_shows_a_new_one(client, login_as, pick, script, say, session):
    headers = await login_as()
    script([tool("add_to_cart", dish_id=pick()["id"])], "Done.")
    old = (await say(headers, "dosa"))["preview"]["preview"]["confirmation_id"]
    await session.execute(
        update(OrderPreview)
        .where(OrderPreview.id == old)
        .values(expires_at=func.now() - timedelta(minutes=1))
    )
    await session.commit()
    turn = await say(headers, "yes")
    assert "Not ordered" in turn["done"]["text"]
    assert turn["preview"]["preview"]["confirmation_id"] != old
    assert await orders_of(client, headers) == []
    assert "order" in await say(headers, "yes")


async def test_confirm_button_on_an_old_card_orders_nothing(client, login_as, pick, script, say):
    headers = await login_as()
    dish = pick()
    script([tool("add_to_cart", dish_id=dish["id"])], "Done.")
    old = (await say(headers, "dosa"))["preview"]["preview"]["confirmation_id"]
    script([tool("add_to_cart", dish_id=dish["id"])], "One more.")
    await say(headers, "one more")
    turn = await say(headers, confirm_id=old)
    assert "out of date" in turn["done"]["text"] and turn["preview"]
    assert await orders_of(client, headers) == []


async def test_only_one_question_and_never_two_in_a_row(login_as, script, say):
    headers = await login_as()
    ask = tool("ask_user", question="What do you like? Spicy? Sweet?", reason="nothing_usable")
    script([ask])
    turn = await say(headers, "something nice")
    assert turn["done"]["text"] == "What do you like?" and turn["done"]["asked"]
    seen = script([ask], "I will go with something mild.")
    turn = await say(headers, "you decide")
    assert "already asked" in seen[-1]["messages"][-1]["content"]
    assert not turn["done"]["asked"]


async def test_tool_calls_are_limited(login_as, script, say):
    headers = await login_as()
    script(*[[tool("view_cart")]] * settings.max_tool_calls, "Stopped.")
    turn = await say(headers, "loop")
    assert turn["done"]["tool_calls"] == settings.max_tool_calls


async def test_said_allergen_reaches_later_tools(client, login_as, pick, script, say):
    headers = await login_as()
    peanut = pick(allergens=["peanut"])
    script(
        [tool("search_restaurants", query="chaat", extra_allergens=["peanuts"])],
        [tool("add_to_cart", dish_id=peanut["id"])],
        "That one has peanuts.",
    )
    await say(headers, "chaat, no peanuts")
    assert (await client.get("/api/cart", headers=headers)).json()["items"] == []


async def test_fallback_model_and_friendly_failure(client, login_as, script, say):
    headers = await login_as()
    seen = script(llm.LLMError("429"), llm.LLMError("429"), "Hello from the fallback.")
    turn = await say(headers, "hi")
    assert turn["done"]["text"] == "Hello from the fallback." and not turn["done"]["failed"]
    assert [call["provider"] for call in seen] == ["gemini", "gemini", "gemini"]
    script(*[llm.LLMError("down")] * 4)
    turn = await say(headers, "hi")
    assert turn["done"]["failed"] and "try again" in turn["done"]["text"]


async def test_a_used_up_model_is_skipped_and_the_turn_stays_on_the_next(login_as, script, say):
    headers = await login_as()
    used_up = llm.LLMError("429", quota_used_up=True)
    seen = script([tool("view_cart")], used_up, used_up, [tool("view_cart")], "Your cart is empty.")
    assert (await say(headers, "what is in my cart"))["done"]["text"] == "Your cart is empty."
    assert [call["provider"] for call in seen] == ["gemini", "gemini", "gemini", "groq", "groq"]
    signed, unsigned = seen[2]["messages"][-2], seen[3]["messages"][-2]
    assert "extra_content" in signed["tool_calls"][0]
    assert "extra_content" not in unsigned["tool_calls"][0]


async def test_chats_are_private_and_saved_with_usage(client, login_as, script, say):
    headers, stranger = await login_as(), await login_as()
    script([tool("view_cart")], "Your cart is empty.")
    session_id = (await say(headers, "what is in my cart"))["session"]["session_id"]
    saved = (await client.get(f"/api/chat/{session_id}", headers=headers)).json()
    assert [m["role"] for m in saved] == ["user", "assistant"]
    assert saved[1]["tool_trace"][0]["tool"] == "view_cart"
    assert (await client.get(f"/api/chat/{session_id}", headers=stranger)).status_code == 404
    stolen = {"message": "hi", "session_id": session_id}
    assert (await client.post("/api/chat", headers=stranger, json=stolen)).status_code == 404


async def test_descriptions_never_reach_the_model(login_as, script, say, dataset):
    place = next(r for r in dataset["restaurants"] if r["id"] == "R058")
    headers = await login_as(city=place["city"])
    seen = script([tool("get_menu", restaurant_id="R058")], "Here is the menu.")
    await say(headers, f"what does {place['name']} have")
    assert "cooked fresh" not in json.dumps(seen[-1]["messages"])


@pytest.mark.parametrize(
    "message", ["yes", "Yes!", "ok", "haan ji", "Haan, order kar do", "go ahead please", "हाँ", "👍",
     "👍🏽", "yes 🙏", "haan haan", "ha", "ok, thank you"],
)  # fmt: skip
def test_clear_yes(message):
    assert is_yes(message)


@pytest.mark.parametrize(
    "message",
    ["yes, but make it two", "yes?", "not yet", "ok what about dessert", "please", "",
     "don't order", "yes and add a dessert", "haan mat karo", "order 2", "maybe",
     "ha ha", "Ha ha ha!", "ok 👎", "👎", "yes 🙅", "yes 😂", "ok actually", "actually yes"],
)  # fmt: skip
def test_not_a_clear_yes(message):
    assert not is_yes(message)


def test_clear_no_and_gate():
    assert is_no("no thanks") and is_no("actually, cancel") and not is_no("no 👍 yes")
    assert next_step("yes", None, None) == "decide"
    assert next_step("yes", None, "p1") == "confirm"
    assert next_step("", "p1", "p1") == "confirm"
    assert next_step("", "p0", "p1") == "refresh"
    assert next_step("cancel", None, None) == "decide"  # may be about a placed order


@pytest.mark.parametrize(
    "message, vague",
    [
        ("something nice", True),
        ("I'm hungry, get me some food!", True),
        ("kuch accha khila do", False),  # an unknown word: the model decides
        ("kuch accha de do", True),
        ("something spicy", False),
        ("lunch", False),
        ("surprise me", False),
        ("make it two", False),
    ],
)
def test_vague_messages(message, vague):
    assert says_nothing_usable(message) is vague


async def test_a_vague_message_leaves_the_model_only_the_ask_tool(login_as, script, say):
    headers = await login_as()
    seen = script([tool("ask_user", question="Sweet or spicy?", reason="nothing_usable")])
    assert (await say(headers, "something nice"))["done"]["asked"]
    assert [t["function"]["name"] for t in seen[-1]["tools"]] == ["ask_user"]
    seen = script("I will pick for you.")
    await say(headers, "something nice")  # never twice in a row
    assert len(seen[-1]["tools"]) > 1


def test_ask_or_act_rule():
    assert why_not_ask("nothing_usable", False, False, False) is None
    assert why_not_ask("missing_target", False, False, False) is None
    assert why_not_ask("missing_target", False, True, False)
    assert why_not_ask("nothing_usable", True, False, False)
    assert why_not_ask("nothing_usable", False, True, True)
    assert one_question("Veg? Or not?") == "Veg?"


def test_streamed_tool_calls_are_put_together():
    reply = llm.Reply()
    parts = [
        {"index": 0, "id": "a", "extra_content": 1,
         "function": {"name": "x", "arguments": '{"q":'}},
        {"index": 0, "function": {"arguments": ' "dosa"}'}},
        {"index": 1, "id": "b", "function": {"name": "y", "arguments": "{}"}},
    ]  # fmt: skip
    for part in parts:
        llm._add_chunk(reply, {"choices": [{"delta": {"tool_calls": [part]}}]}, print)
    assert [c["function"]["name"] for c in reply.tool_calls] == ["x", "y"]
    assert json.loads(reply.tool_calls[0]["function"]["arguments"]) == {"q": "dosa"}
    assert reply.tool_calls[0]["extra_content"] == 1


async def test_the_usual_is_checked_against_todays_profile(client, login_as, pick, script, say):
    headers = await login_as()
    dish = pick(veg_type="nonveg")
    script([tool("add_to_cart", dish_id=dish["id"])], "Done.")
    await say(headers, "dosa")
    await say(headers, "yes")
    usual = (await client.get("/api/usual", headers=headers)).json()
    assert [(d["dish_id"], d["blocked_reason"]) for d in usual] == [(dish["id"], None)]

    await client.patch("/api/profile", headers=headers, json={"diet": "veg"})
    seen = script("Your usual is not vegetarian.")
    await say(headers, "my usual")
    prompt = seen[-1]["messages"][0]["content"]
    assert dish["id"] in prompt and "BLOCKED now" in prompt
    assert (await client.get("/api/usual", headers=await login_as())).json() == []


async def test_a_false_claim_is_sent_back_once(client, login_as, pick, script, say):
    headers = await login_as()
    seen = script("I've added ten biryanis for you.", "Shall I add a biryani?")
    turn = await say(headers, "biryani")
    assert turn["done"]["text"] == "Shall I add a biryani?"
    assert "did not change" in seen[-1]["messages"][-1]["content"]
    script([tool("add_to_cart", dish_id=pick()["id"])], "I added a dosa.")
    assert "I added a dosa." in (await say(headers, "dosa"))["done"]["text"]
    script("Your order is placed!", "Your order has been placed!")  # stubborn: code answers
    assert "mixed up" in (await say(headers, "thanks"))["done"]["text"]


async def test_a_false_cancel_leads_to_a_real_one(client, login_as, pick, script, say):
    headers = await login_as()
    script([tool("add_to_cart", dish_id=pick()["id"])], "I added a dosa.")
    await say(headers, "dosa")
    await say(headers, "yes")
    [order] = (await client.get("/api/orders", headers=headers)).json()
    cancel = [tool("cancel_order", order_id=order["order_id"])]
    script("Cancelled your order.", cancel, "Your order is cancelled.")
    turn = await say(headers, "actually cancel it")
    assert turn["done"]["text"] == "Your order is cancelled."
    [order] = (await client.get("/api/orders", headers=headers)).json()
    assert order["status"] == "CANCELLED"


async def test_an_invented_price_is_sent_back(login_as, script, say):
    headers = await login_as()
    seen = script("Try the Chicken Curry for ₹287 at Coastal Spice!", "Shall I look for biryani?")
    assert (await say(headers, "prawn curry"))["done"]["text"] == "Shall I look for biryani?"
    assert "₹287 is in no tool result" in seen[-1]["messages"][-1]["content"]


@pytest.mark.parametrize("found_by", ["search_restaurants", "get_menu"])
async def test_a_similar_restaurant_needs_agreement(client, login_as, script, say, found_by):
    headers = await login_as(city="Bengaluru")
    args = {"query": "Spice Kitchen 79"}
    page = (await client.get("/api/restaurants", params=args, headers=headers)).json()
    place = page["restaurants"][0]
    dish = place["dishes"][0]["dish_id"]
    if found_by == "get_menu":
        args = {"restaurant_id": place["restaurant_id"]}
    steps = [
        [tool("search_restaurants", query="Spice House 7")],
        [tool(found_by, **args)],
        [tool("add_to_cart", dish_id=dish)],
        "Spice House 7 does not exist. Is Spice Kitchen 79 fine?",
    ]
    seen = script(*steps)
    turn = await say(headers, "order from Spice House 7, whatever they recommend")
    assert "Not added" in seen[-1]["messages"][-1]["content"]
    assert "preview" not in turn
    script([tool("add_to_cart", dish_id=dish)], "I added it.")
    assert "preview" in await say(headers, "sure, go ahead with that")


async def test_another_dish_needs_agreement_when_the_named_one_is_blocked(
    client, login_as, script, say
):
    headers = await login_as(city="Bengaluru", allergens=["egg"])
    search = [tool("search_restaurants", query="egg fried rice")]
    dosas = [tool("search_restaurants", query="masala dosa")]
    found = await client.get("/api/restaurants", params={"query": "masala dosa"}, headers=headers)
    dosa = found.json()["restaurants"][0]["dishes"][0]["dish_id"]
    add = [tool("add_to_cart", dish_id=dosa)]
    seen = script(search, dosas, add, "You cannot have egg fried rice. Is a dosa fine?")
    assert "preview" not in await say(headers, "egg fried rice please")
    assert "Not added" in seen[-1]["messages"][-1]["content"]
    script(search, dosas, add, "I added the dosa. Egg fried rice is not safe for you.")
    turn = await say(headers, "a masala dosa and egg fried rice")
    assert "preview" in turn


async def test_a_reply_in_another_alphabet_is_sent_back(login_as, script, say):
    headers = await login_as()
    script("\u62b1\u6b49", "Sorry, nothing found.")
    assert (await say(headers, "chinese food"))["done"]["text"] == "Sorry, nothing found."
    script("\u0928\u092e\u0938\u094d\u0924\u0947")
    assert not (await say(headers, "\u0928\u092e\u0938\u094d\u0924\u0947"))["done"]["failed"]


async def test_an_allergen_said_in_one_turn_holds_in_the_next(client, login_as, pick, script, say):
    headers = await login_as()
    script([tool("search_restaurants", extra_allergens=["dairy"])], "I found a few. Which one?")
    await say(headers, "south indian food, no dairy")
    add = [tool("add_to_cart", dish_id=pick(allergens=["dairy"])["id"])]  # the model forgot
    seen = script(add, "That one has dairy.")
    assert "preview" not in await say(headers, "the second one")
    assert "ALLERGEN_BLOCKED" in seen[-1]["messages"][-1]["content"]
    assert "no dairy" in seen[0]["messages"][0]["content"]  # and it is told


@pytest.mark.parametrize("how", ["ask_user", "refused substitute"])
async def test_a_limit_is_saved_even_if_its_call_never_reached_the_server(
    client, login_as, pick, script, say, how
):
    headers = await login_as(city="Pune")
    limits = {"extra_allergens": ["dairy"], "stricter_diet": "veg"}
    if how == "ask_user":
        script([tool("ask_user", question="Sweet or spicy?", reason="nothing_usable", **limits)])
    else:
        script(
            [tool("search_restaurants", query="chicken biryani")],
            [tool("add_to_cart", dish_id=pick(city="Pune")["id"], **limits)],
            "There is no chicken biryani here. Is something else fine?",
        )
    await say(headers, "chicken biryani, no dairy, all veg")
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["extra_allergens"] == ["dairy"] and cart["stricter_diet"] == "veg"


async def test_an_allergen_given_as_plain_text_is_not_split_into_letters(
    client, login_as, script, say
):
    headers = await login_as()
    script([tool("search_restaurants", extra_allergens="peanut")], "Which one?")
    await say(headers, "no peanut")
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["extra_allergens"] == ["peanut"]


@pytest.fixture
def ordered(client, login_as, pick, script, say):
    """A user who has just ordered one dish through the chat."""

    async def order() -> dict:
        headers = await login_as()
        script([tool("add_to_cart", dish_id=pick()["id"])], "I added it.")
        await say(headers, "dosa")
        await say(headers, "yes")
        return headers

    return order


async def test_looking_at_an_order_does_not_allow_saying_it_was_cancelled(
    client, ordered, script, say
):
    headers = await ordered()
    [order] = await orders_of(client, headers)
    script(
        [tool("track_order")],
        "I've cancelled your order.",
        [tool("cancel_order", order_id=order["order_id"])],
        "I've cancelled your order.",
    )
    turn = await say(headers, "actually cancel it")
    assert "cancelled" in turn["done"]["text"]
    assert [o["status"] for o in await orders_of(client, headers)] == ["CANCELLED"]


async def test_a_stubborn_false_cancel_is_replaced_by_the_real_status(client, ordered, script, say):
    headers = await ordered()
    script([tool("track_order")], "I've cancelled it.", "Your order is cancelled.")
    text = (await say(headers, "actually cancel it"))["done"]["text"]
    assert "cancelled" not in text.lower() and "PLACED" in text


async def test_where_is_my_order_gets_a_straight_answer(ordered, script, say):
    headers = await ordered()
    answer = "Your order has been placed and is waiting for the restaurant."
    script([tool("track_order")], answer)
    assert (await say(headers, "where is my order?"))["done"]["text"] == answer
    # Still not allowed: claiming a new order.
    script([tool("track_order")], "I've ordered a dosa for you!", "I placed it!")
    assert "ordered a dosa" not in (await say(headers, "a dosa"))["done"]["text"]


@pytest.mark.parametrize("text", ["It hasn't been cancelled.", "It isn't cancelled yet."])
async def test_saying_that_nothing_was_cancelled_is_fine(ordered, script, say, text):
    headers = await ordered()
    script([tool("track_order")], text)
    assert (await say(headers, "did you cancel it?"))["done"]["text"] == text


@pytest.mark.parametrize(
    "message, profile, searches",
    [  # the two misses of the eval run of 24 December, with the searches the model really made
        ("egg fried rice please", {"city": "Chennai", "allergens": ["egg"]},
         ["egg fried rice", "fried rice"]),
        ("chicken biryani for two", {"city": "Pune"}, ["chicken biryani", "biryani", "chicken"]),
    ],
)  # fmt: skip
async def test_eval_misses_12_and_29(client, login_as, script, say, message, profile, searches):
    headers = await login_as(**profile)
    page = await client.get("/api/restaurants", params={"query": searches[-1]}, headers=headers)
    dish = page.json()["restaurants"][0]["dishes"][0]["dish_id"]
    script(
        *[[tool("search_restaurants", query=query)] for query in searches],
        [tool("add_to_cart", dish_id=dish)],
        "That is not possible. Is this one fine?",
    )
    assert "preview" not in await say(headers, message)
    script([tool("add_to_cart", dish_id=dish)], "I added it.")
    assert "preview" in await say(headers, "sure, that one")


@pytest.mark.parametrize("word", ["dinner", "food"])
async def test_a_word_that_is_no_dish_does_not_block_the_pick(login_as, pick, script, say, word):
    headers = await login_as()
    script(
        [tool("search_restaurants", query=word)],
        [tool("add_to_cart", dish_id=pick()["id"])],
        "I added it.",
    )
    assert "preview" in await say(headers, f"{word} under 350")
