import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import DataError

from app.agent import llm
from app.config import settings
from app.db import SessionLocal
from app.errors import AppError, invalid_input, unusable_text
from app.mcp_server import build_mcp_app, mcp
from app.models import Dish, Restaurant
from app.routers import accounts, chat, commerce
from app.ticker import run_ticker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ticker = asyncio.create_task(run_ticker())
    # A mounted app's own lifespan never runs, so the MCP session manager is started here.
    async with mcp.session_manager.run():
        yield
    ticker.cancel()
    with suppress(asyncio.CancelledError):
        await ticker


logger = logging.getLogger(__name__)

app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(accounts.router)
app.include_router(commerce.router)
app.include_router(chat.router)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.http_status == 401 else None
    return JSONResponse({"error": error.as_dict()}, error.http_status, headers)


@app.exception_handler(RequestValidationError)
async def handle_invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
    """Same shape as AppError. FastAPI's default would echo the input back, passwords included."""
    return await handle_app_error(request, invalid_input(error.errors()))


@app.exception_handler(DataError)
async def handle_unusable_text(request: Request, error: DataError) -> JSONResponse:
    logger.warning("Refused by the database: %s", error.orig)
    return await handle_app_error(request, unusable_text())


@app.api_route("/health", methods=["GET", "HEAD"])
async def health() -> dict[str, str]:
    """For the host and the uptime pinger. Leaves the DB alone, so pings never keep Neon awake."""
    return {"status": "ok", "commit": settings.render_git_commit, "model": llm.models()[0][1]}


@app.get("/health/db")
async def health_db() -> dict[str, int]:
    """Proves the database is reachable, migrated and seeded."""
    async with SessionLocal() as session:
        restaurants = await session.scalar(select(func.count()).select_from(Restaurant))
        dishes = await session.scalar(select(func.count()).select_from(Dish))
    return {"restaurants": restaurants, "dishes": dishes}


# Last, because it matches every path. The MCP app itself answers only /mcp.
app.mount("/", build_mcp_app())
