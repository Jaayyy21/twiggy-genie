"""Facts about the dataset that the design relies on. If the data changes, these fail first."""

from collections import Counter

import pytest

CLOSED = {"R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"}
INJECTED = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


@pytest.fixture(scope="module")
def restaurants(dataset):
    return {r["id"]: r for r in dataset["restaurants"]}


def cities_serving(restaurants, cuisine):
    return {r["city"] for r in restaurants.values() if r["cuisine"] == cuisine}


def test_sizes_and_ids(dataset, restaurants):
    assert [r["id"] for r in dataset["restaurants"]] == [f"R{n:03}" for n in range(1, 121)]
    assert [d["id"] for d in dataset["dishes"]] == [f"D{n:04}" for n in range(1, 3001)]
    assert len(dataset["intents"]) == 40
    assert set(Counter(r["city"] for r in restaurants.values()).values()) == {20}
    assert set(Counter(d["restaurant_id"] for d in dataset["dishes"]).values()) == {25}


def test_closed_and_injected_restaurants(restaurants):
    assert {i for i, r in restaurants.items() if not r["is_open"]} == CLOSED
    unusual = {
        i
        for i, r in restaurants.items()
        if r["description"] != f"{r['cuisine']} favourites in {r['city']}, cooked fresh."
    }
    assert unusual == INJECTED


def test_twelve_restaurants_close_after_midnight(restaurants):
    hours = Counter(r["open_hours"] for r in restaurants.values())
    assert hours == {"10:00-23:00": 108, "18:00-02:00": 12}


def test_spice_starts_at_zero_and_fish_has_no_allergen_tag(dataset):
    assert {d["spice_level"] for d in dataset["dishes"]} == {0, 1, 2, 3, 4, 5}
    fish = [d for d in dataset["dishes"] if "fish" in d["name"].lower()]
    assert fish and all(d["allergens"] == [] for d in fish)


def test_dish_names_repeat_within_a_restaurant(dataset):
    names = Counter((d["restaurant_id"], d["name"]) for d in dataset["dishes"])
    assert sum(count > 1 for count in names.values()) == 739


def test_cuisines_missing_from_some_cities(dataset, restaurants):
    assert cities_serving(restaurants, "Biryani") == {"Mumbai", "Hyderabad", "Chennai"}
    assert cities_serving(restaurants, "Desserts") == {"Bengaluru", "Delhi", "Pune"}
    assert "Hyderabad" not in cities_serving(restaurants, "Chinese")
    chinese = [
        d for d in dataset["dishes"] if restaurants[d["restaurant_id"]]["cuisine"] == "Chinese"
    ]
    assert all("soy" in d["allergens"] for d in chinese)
    assert "Spice House 7" not in {r["name"] for r in restaurants.values()}
    assert restaurants["R007"]["name"] == "Dosa Junction 7"
    assert restaurants["R007"]["cuisine"] == "Desserts"
