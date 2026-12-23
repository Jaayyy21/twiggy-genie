import os

# Must be set before app.config is imported: tests use their own database.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://twiggy:twiggy@localhost:5433/twiggy_test"
)

import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.seed import seed

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(BACKEND / "alembic.ini")


@pytest.fixture(scope="session")
async def seeded_db(alembic_config):
    """Build the schema through the real migrations, then load the real dataset."""
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    async with SessionLocal() as session:
        await seed(session)
    yield
    await engine.dispose()


@pytest.fixture
async def session(seeded_db):
    async with SessionLocal() as session:
        yield session


@pytest.fixture
async def client(seeded_db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture(scope="session")
def dataset() -> dict[str, list[dict]]:
    return {
        name: json.loads((settings.data_dir / f"{name}.json").read_text())
        for name in ("restaurants", "dishes", "intents")
    }
