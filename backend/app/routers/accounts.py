import uuid

from fastapi import APIRouter, Depends

from app.rate_limit import limit_by_ip, limiter
from app.routers.deps import CurrentUser, RawToken, Session
from app.schemas import (
    CreatedTokenOut,
    EvalProfileIn,
    LoginIn,
    ProfileOut,
    ProfilePatch,
    SignupIn,
    TokenCreateIn,
    TokenInfo,
    TokenOut,
)
from app.services import accounts

router = APIRouter(prefix="/api", tags=["accounts"])


@router.post(
    "/auth/signup", status_code=201, dependencies=[Depends(limit_by_ip("signup", 20, 3600))]
)
async def signup(data: SignupIn, session: Session) -> TokenOut:
    return TokenOut(token=await accounts.signup(session, data))


@router.post("/auth/login", dependencies=[Depends(limit_by_ip("login", 30, 300))])
async def login(data: LoginIn, session: Session) -> TokenOut:
    # Also limited per account, so changing address does not give more guesses.
    limiter.hit(f"login:{data.email.lower()}", limit=10, window_seconds=300)
    return TokenOut(token=await accounts.login(session, data))


@router.post("/auth/logout", status_code=204)
async def logout(user: CurrentUser, raw_token: RawToken, session: Session) -> None:
    await accounts.logout(session, raw_token)


@router.post("/eval/token", dependencies=[Depends(limit_by_ip("eval", 120, 60))])
async def eval_token(data: EvalProfileIn, session: Session) -> TokenOut:
    """Public: creates a fresh user with this profile, for automated tests."""
    return TokenOut(token=await accounts.create_eval_user(session, data))


@router.get("/profile")
async def get_profile(user: CurrentUser) -> ProfileOut:
    return accounts.profile(user)


@router.patch("/profile")
async def update_profile(patch: ProfilePatch, user: CurrentUser, session: Session) -> ProfileOut:
    return await accounts.update_profile(session, user, patch)


@router.get("/tokens")
async def list_tokens(user: CurrentUser, session: Session) -> list[TokenInfo]:
    return await accounts.list_tokens(session, user)


@router.post("/tokens", status_code=201)
async def create_token(data: TokenCreateIn, user: CurrentUser, session: Session) -> CreatedTokenOut:
    return await accounts.create_token(session, user, data.label)


@router.delete("/tokens/{token_id}", status_code=204)
async def revoke_token(token_id: uuid.UUID, user: CurrentUser, session: Session) -> None:
    await accounts.revoke_token(session, user, token_id)
