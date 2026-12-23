import uuid

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Cart, CartItem, Dish


async def get_active(session: AsyncSession, user_id: uuid.UUID) -> Cart | None:
    return await session.scalar(
        select(Cart).where(Cart.user_id == user_id, Cart.status == "active")
    )


async def lock_active(session: AsyncSession, user_id: uuid.UUID) -> Cart:
    """Create the user's cart if needed, then lock it until the transaction ends, so that
    two changes at the same time are applied one after the other."""
    cart = None
    # A second round is needed only if the cart was ordered while this call waited for the lock.
    while cart is None:
        await session.execute(
            insert(Cart)
            .values(id=uuid.uuid4(), user_id=user_id)
            .on_conflict_do_nothing(
                index_elements=["user_id"], index_where=text("status = 'active'")
            )
        )
        cart = await session.scalar(
            select(Cart)
            .where(Cart.user_id == user_id, Cart.status == "active")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    return cart


async def list_items(session: AsyncSession, cart_id: uuid.UUID) -> list[tuple[CartItem, Dish]]:
    rows = await session.execute(
        select(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .where(CartItem.cart_id == cart_id)
        .order_by(Dish.id)
    )
    return [(item, dish) for item, dish in rows]


async def get_item(session: AsyncSession, cart_id: uuid.UUID, dish_id: str) -> CartItem | None:
    return await session.scalar(
        select(CartItem).where(CartItem.cart_id == cart_id, CartItem.dish_id == dish_id)
    )


async def delete_items(session: AsyncSession, cart_id: uuid.UUID) -> None:
    await session.execute(delete(CartItem).where(CartItem.cart_id == cart_id))
