import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import settings
from app.errors import AppError
from app.models import ApiToken, User
from app.repositories import accounts as repo
from app.schemas import (
    CreatedTokenOut,
    EvalProfileIn,
    LoginIn,
    ProfileOut,
    ProfilePatch,
    SignupIn,
    TokenInfo,
)
from app.services.food_rules import unverified_allergens
from app.vocabulary import CITY_CENTRES


def default_address(city: str) -> str:
    return f"{city} city centre (default address, please update your profile)"


def build_user(
    *,
    email: str,
    password_hash: str,
    name: str,
    city: str,
    address: str | None,
    diet: str,
    allergens: list[str],
    default_budget: int | None,
    is_eval: bool = False,
) -> User:
    lat, lng = CITY_CENTRES[city]
    return User(
        email=email,
        password_hash=password_hash,
        name=name,
        city=city,
        address=address or default_address(city),
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=allergens,
        default_budget=default_budget,
        is_eval=is_eval,
    )


def issue_token(session: AsyncSession, user: User, label: str) -> tuple[str, ApiToken]:
    """The raw token is returned once and never stored."""
    raw = security.new_token()
    token = ApiToken(
        user_id=user.id,
        token_hash=security.hash_token(raw),
        label=label,
        expires_at=datetime.now(UTC) + timedelta(days=settings.token_days),
    )
    session.add(token)
    return raw, token


async def signup(session: AsyncSession, data: SignupIn) -> str:
    # Hashing is slow on purpose, so it runs in a thread and does not freeze other requests.
    password_hash = await asyncio.to_thread(security.hash_password, data.password)
    user = build_user(
        email=data.email.lower(),
        password_hash=password_hash,
        name=data.name,
        city=data.city,
        address=data.address,
        diet=data.diet,
        allergens=data.allergens,
        default_budget=data.default_budget,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as error:  # the unique email rule, safe even if two signups race
        await session.rollback()
        raise AppError(
            "EMAIL_TAKEN", "An account with this email already exists.", "Log in instead."
        ) from error
    raw, _ = issue_token(session, user, "Web login")
    await session.commit()
    return raw


async def login(session: AsyncSession, data: LoginIn) -> str:
    user = await repo.get_user_by_email(session, data.email.lower())
    password_hash = user.password_hash if user else security.DUMMY_HASH
    matches = await asyncio.to_thread(security.verify_password, password_hash, data.password)
    if user is None or not matches:
        raise AppError(
            "LOGIN_FAILED",
            "Email or password is wrong.",
            "Check both and try again.",
            http_status=401,
        )
    raw, _ = issue_token(session, user, "Web login")
    await session.commit()
    return raw


async def create_eval_user(session: AsyncSession, data: EvalProfileIn) -> str:
    """A normal user with no password. is_eval is only a label and grants nothing."""
    user = build_user(
        email=f"{uuid.uuid4()}@eval.invalid",
        password_hash=security.UNUSABLE_PASSWORD,
        name="Eval user",
        city=data.city,
        address=None,
        diet=data.diet,
        allergens=data.allergens or [],
        default_budget=data.budget,
        is_eval=True,
    )
    session.add(user)
    await session.flush()
    raw, _ = issue_token(session, user, "Eval token")
    await session.commit()
    return raw


def unauthorized() -> AppError:
    return AppError(
        "UNAUTHORIZED",
        "The token is missing, wrong, expired or revoked.",
        "Log in, or create a new token.",
        http_status=401,
    )


async def authenticate(session: AsyncSession, raw_token: str) -> User | None:
    return await repo.get_user_by_token_hash(session, security.hash_token(raw_token))


async def logout(session: AsyncSession, raw_token: str) -> None:
    await repo.revoke_token_hash(session, security.hash_token(raw_token), datetime.now(UTC))
    await session.commit()


def profile(user: User) -> ProfileOut:
    return ProfileOut(
        email=user.email,
        name=user.name,
        city=user.city,
        address=user.address,
        diet=user.diet,
        allergens=user.allergens,
        unverified_allergens=unverified_allergens(user.allergens),
        default_budget=user.default_budget,
    )


async def update_profile(session: AsyncSession, user: User, patch: ProfilePatch) -> ProfileOut:
    changes = patch.model_dump(exclude_unset=True)
    for field, value in changes.items():
        # Only the budget can be emptied; null for any other field means "no change".
        if value is not None or field == "default_budget":
            setattr(user, field, value)
    if patch.city:
        user.lat, user.lng = CITY_CENTRES[patch.city]
        if not patch.address:
            user.address = default_address(patch.city)  # the old address is in the old city
    await session.commit()
    return profile(user)


async def create_token(session: AsyncSession, user: User, label: str) -> CreatedTokenOut:
    raw, token = issue_token(session, user, label)
    await session.commit()
    return CreatedTokenOut(token=raw, id=token.id, label=token.label, expires_at=token.expires_at)


async def list_tokens(session: AsyncSession, user: User) -> list[TokenInfo]:
    return [TokenInfo.model_validate(token) for token in await repo.list_tokens(session, user.id)]


async def revoke_token(session: AsyncSession, user: User, token_id: uuid.UUID) -> None:
    token = await repo.get_token(session, user.id, token_id)
    if token is None:
        raise AppError("TOKEN_NOT_FOUND", "No such token.", "List your tokens.", http_status=404)
    token.revoked_at = token.revoked_at or datetime.now(UTC)
    await session.commit()
