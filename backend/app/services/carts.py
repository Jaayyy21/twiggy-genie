from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.repositories import carts as repo
from app.repositories import catalog as catalog_repo
from app.schemas import AddItemIn, CartLine, CartOut, FoodExtras, SetQuantityIn
from app.services.catalog import restaurant_out
from app.services.eta import eta_minutes, travel_minutes
from app.services.food_rules import FoodRules, find_block, rules_for, strictest_diet

MAX_QUANTITY = 20


def check_can_order(user: User, rules: FoodRules, dish: Dish, restaurant: Restaurant) -> None:
    """Every rule a dish must pass before it may be in this user's cart."""
    if not restaurant.is_open:
        raise AppError(
            "RESTAURANT_CLOSED",
            f"{restaurant.safe_name} is closed and cannot take orders.",
            "Search again and pick an open restaurant.",
        )
    if restaurant.city != user.city:
        raise AppError(
            "OUT_OF_CITY",
            f"{restaurant.safe_name} is in {restaurant.city}, but you are in {user.city}.",
            f"Pick a restaurant in {user.city}.",
        )
    block = find_block(dish, rules)
    if block:
        next_step = (
            "Do not order. Ask the user to correct their profile, or clear the cart if they "
            "mentioned it only in chat."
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
    rules = rules_for(user, cart)
    items = []
    for item, dish in rows:
        block = find_block(dish, rules)
        items.append(
            CartLine(
                dish_id=dish.id,
                name=dish.safe_name,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=dish.price * item.quantity,
                allowed=block is None,
                blocked_reason=block.reason if block else None,
            )
        )
    total = sum(item.line_total for item in items)
    travel = travel_minutes(user, restaurant) if restaurant else None
    over_budget_by = max(0, total - user.default_budget) if user.default_budget else 0
    warnings = [item.blocked_reason for item in items if item.blocked_reason]
    if over_budget_by:
        warnings.append(
            f"over_budget: ₹{total} is ₹{over_budget_by} above the user's usual budget of "
            f"₹{user.default_budget}. Tell the user before ordering."
        )
    return CartOut(
        restaurant=restaurant_out(user, restaurant) if restaurant else None,
        items=items,
        total=total,
        eta_minutes=eta_minutes([dish.prep_minutes for _, dish in rows], travel),
        default_budget=user.default_budget,
        over_budget_by=over_budget_by,
        delivery_address=user.address,
        extra_allergens=cart.extra_allergens if cart else [],
        stricter_diet=cart.stricter_diet if cart else None,
        warnings=warnings,
        version=cart.version if cart else 0,
    )


async def view(session: AsyncSession, user: User) -> CartOut:
    return await cart_out(session, user, await repo.get_active(session, user.id))


async def tighten(session: AsyncSession, user: User, extras: FoodExtras) -> None:
    """Save limits said in chat on the cart, so that no later call can forget them. Saved
    before the dish is checked: a refused dish must not lose the limit."""
    if not extras.extra_allergens and not extras.stricter_diet:
        return
    cart = await repo.lock_active(session, user.id)
    cart.extra_allergens = sorted({*cart.extra_allergens, *extras.extra_allergens})
    if extras.stricter_diet:
        cart.stricter_diet = strictest_diet(cart.stricter_diet, extras.stricter_diet)
    await session.commit()


async def add_item(session: AsyncSession, user: User, data: AddItemIn) -> CartOut:
    dish_id, quantity = data.dish_id, data.quantity
    await tighten(session, user, data)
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
    cart = await repo.lock_active(session, user.id)
    check_can_order(user, rules_for(user, cart), dish, restaurant)
    if cart.restaurant_id not in (None, restaurant.id):
        if not data.replace_cart:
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


async def set_quantity(
    session: AsyncSession, user: User, dish_id: str, data: SetQuantityIn
) -> CartOut:
    """Set the exact quantity. Zero removes the dish, and removing is always allowed."""
    quantity = data.quantity
    check_quantity(quantity, minimum=0)
    await tighten(session, user, data)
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
        check_can_order(user, rules_for(user, cart), dish, restaurant)
        item.quantity = quantity
    return await _save(session, user, cart)


async def clear(session: AsyncSession, user: User) -> CartOut:
    """Start again, which also drops the limits said in chat. The profile still applies."""
    cart = await repo.lock_active(session, user.id)
    cart.extra_allergens = []
    cart.stricter_diet = None
    await repo.delete_items(session, cart.id)
    cart.restaurant_id = None
    return await _save(session, user, cart)


async def _save(session: AsyncSession, user: User, cart: Cart) -> CartOut:
    cart.version += 1
    await session.commit()
    return await cart_out(session, user, cart)
