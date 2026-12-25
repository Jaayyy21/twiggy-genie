from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories import carts as repo
from app.schemas import FoodExtras
from app.services.food_rules import strictest_diet


async def tighten(session: AsyncSession, user: User, extras: FoodExtras) -> None:
    """Save limits said in chat on the cart, so that no later call can forget them. Every service
    that accepts them calls this first: a call that is then refused must not lose the limit.
    They end only when the cart is cleared or ordered."""
    if not extras.extra_allergens and not extras.stricter_diet:
        return
    cart = await repo.lock_active(session, user.id)
    cart.extra_allergens = sorted({*cart.extra_allergens, *extras.extra_allergens})
    if extras.stricter_diet:
        cart.stricter_diet = strictest_diet(cart.stricter_diet, extras.stricter_diet)
    await session.commit()
