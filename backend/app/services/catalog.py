from collections import Counter
from difflib import get_close_matches

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Dish, Restaurant, User
from app.repositories import carts as cart_repo
from app.repositories import catalog as repo
from app.schemas import (
    DishOut,
    FoodExtras,
    MenuDish,
    MenuOut,
    RestaurantMatch,
    RestaurantOut,
    RestaurantPageOut,
    SearchDish,
    SearchFilters,
    SearchOut,
    SimilarRestaurant,
)
from app.services.eta import eta_minutes, travel_minutes
from app.services.food_rules import (
    FoodRules,
    find_block,
    find_place_block,
    rules_for,
    unverified_allergens,
)
from app.services.limits import tighten

DISHES_PER_RESTAURANT = 5


def restaurant_out(user: User, restaurant: Restaurant) -> RestaurantOut:
    """Leaves the description out: it is untrusted text."""
    return RestaurantOut(
        restaurant_id=restaurant.id,
        name=restaurant.safe_name,
        summary=(
            f"{restaurant.cuisine} restaurant in {restaurant.city}, rated {restaurant.rating}, "
            f"{'open' if restaurant.is_open else 'closed'}."
        ),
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
        name=dish.safe_name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
    )


async def similar_names(session: AsyncSession, city: str, name: str) -> list[SimilarRestaurant]:
    """For a restaurant that does not exist: the real ones in this city with the closest names."""
    by_name = {place.safe_name: place for place in await repo.list_restaurants(session, city)}
    return [
        SimilarRestaurant(
            restaurant_id=by_name[match].id, name=match, cuisine=by_name[match].cuisine
        )
        for match in get_close_matches(name, by_name, n=3)
    ]


async def is_unavailable_here(
    session: AsyncSession, city: str, query: str, rules: FoodRules
) -> bool:
    """True if Twiggy sells this food, but nothing in this city that the user may eat, whatever
    the price or other filters. False for words that are no food here, such as "dinner"."""
    rows = await repo.find_dishes(
        session, city, SearchFilters(query=query), max_price=None, match_restaurant_name=False
    )
    if any(find_block(dish, rules) is None for dish, _ in rows):
        return False
    return await repo.is_known_food(session, query)


async def search(session: AsyncSession, user: User, filters: SearchFilters) -> SearchOut:
    await tighten(session, user, filters)
    city = filters.city or user.city
    max_price = filters.max_price or user.default_budget
    cart = await cart_repo.get_active(session, user.id)
    rules = rules_for(user, cart)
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
        block = find_block(dish, rules)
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
        similar_names=(
            await similar_names(session, city, filters.query) if filters.query and not rows else []
        ),
        hidden_dishes=dict(hidden),
        unavailable_here=bool(filters.query and not matches)
        and await is_unavailable_here(session, city, filters.query, rules),
        cuisines_in_city=await repo.list_cuisines(session, city),
        unverified_allergens=unverified_allergens(rules.allergens),
    )


async def get_restaurant(session: AsyncSession, restaurant_id: str) -> Restaurant:
    restaurant = await repo.get_restaurant(session, restaurant_id)
    if restaurant is None:
        raise AppError(
            "RESTAURANT_NOT_FOUND",
            f"There is no restaurant with id {restaurant_id}.",
            "Search for restaurants and use a restaurant_id from the results.",
            http_status=404,
        )
    return restaurant


async def restaurant_page(
    session: AsyncSession, user: User, restaurant_id: str
) -> RestaurantPageOut:
    restaurant = await get_restaurant(session, restaurant_id)
    return RestaurantPageOut(
        **restaurant_out(user, restaurant).model_dump(), description=restaurant.description
    )


async def menu(
    session: AsyncSession, user: User, restaurant_id: str, extras: FoodExtras
) -> MenuOut:
    await tighten(session, user, extras)
    restaurant = await get_restaurant(session, restaurant_id)
    travel = travel_minutes(user, restaurant)
    cart = await cart_repo.get_active(session, user.id)
    rules = rules_for(user, cart)
    place_block = find_place_block(user, restaurant)
    dishes = []
    for dish in await repo.list_dishes(session, restaurant_id):
        block = place_block or find_block(dish, rules)
        dishes.append(
            MenuDish(
                **dish_out(dish).model_dump(),
                eta_minutes=eta_minutes([dish.prep_minutes], travel),
                allowed=block is None,
                blocked_reason=block.reason if block else None,
            )
        )
    return MenuOut(restaurant=restaurant_out(user, restaurant), dishes=dishes)
