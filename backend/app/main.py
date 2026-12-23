import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.errors import AppError
from app.models import Dish, Restaurant
from app.routers import accounts, commerce
from app.ticker import run_ticker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ticker = asyncio.create_task(run_ticker())
    yield
    ticker.cancel()
    with suppress(asyncio.CancelledError):
        await ticker


app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(accounts.router)
app.include_router(commerce.router)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.http_status == 401 else None
    return JSONResponse({"error": error.as_dict()}, error.http_status, headers)


@app.exception_handler(RequestValidationError)
async def handle_invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
    """Same shape as AppError. FastAPI's default would echo the input back, passwords included."""
    problems = [
        f"{'.'.join(str(part) for part in problem['loc'][1:])}: {problem['msg']}"
        for problem in error.errors()
    ]
    body = AppError("INVALID_INPUT", "; ".join(problems), "Fix these fields and try again.")
    return JSONResponse({"error": body.as_dict()}, 422)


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
