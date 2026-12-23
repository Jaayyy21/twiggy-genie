from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.errors import AppError
from app.models import User
from app.services import accounts


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


Session = Annotated[AsyncSession, Depends(get_session)]


async def get_raw_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> str:
    return credentials.credentials if credentials else ""


RawToken = Annotated[str, Depends(get_raw_token)]


async def get_current_user(session: Session, raw_token: RawToken) -> User:
    user = await accounts.authenticate(session, raw_token)
    if user is None:
        raise AppError(
            "UNAUTHORIZED",
            "The token is missing, wrong, expired or revoked.",
            "Log in, or create a new token.",
            http_status=401,
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
