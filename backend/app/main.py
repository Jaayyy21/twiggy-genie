from fastapi import FastAPI
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Dish, Restaurant

app = FastAPI(title="Twiggy Genie API")


@app.api_route("/health", methods=["GET", "HEAD"])
async def health() -> dict[str, str]:
    """For the host and the uptime pinger. Leaves the DB alone, so pings never keep Neon awake."""
    return {"status": "ok"}


@app.get("/health/db")
async def health_db() -> dict[str, int]:
    """Proves the database is reachable, migrated and seeded."""
    async with SessionLocal() as session:
        restaurants = await session.scalar(select(func.count()).select_from(Restaurant))
        dishes = await session.scalar(select(func.count()).select_from(Dish))
    return {"restaurants": restaurants, "dishes": dishes}
