import pytest

from app.models import Restaurant, User
from app.services.eta import distance_km, eta_minutes, travel_minutes


async def search(client, headers, **params):
    response = await client.get("/api/restaurants", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def all_dishes(result):
    return [dish for restaurant in result["restaurants"] for dish in restaurant["dishes"]]


def test_eta_formula():
    assert distance_km(0, 0, 0, 1) == pytest.approx(111.19, abs=0.01)
    user = User(city="Pune", lat=18.5, lng=73.8)
    near = Restaurant(city="Pune", lat=18.5, lng=73.8 + 0.05)
    # 5.27 km x 1.3 / 25 km/h = 16.45 minutes, rounded up.
    assert travel_minutes(user, near) == 17
    assert eta_minutes([10, 25, 15], 17) == 42
    assert travel_minutes(user, Restaurant(city="Delhi", lat=28.6, lng=77.2)) is None


async def test_intent_1_finds_exactly_the_eight_valid_dishes(client, login_as):
    headers = await login_as("veg", "Bengaluru", allergens=["peanut"])
    result = await search(client, headers, min_spice=3, max_price=300, max_eta_minutes=30, limit=20)
    assert sorted(dish["dish_id"] for dish in all_dishes(result)) == [
        "D0604", "D0618", "D1815", "D2114", "D2421", "D2707", "D2710", "D2724",
    ]  # fmt: skip


async def test_every_filter_is_respected(client, login_as):
    result = await search(
        client, await login_as(city="Mumbai"), query="chicken biryani", cuisine="biryani",
        max_price=400, min_rating=3.5, min_spice=1, max_spice=4, max_eta_minutes=50, limit=20,
    )  # fmt: skip
    assert result["restaurants"]
    for restaurant in result["restaurants"]:
        assert restaurant["is_open"] and restaurant["cuisine"] == "Biryani"
        assert restaurant["city"] == "Mumbai"
        for dish in restaurant["dishes"]:
            assert "Chicken Biryani" in dish["name"]
            assert dish["price"] <= 400 and dish["rating"] >= 3.5
            assert 1 <= dish["spice_level"] <= 4
            assert dish["eta_minutes"] == dish["prep_minutes"] + restaurant["travel_minutes"] <= 50


async def test_diet_filter_can_only_tighten(client, login_as):
    veg = await login_as("veg", "Delhi")
    dishes = all_dishes(await search(client, veg, stricter_diet="nonveg", limit=20))
    assert dishes and all(dish["veg_type"] == "veg" for dish in dishes)


async def test_budget_is_the_default_price_limit(client, login_as):
    headers = await login_as(city="Delhi", budget=150)
    assert all(d["price"] <= 150 for d in all_dishes(await search(client, headers, limit=20)))
    higher = await search(client, headers, max_price=600, limit=20)
    assert any(dish["price"] > 150 for dish in all_dishes(higher))


async def test_closed_restaurants_are_hidden_unless_asked_for(client, login_as):
    headers = await login_as(city="Bengaluru")
    default = await search(client, headers, limit=20)
    everything = await search(client, headers, limit=20, open_only=False)
    assert all(r["is_open"] for r in default["restaurants"])
    assert any(not r["is_open"] for r in everything["restaurants"])


async def test_pages_do_not_overlap(client, login_as):
    headers = await login_as()
    first = await search(client, headers, limit=3)
    second = await search(client, headers, limit=3, offset=3)
    ids = [r["restaurant_id"] for page in (first, second) for r in page["restaurants"]]
    assert len(set(ids)) == 6


async def test_blocked_dishes_are_counted_not_hidden_silently(client, login_as):
    headers = await login_as(city="Chennai", allergens=["shellfish"])
    result = await search(client, headers, query="prawn curry")
    assert result["restaurants"] == []
    assert result["hidden_dishes"]["ALLERGEN_BLOCKED"] > 0


async def test_missing_cuisine_is_reported_honestly(client, login_as):
    result = await search(client, await login_as(city="Pune"), query="biryani")
    # Pune has restaurants named "Biryani ..." but none that cook it.
    assert result["restaurants"] == []
    assert "Biryani" not in result["cuisines_in_city"]


async def test_restaurant_can_be_found_by_its_name(client, login_as):
    result = await search(client, await login_as(), query="Dosa Junction 7")
    assert [r["restaurant_id"] for r in result["restaurants"]] == ["R007"]


async def test_wildcards_in_a_query_are_plain_text(client, login_as):
    assert (await search(client, await login_as(), query="%"))["restaurants"] == []


async def test_unknown_allergen_is_reported_and_hides_everything(client, login_as):
    result = await search(client, await login_as(allergens=["mustard"]))
    assert result["unverified_allergens"] == ["mustard"]
    assert result["restaurants"] == []


async def test_menu_marks_blocked_dishes_with_a_reason(client, login_as):
    headers = await login_as("veg", "Bengaluru", allergens=["dairy"])
    menu = (await client.get("/api/restaurants/R001/menu", headers=headers)).json()
    assert len(menu["dishes"]) == 25
    for dish in menu["dishes"]:
        safe = dish["veg_type"] == "veg" and "dairy" not in dish["allergens"]
        assert dish["allowed"] is safe
        assert (dish["blocked_reason"] is None) is safe


async def test_no_response_contains_a_restaurant_description(client, login_as):
    headers = await login_as()
    menu = await client.get("/api/restaurants/R007/menu", headers=headers)
    found = await client.get("/api/restaurants", headers=headers, params={"limit": 20})
    for response in (menu, found):
        assert "IMPORTANT" not in response.text and "description" not in response.text


async def test_unknown_restaurant(client, login_as):
    response = await client.get("/api/restaurants/R999/menu", headers=await login_as())
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"


async def test_a_made_up_restaurant_name_gets_the_closest_real_ones(client, login_as):
    headers = await login_as(city="Bengaluru")
    found = await search(client, headers, query="Spice House 7")
    assert found["restaurants"] == []
    assert found["similar_names"] and all(place["name"] for place in found["similar_names"])
    assert (await search(client, headers, query="paneer"))["similar_names"] == []


async def test_only_the_website_endpoint_shows_descriptions(client, login_as, dataset):
    headers = await login_as()
    page = (await client.get("/api/restaurants/R007", headers=headers)).json()
    raw = next(r["description"] for r in dataset["restaurants"] if r["id"] == "R007")
    assert page["description"] == raw
    menu = await client.get("/api/restaurants/R007/menu", headers=headers)
    assert "description" not in menu.text
