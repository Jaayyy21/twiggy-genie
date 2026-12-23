# Twiggy Genie

Order food from any AI assistant over MCP, or from Twiggy's own chat. Built for India AI Open, Round 2.

**Status:** Phase 0 (skeleton). The commerce API, MCP server and agent are not built yet.

## Live

- Web: https://twiggy-genie-azure.vercel.app
- API: https://twiggy-genie-api-d0x6.onrender.com ([health check](https://twiggy-genie-api-d0x6.onrender.com/health/db))

## Layout

- `backend/`: FastAPI, SQLAlchemy, Alembic. Will hold the REST API, `/mcp` and the agent.
- `web/`: Next.js app.
- `data/`: the provided dataset, unchanged.

## Run locally

Needs [uv](https://docs.astral.sh/uv/), Node 24+ and Docker with Compose (Colima works).

```sh
cp .env.example .env
docker compose up -d --wait

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload
```

In a second terminal:

```sh
cd web
cp .env.example .env.local
npm ci
npm run dev
```

Open http://localhost:3000. It should say "Connected: 120 restaurants, 3000 dishes."

## Test

```sh
cd backend && uv run ruff check . && uv run pytest -q
cd web && npm run lint && npm run build
```

Backend tests use the separate `twiggy_test` database, which Compose creates.
