import os

# Must be set before app.config is imported: tests use their own database.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://twiggy:twiggy@localhost:5433/twiggy_test"
)

import asyncio
import json
from pathlib import Path

import httpx2
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.rate_limit import limiter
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


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    limiter.clear()


@pytest.fixture
def login_as(client):
    """Create a fresh user through the public eval endpoint and return their auth header."""

    async def create(diet="nonveg", city="Bengaluru", **profile) -> dict[str, str]:
        body = {"diet": diet, "city": city, **profile}
        response = await client.post("/api/eval/token", json=body)
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return create


@pytest.fixture(scope="session")
def dataset() -> dict[str, list[dict]]:
    return {
        name: json.loads((settings.data_dir / f"{name}.json").read_text())
        for name in ("restaurants", "dishes", "intents")
    }


@pytest.fixture
def pick(dataset):
    """Find a dish in the dataset that fits, so that tests do not depend on magic ids."""
    restaurants = {r["id"]: r for r in dataset["restaurants"]}

    def choose(city="Bengaluru", is_open=True, not_from=None, **fields) -> dict:
        return next(
            dish
            for dish in dataset["dishes"]
            if restaurants[dish["restaurant_id"]]["city"] == city
            and restaurants[dish["restaurant_id"]]["is_open"] is is_open
            and dish["restaurant_id"] != not_from
            and all(dish[key] == value for key, value in fields.items())
        )

    return choose


@pytest.fixture(scope="session")
async def mcp_url(seeded_db):
    """The real app on a real port, so tests cover the lifespan, the token check and HTTP."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:  # noqa: ASYNC110 (uvicorn has no event to wait for)
        await asyncio.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    settings.port = port  # where the agent looks for /mcp
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    await task


@pytest.fixture
def call(mcp_url):
    """Call one MCP tool as a real client. Returns its data, or the error object."""

    async def call_tool(headers, tool, **arguments) -> dict:
        async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
            async with Client(streamable_http_client(mcp_url, http_client=http)) as mcp_client:
                result = await mcp_client.call_tool(tool, arguments)
        if result.is_error:
            return result.structured_content["error"]
        return result.structured_content

    return call_tool
