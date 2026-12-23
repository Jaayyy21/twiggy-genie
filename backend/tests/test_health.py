from app.config import settings


async def test_health_answers_get_and_head(client):
    # Uptime pingers often send HEAD, which FastAPI does not add to GET routes by itself.
    assert (await client.get("/health")).json() == {
        "status": "ok",
        "commit": "local",
        "model": settings.llm_model,
    }
    assert (await client.head("/health")).status_code == 200


async def test_health_db_reports_seeded_rows(client):
    assert (await client.get("/health/db")).json() == {"restaurants": 120, "dishes": 3000}
