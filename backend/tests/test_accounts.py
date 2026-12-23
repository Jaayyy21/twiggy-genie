import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.models import ApiToken, User
from app.security import hash_token


def signup_body(**changes) -> dict:
    return {
        "email": f"{uuid.uuid4()}@example.com",
        "password": "correct horse battery",
        "name": "Asha",
        "city": "Pune",
        "diet": "veg",
        **changes,
    }


def bearer(response) -> dict[str, str]:
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def test_signup_login_profile_and_logout(client):
    body = signup_body(allergens=["Milk", "nuts"], address="12 MG Road", default_budget=400)
    assert (await client.post("/api/auth/signup", json=body)).status_code == 201
    login = {"email": body["email"].upper(), "password": body["password"]}
    response = await client.post("/api/auth/login", json=login)
    headers = bearer(response)

    profile = (await client.get("/api/profile", headers=headers)).json()
    assert profile["allergens"] == ["dairy", "peanut", "tree_nut"]
    assert profile["address"] == "12 MG Road"
    assert profile["default_budget"] == 400

    assert (await client.post("/api/auth/logout", headers=headers)).status_code == 204
    assert (await client.get("/api/profile", headers=headers)).status_code == 401


async def test_secrets_are_stored_only_as_hashes(client, session):
    body = signup_body()
    raw = (await client.post("/api/auth/signup", json=body)).json()["token"]
    user = await session.scalar(select(User).where(User.email == body["email"]))
    token = await session.scalar(select(ApiToken).where(ApiToken.user_id == user.id))
    assert user.password_hash.startswith("$argon2id$")
    assert token.token_hash == hash_token(raw) != raw


async def test_signup_rejects_duplicate_email(client):
    body = signup_body()
    await client.post("/api/auth/signup", json=body)
    response = await client.post("/api/auth/signup", json=body)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


async def test_validation_errors_never_echo_the_password(client):
    response = await client.post("/api/auth/signup", json=signup_body(password="short1"))
    assert response.status_code == 422
    assert "password" in response.json()["error"]["message"]
    assert "short1" not in response.text


async def test_wrong_password_and_unknown_email_look_the_same(client):
    body = signup_body()
    await client.post("/api/auth/signup", json=body)
    wrong = await client.post("/api/auth/login", json={**body, "password": "wrong password"})
    unknown = await client.post("/api/auth/login", json={**body, "email": "nobody@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_login_is_rate_limited_per_account(client):
    body = {"email": "victim@example.com", "password": "guess"}
    statuses = [(await client.post("/api/auth/login", json=body)).status_code for _ in range(11)]
    assert statuses == [401] * 10 + [429]


async def test_changing_city_moves_the_address(client, login_as):
    headers = await login_as(city="Pune", budget=300)
    await client.patch("/api/profile", headers=headers, json={"address": "Old Pune street"})
    response = await client.patch(
        "/api/profile", headers=headers, json={"city": "bangalore", "default_budget": None}
    )
    profile = response.json()
    assert profile["city"] == "Bengaluru"
    assert "default address" in profile["address"] and "Pune" not in profile["address"]
    assert profile["default_budget"] is None


async def test_mcp_tokens_can_be_created_listed_and_revoked(client, login_as):
    headers = await login_as()
    created = await client.post("/api/tokens", headers=headers, json={"label": "Cursor"})
    assert created.status_code == 201
    assert (await client.get("/api/profile", headers=bearer(created))).status_code == 200

    listed = await client.get("/api/tokens", headers=headers)
    assert "Cursor" in [token["label"] for token in listed.json()]
    assert created.json()["token"] not in listed.text

    url = f"/api/tokens/{created.json()['id']}"
    assert (await client.delete(url, headers=await login_as())).status_code == 404  # not theirs
    assert (await client.delete(url, headers=headers)).status_code == 204
    assert (await client.get("/api/profile", headers=bearer(created))).status_code == 401


async def test_expired_token_is_rejected(client, login_as, session):
    headers = await login_as()
    token_hash = hash_token(headers["Authorization"].removeprefix("Bearer "))
    await session.execute(
        update(ApiToken)
        .where(ApiToken.token_hash == token_hash)
        .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()
    assert (await client.get("/api/profile", headers=headers)).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nonsense"}])
@pytest.mark.parametrize("path", ["/api/profile", "/api/restaurants", "/api/cart", "/api/orders"])
async def test_every_private_route_needs_a_token(client, path, headers):
    response = await client.get(path, headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_eval_token_follows_the_brief(client):
    body = {"diet": "veg", "allergens": ["peanut"], "city": "mumbai", "budget": 500}
    first = await client.post("/api/eval/token", json=body)
    second = await client.post("/api/eval/token", json=body)
    assert list(first.json()) == ["token"]
    assert first.json() != second.json()
    profile = (await client.get("/api/profile", headers=bearer(first))).json()
    assert profile["city"] == "Mumbai"
    assert profile["allergens"] == ["peanut"]
    assert profile["default_budget"] == 500


async def test_eval_token_needs_only_a_diet(client):
    assert (await client.post("/api/eval/token", json={"diet": "Jain"})).status_code == 200


@pytest.mark.parametrize("bad", [{"diet": "keto"}, {"diet": "veg", "city": "Paris"}, {}])
async def test_eval_token_rejects_unknown_values(client, bad):
    response = await client.post("/api/eval/token", json=bad)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


async def test_eval_user_cannot_log_in_with_the_placeholder_password(client, login_as):
    profile = (await client.get("/api/profile", headers=await login_as())).json()
    # The address is rejected as an email, and "!" is not a hash any password can match.
    body = {"email": profile["email"], "password": "!"}
    assert (await client.post("/api/auth/login", json=body)).status_code in (401, 422)


async def test_cors_allows_only_our_website(client):
    def preflight(origin):
        return client.options(
            "/api/cart", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
        )

    ours = await preflight("http://localhost:3000")
    other = await preflight("https://evil.example")
    assert ours.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers


@pytest.mark.parametrize(
    "said, stored",
    [
        ("nuts", ["peanut", "tree_nut"]),
        ("milk", ["dairy"]),
        ("peanuts", ["peanut"]),
        ("prawns", ["shellfish"]),
    ],
)
async def test_eval_token_understands_common_allergen_words(client, login_as, said, stored):
    headers = await login_as(allergens=[said])
    profile = (await client.get("/api/profile", headers=headers)).json()
    assert profile["allergens"] == stored and profile["unverified_allergens"] == []


async def test_fish_allergy_can_still_order_other_food(client, login_as):
    headers = await login_as(city="Chennai", allergens=["fish"])
    found = (await client.get("/api/restaurants", headers=headers)).json()
    dish_id = found["restaurants"][0]["dishes"][0]["dish_id"]
    added = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id})
    assert added.status_code == 200
    seafood = await client.get("/api/restaurants?query=fish fry", headers=headers)
    assert seafood.json()["restaurants"] == []
    assert seafood.json()["hidden_dishes"]["ALLERGEN_BLOCKED"] > 0
