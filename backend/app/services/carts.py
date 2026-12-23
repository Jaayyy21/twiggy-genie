from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.repositories import carts as repo
from app.repositories import catalog as catalog_repo
from app.schemas import CartLine, CartOut
from app.services.catalog import restaurant_out
from app.services.eta import eta_minutes, travel_minutes
from app.services.food_rules import find_block

MAX_QUANTITY = 20


def check_can_order(user: User, dish: Dish, restaurant: Restaurant) -> None:
    """Every rule a dish must pass before it may be in this user's cart."""
    if not restaurant.is_open:
        raise AppError(
            "RESTAURANT_CLOSED",
            f"{restaurant.name} is closed and cannot take orders.",
            "Search again and pick an open restaurant.",
        )
    if restaurant.city != user.city:
        raise AppError(
            "OUT_OF_CITY",
            f"{restaurant.name} is in {restaurant.city}, but you are in {user.city}.",
            f"Pick a restaurant in {user.city}.",
        )
    block = find_block(dish, user)
    if block:
        next_step = (
            "Ask the user to correct their allergens in the profile before ordering."
            if block.code == "ALLERGEN_UNVERIFIED"
            else "Offer a dish that is marked allowed."
        )
        raise AppError(block.code, block.reason, next_step)


def check_quantity(quantity: int, minimum: int) -> None:
    if not minimum <= quantity <= MAX_QUANTITY:
        raise AppError(
            "INVALID_QUANTITY",
            f"Quantity must be between {minimum} and {MAX_QUANTITY} per dish, not {quantity}.",
            "Choose a quantity in that range.",
            http_status=422,
        )


async def cart_out(session: AsyncSession, user: User, cart: Cart | None) -> CartOut:
    rows = await repo.list_items(session, cart.id) if cart else []
    restaurant = None
    if cart and cart.restaurant_id:
        restaurant = await catalog_repo.get_restaurant(session, cart.restaurant_id)
    items = []
    for item, dish in rows:
        block = find_block(dish, user)
        items.append(
            CartLine(
                dish_id=dish.id,
                name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=dish.price * item.quantity,
                allowed=block is None,
                blocked_reason=block.reason if block else None,
            )
        )
    total = sum(item.line_total for item in items)
    travel = travel_minutes(user, restaurant) if restaurant else None
    return CartOut(
        restaurant=restaurant_out(user, restaurant) if restaurant else None,
        items=items,
        total=total,
        eta_minutes=eta_minutes([dish.prep_minutes for _, dish in rows], travel),
        default_budget=user.default_budget,
        over_budget_by=max(0, total - user.default_budget) if user.default_budget else 0,
        delivery_address=user.address,
        version=cart.version if cart else 0,
    )


async def view(session: AsyncSession, user: User) -> CartOut:
    return await cart_out(session, user, await repo.get_active(session, user.id))


async def add_item(
    session: AsyncSession, user: User, dish_id: str, quantity: int, replace_cart: bool
) -> CartOut:
    check_quantity(quantity, minimum=1)
    dish = await catalog_repo.get_dish(session, dish_id)
    if dish is None:
        raise AppError(
            "DISH_NOT_FOUND",
            f"There is no dish with id {dish_id}.",
            "Use a dish_id from a search or a menu.",
            http_status=404,
        )
    restaurant = await catalog_repo.get_restaurant(session, dish.restaurant_id)
    check_can_order(user, dish, restaurant)

    cart = await repo.lock_active(session, user.id)
    if cart.restaurant_id not in (None, restaurant.id):
        if not replace_cart:
            raise AppError(
                "CART_CONFLICT",
                "The cart already has dishes from another restaurant.",
                "Ask the user, then add again with replace_cart=true to empty the cart first.",
            )
        await repo.delete_items(session, cart.id)
    cart.restaurant_id = restaurant.id
    item = await repo.get_item(session, cart.id, dish.id)
    if item:
        check_quantity(item.quantity + quantity, minimum=1)
        item.quantity += quantity
    else:
        session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
    return await _save(session, user, cart)


async def set_quantity(session: AsyncSession, user: User, dish_id: str, quantity: int) -> CartOut:
    """Set the exact quantity. Zero removes the dish, and removing is always allowed."""
    check_quantity(quantity, minimum=0)
    cart = await repo.lock_active(session, user.id)
    item = await repo.get_item(session, cart.id, dish_id)
    if item is None:
        raise AppError(
            "ITEM_NOT_IN_CART",
            f"Dish {dish_id} is not in the cart.",
            "View the cart, or add the dish first.",
            http_status=404,
        )
    if quantity == 0:
        await session.delete(item)
        await session.flush()
        if not await repo.list_items(session, cart.id):
            cart.restaurant_id = None
    else:
        dish = await catalog_repo.get_dish(session, dish_id)
        restaurant = await catalog_repo.get_restaurant(session, dish.restaurant_id)
        check_can_order(user, dish, restaurant)
        item.quantity = quantity
    return await _save(session, user, cart)


async def clear(session: AsyncSession, user: User) -> CartOut:
    cart = await repo.lock_active(session, user.id)
    await repo.delete_items(session, cart.id)
    cart.restaurant_id = None
    return await _save(session, user, cart)


async def _save(session: AsyncSession, user: User, cart: Cart) -> CartOut:
    cart.version += 1
    await session.commit()
    return await cart_out(session, user, cart)
