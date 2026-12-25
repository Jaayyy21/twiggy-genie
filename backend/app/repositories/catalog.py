from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, Restaurant
from app.schemas import SearchFilters


async def get_restaurant(session: AsyncSession, restaurant_id: str) -> Restaurant | None:
    return await session.get(Restaurant, restaurant_id)


async def get_dish(session: AsyncSession, dish_id: str) -> Dish | None:
    return await session.get(Dish, dish_id)


async def list_dishes(session: AsyncSession, restaurant_id: str) -> list[Dish]:
    rows = await session.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    )
    return list(rows)


async def list_cuisines(session: AsyncSession, city: str) -> list[str]:
    rows = await session.scalars(
        select(Restaurant.cuisine).where(Restaurant.city == city).distinct()
    )
    return sorted(rows)


async def list_restaurants(session: AsyncSession, city: str) -> list[Restaurant]:
    rows = await session.scalars(select(Restaurant).where(Restaurant.city == city))
    return list(rows)


def matches_food(query: str) -> ColumnElement[bool]:
    """Every word is in the dish name or the cuisine."""
    return and_(
        *(
            or_(
                Dish.name.icontains(word, autoescape=True),
                Restaurant.cuisine.icontains(word, autoescape=True),
            )
            for word in query.split()
        )
    )


async def is_known_food(session: AsyncSession, query: str) -> bool:
    """Does any restaurant in any city sell this?"""
    found = await session.scalar(
        select(Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(matches_food(query))
        .limit(1)
    )
    return found is not None


async def find_dishes(
    session: AsyncSession,
    city: str,
    filters: SearchFilters,
    max_price: int | None,
    match_restaurant_name: bool,
) -> list[tuple[Dish, Restaurant]]:
    """Dishes in one city that pass every filter a database column can answer."""
    statement = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city == city)
        .order_by(Restaurant.rating.desc(), Restaurant.id, Dish.rating.desc(), Dish.id)
    )
    if filters.open_only:
        statement = statement.where(Restaurant.is_open)
    if filters.cuisine:
        statement = statement.where(func.lower(Restaurant.cuisine) == filters.cuisine.lower())
    if max_price is not None:
        statement = statement.where(Dish.price <= max_price)
    if filters.min_rating is not None:
        statement = statement.where(Dish.rating >= filters.min_rating)
    if filters.min_spice is not None:
        statement = statement.where(Dish.spice_level >= filters.min_spice)
    if filters.max_spice is not None:
        statement = statement.where(Dish.spice_level <= filters.max_spice)
    if filters.query and match_restaurant_name:
        statement = statement.where(Restaurant.name.icontains(filters.query, autoescape=True))
    elif filters.query:
        statement = statement.where(matches_food(filters.query))
    return [(dish, restaurant) for dish, restaurant in await session.execute(statement)]
