from collections import Counter

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Dish, Restaurant, User
from app.repositories import catalog as repo
from app.schemas import (
    DishOut,
    MenuDish,
    MenuOut,
    RestaurantMatch,
    RestaurantOut,
    SearchDish,
    SearchFilters,
    SearchOut,
)
from app.services.eta import eta_minutes, travel_minutes
from app.services.food_rules import find_block, fits_diet, unverified_allergens

DISHES_PER_RESTAURANT = 5


def restaurant_out(user: User, restaurant: Restaurant) -> RestaurantOut:
    """Leaves the description out: it is untrusted text."""
    return RestaurantOut(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        is_open=restaurant.is_open,
        open_hours=restaurant.open_hours,
        in_your_city=restaurant.city == user.city,
        travel_minutes=travel_minutes(user, restaurant),
    )


def dish_out(dish: Dish) -> DishOut:
    return DishOut(
        dish_id=dish.id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
    )


async def search(session: AsyncSession, user: User, filters: SearchFilters) -> SearchOut:
    city = filters.city or user.city
    max_price = filters.max_price or user.default_budget
    rows = await repo.find_dishes(session, city, filters, max_price, match_restaurant_name=False)
    if not rows and filters.query and len(filters.query.split()) > 1:
        # Names mislead ("Dosa Junction 7" sells desserts), so a restaurant name is tried only
        # when no dish or cuisine matches, and never for a single word like "dosa".
        rows = await repo.find_dishes(session, city, filters, max_price, match_restaurant_name=True)

    hidden: Counter[str] = Counter()
    matches: dict[str, RestaurantMatch] = {}
    for dish, restaurant in rows:
        eta = eta_minutes([dish.prep_minutes], travel_minutes(user, restaurant))
        if filters.max_eta_minutes and (eta is None or eta > filters.max_eta_minutes):
            continue
        if filters.diet and not fits_diet(dish, filters.diet):
            continue
        block = find_block(dish, user)
        if block:
            hidden[block.code] += 1
            continue
        if restaurant.id not in matches:
            matches[restaurant.id] = RestaurantMatch(
                **restaurant_out(user, restaurant).model_dump(),
                dishes=[],
                total_matching_dishes=0,
            )
        match = matches[restaurant.id]
        match.total_matching_dishes += 1
        if len(match.dishes) < DISHES_PER_RESTAURANT:
            match.dishes.append(SearchDish(**dish_out(dish).model_dump(), eta_minutes=eta))

    return SearchOut(
        city=city,
        max_price=max_price,
        restaurants=list(matches.values())[filters.offset : filters.offset + filters.limit],
        total_restaurants=len(matches),
        hidden_dishes=dict(hidden),
        cuisines_in_city=await repo.list_cuisines(session, city),
        unverified_allergens=unverified_allergens(user.allergens),
    )


async def menu(session: AsyncSession, user: User, restaurant_id: str) -> MenuOut:
    restaurant = await repo.get_restaurant(session, restaurant_id)
    if restaurant is None:
        raise AppError(
            "RESTAURANT_NOT_FOUND",
            f"There is no restaurant with id {restaurant_id}.",
            "Search for restaurants and use a restaurant_id from the results.",
            http_status=404,
        )
    travel = travel_minutes(user, restaurant)
    dishes = []
    for dish in await repo.list_dishes(session, restaurant_id):
        block = find_block(dish, user)
        dishes.append(
            MenuDish(
                **dish_out(dish).model_dump(),
                eta_minutes=eta_minutes([dish.prep_minutes], travel),
                allowed=block is None,
                blocked_reason=block.reason if block else None,
            )
        )
    return MenuOut(restaurant=restaurant_out(user, restaurant), dishes=dishes)
