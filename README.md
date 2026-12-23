# Twiggy Genie

Order food from any AI assistant over MCP, or from Twiggy's own chat. Built for India AI Open, Round 2.

**Status:** Phase 1. Accounts, search, menus, carts and order tracking are live. Placing orders, the MCP server and the agent are not built yet.

## Live

- Web: https://twiggy-genie-azure.vercel.app
- API: https://twiggy-genie-api-d0x6.onrender.com ([health check](https://twiggy-genie-api-d0x6.onrender.com/health/db))

## Get a test token

```sh
API=https://twiggy-genie-api-d0x6.onrender.com
curl -s -X POST $API/api/eval/token -H 'Content-Type: application/json' \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Each call creates a new user and returns `{"token": "..."}`. Send it as `Authorization: Bearer <token>`:

```sh
curl -s "$API/api/restaurants?min_spice=3&max_eta_minutes=30" -H "Authorization: Bearer $TOKEN"
```

Interactive API docs: [/docs](https://twiggy-genie-api-d0x6.onrender.com/docs).

## How it behaves

- **Totals** are item prices only. There is no delivery fee or tax, so "under 300" means the same everywhere.
- **ETA** is the slowest dish's prep time plus travel: straight-line distance x 1.3, at 25 km/h, rounded up.
- **Location** is always the city centre. Addresses are stored as text and not geocoded.
- **Open or closed** depends only on `is_open`, as the dataset defines. `open_hours` is shown as information.
- **Budget:** search hides dishes above the user's default budget unless `max_price` is given.
- **Allergens** Twiggy has no data on (for example mustard) block ordering instead of being ignored. Fish has no tag in the data, so it is checked by dish name.
- **Orders** move by themselves, five times faster than real time. They can be cancelled only before PREPARING.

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
