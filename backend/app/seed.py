"""Load data/*.json into the database. Safe to run repeatedly: python -m app.seed"""

import asyncio
import json
import logging

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal, engine
from app.models import Dish, Restaurant

logger = logging.getLogger(__name__)


async def upsert(session: AsyncSession, model: type, rows: list[dict]) -> None:
    """Insert each row, or overwrite the existing row that has the same id."""
    statement = insert(model)
    updated = {name: statement.excluded[name] for name in rows[0] if name != "id"}
    await session.execute(
        statement.on_conflict_do_update(index_elements=["id"], set_=updated), rows
    )


async def seed(session: AsyncSession) -> None:
    restaurants = json.loads((settings.data_dir / "restaurants.json").read_text())
    dishes = json.loads((settings.data_dir / "dishes.json").read_text())
    await upsert(session, Restaurant, restaurants)
    await upsert(session, Dish, dishes)
    await session.commit()
    logger.info("Seeded %d restaurants and %d dishes", len(restaurants), len(dishes))


async def main() -> None:
    async with SessionLocal() as session:
        await seed(session)
    await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
