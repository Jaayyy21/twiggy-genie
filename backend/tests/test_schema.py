import uuid

import pytest
from alembic import command
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.models import Cart, Dish, Restaurant, User
from app.seed import seed


def new_user() -> User:
    return User(
        id=uuid.uuid4(),
        email=f"{uuid.uuid4()}@example.com",
        password_hash="not-a-real-hash",
        name="Test",
        city="Pune",
        address="Test address",
        lat=18.52,
        lng=73.86,
        diet="veg",
    )


def test_migrations_match_models(seeded_db, alembic_config):
    command.check(alembic_config)  # raises if a model change has no migration


async def test_seed_keeps_dataset_values(session, dataset):
    for model, name in ((Restaurant, "restaurants"), (Dish, "dishes")):
        stored = {row.id: row for row in await session.scalars(select(model))}
        assert len(stored) == len(dataset[name])
        for expected in dataset[name]:
            row = stored[expected["id"]]
            assert {field: getattr(row, field) for field in expected} == expected


async def test_reseeding_repairs_rows_without_duplicates(session, dataset):
    await session.execute(update(Dish).where(Dish.id == "D0001").values(price=1))
    await session.commit()
    await seed(session)
    price = await session.scalar(select(Dish.price).where(Dish.id == "D0001"))
    assert price == dataset["dishes"][0]["price"]
    assert await session.scalar(select(func.count()).select_from(Dish)) == 3000


async def test_database_allows_only_one_active_cart_per_user(session):
    user = new_user()
    session.add(user)
    await session.flush()
    session.add(Cart(user_id=user.id))
    await session.flush()
    session.add(Cart(user_id=user.id))
    with pytest.raises(IntegrityError, match="uq_carts_one_active_per_user"):
        await session.flush()


async def test_database_rejects_unknown_diet(session):
    user = new_user()
    user.diet = "vegan"
    session.add(user)
    with pytest.raises(IntegrityError, match="ck_users_diet"):
        await session.flush()
