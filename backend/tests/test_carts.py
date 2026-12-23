import asyncio

import pytest


@pytest.fixture
def pick(dataset):
    """Find a dish in the dataset that fits, so that tests do not depend on magic ids."""
    restaurants = {r["id"]: r for r in dataset["restaurants"]}

    def choose(city="Bengaluru", is_open=True, not_from=None, **fields) -> dict:
        return next(
            dish
            for dish in dataset["dishes"]
            if restaurants[dish["restaurant_id"]]["city"] == city
            and restaurants[dish["restaurant_id"]]["is_open"] is is_open
            and dish["restaurant_id"] != not_from
            and all(dish[key] == value for key, value in fields.items())
        )

    return choose


async def add(client, headers, dish_id, **body):
    return await client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, **body})


def error_code(response):
    return response.json()["error"]["code"]


async def test_add_change_and_remove(client, login_as, pick, dataset):
    headers = await login_as(budget=100)
    first = pick()
    second = next(
        d for d in dataset["dishes"]
        if d["restaurant_id"] == first["restaurant_id"] and d["id"] != first["id"]
    )  # fmt: skip
    await add(client, headers, first["id"], quantity=2)
    await add(client, headers, first["id"])
    cart = (await add(client, headers, second["id"])).json()
    assert [item["quantity"] for item in cart["items"]] == [3, 1]
    assert cart["total"] == 3 * first["price"] + second["price"]
    assert cart["over_budget_by"] == cart["total"] - 100
    slowest = max(first["prep_minutes"], second["prep_minutes"])
    assert cart["eta_minutes"] == slowest + cart["restaurant"]["travel_minutes"]

    url = f"/api/cart/items/{first['id']}"
    changed = (await client.put(url, headers=headers, json={"quantity": 2})).json()
    assert changed["items"][0]["quantity"] == 2  # set to two, not two more
    assert changed["version"] > cart["version"]
    removed = (await client.put(url, headers=headers, json={"quantity": 0})).json()
    assert [item["dish_id"] for item in removed["items"]] == [second["id"]]
    cleared = (await client.delete("/api/cart", headers=headers)).json()
    assert cleared["items"] == [] and cleared["restaurant"] is None and cleared["total"] == 0


async def test_one_restaurant_per_cart(client, login_as, pick):
    headers = await login_as()
    first = pick()
    other = pick(not_from=first["restaurant_id"])
    await add(client, headers, first["id"])
    conflict = await add(client, headers, other["id"])
    assert error_code(conflict) == "CART_CONFLICT"
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert [item["dish_id"] for item in cart["items"]] == [first["id"]]  # unchanged
    replaced = (await add(client, headers, other["id"], replace_cart=True)).json()
    assert [item["dish_id"] for item in replaced["items"]] == [other["id"]]


async def test_removing_the_last_dish_frees_the_cart(client, login_as, pick):
    headers = await login_as()
    first = pick()
    await add(client, headers, first["id"])
    await client.put(f"/api/cart/items/{first['id']}", headers=headers, json={"quantity": 0})
    other = pick(not_from=first["restaurant_id"])
    assert (await add(client, headers, other["id"])).status_code == 200


async def test_rejected_replacement_keeps_the_old_cart(client, login_as, pick):
    headers = await login_as()
    first = pick()
    await add(client, headers, first["id"])
    closed = pick(is_open=False)
    response = await add(client, headers, closed["id"], replace_cart=True)
    assert error_code(response) == "RESTAURANT_CLOSED"
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert [item["dish_id"] for item in cart["items"]] == [first["id"]]


async def test_restaurant_rules(client, login_as, pick):
    headers = await login_as()
    assert error_code(await add(client, headers, pick(is_open=False)["id"])) == "RESTAURANT_CLOSED"
    assert error_code(await add(client, headers, pick(city="Pune")["id"])) == "OUT_OF_CITY"
    assert error_code(await add(client, headers, "D9999")) == "DISH_NOT_FOUND"


async def test_food_rules(client, login_as, pick, dataset):
    peanut = next(d for d in dataset["dishes"] if "peanut" in d["allergens"])
    city = next(r["city"] for r in dataset["restaurants"] if r["id"] == peanut["restaurant_id"])
    allergic = await login_as(city=city, allergens=["peanut"])
    assert error_code(await add(client, allergic, peanut["id"])) == "ALLERGEN_BLOCKED"
    veg = await login_as("veg")
    assert error_code(await add(client, veg, pick(veg_type="nonveg")["id"])) == "DIET_BLOCKED"
    unknown = await login_as(allergens=["mustard"])
    assert error_code(await add(client, unknown, pick()["id"])) == "ALLERGEN_UNVERIFIED"


async def test_profile_change_after_adding_is_shown_and_blocks_more(client, login_as, pick):
    headers = await login_as()
    dish = pick(veg_type="nonveg")
    await add(client, headers, dish["id"])
    await client.patch("/api/profile", headers=headers, json={"diet": "veg"})
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["items"][0]["allowed"] is False
    url = f"/api/cart/items/{dish['id']}"
    more = await client.put(url, headers=headers, json={"quantity": 2})
    assert error_code(more) == "DIET_BLOCKED"
    assert (await client.put(url, headers=headers, json={"quantity": 0})).status_code == 200


@pytest.mark.parametrize("quantity", [0, -1, 21])
async def test_quantity_limits(client, login_as, pick, quantity):
    response = await add(client, await login_as(), pick()["id"], quantity=quantity)
    assert error_code(response) == "INVALID_QUANTITY"


async def test_quantity_limit_counts_what_is_already_there(client, login_as, pick):
    headers = await login_as()
    await add(client, headers, pick()["id"], quantity=20)
    assert error_code(await add(client, headers, pick()["id"])) == "INVALID_QUANTITY"


async def test_carts_belong_to_one_user(client, login_as, pick):
    owner, stranger = await login_as(), await login_as()
    await add(client, owner, pick()["id"])
    assert (await client.get("/api/cart", headers=stranger)).json()["items"] == []


async def test_simultaneous_adds_are_all_counted(client, login_as, pick):
    headers = await login_as()
    responses = await asyncio.gather(*(add(client, headers, pick()["id"]) for _ in range(5)))
    assert [r.status_code for r in responses] == [200] * 5
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["items"][0]["quantity"] == 5
