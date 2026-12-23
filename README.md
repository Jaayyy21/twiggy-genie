# Twiggy Genie

Order food from any AI assistant over MCP, or from Twiggy's own chat. Built for India AI Open, Round 2.

**Status:** Phase 2. The commerce API and the MCP server are live. The chat agent and the web app are not built yet.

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

## Connect an MCP client

Endpoint: `https://twiggy-genie-api-d0x6.onrender.com/mcp` (Streamable HTTP, bearer token on every request).

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `update_cart_item`, `clear_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

**Cursor** (`~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-api-d0x6.onrender.com/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**Claude Code:**

```sh
claude mcp add --transport http twiggy https://twiggy-genie-api-d0x6.onrender.com/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

**Claude Desktop** has no setting for a bearer token, so it goes through the `mcp-remote` bridge (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://twiggy-genie-api-d0x6.onrender.com/mcp", "--header", "Authorization:${TWIGGY_AUTH}"],
      "env": { "TWIGGY_AUTH": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**MCP Inspector:**

```sh
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-api-d0x6.onrender.com/mcp \
  --transport http --header "Authorization: Bearer $TOKEN" --method tools/list
```

### Ordering takes a confirmation

1. `preview_order` checks the cart again and returns a `confirmation_id`. It works once, for 10 minutes, and only for that exact cart, price and address.
2. `place_order` needs that id. Above ₹2,000 the first call orders nothing: it returns `RECONFIRM_REQUIRED` with a new `confirmation_id` for a second yes. The preview announces this with `requires_reconfirmation: true`.

Refusals come back as `isError: true` with `{"error": {"code", "message", "next_step"}}`, for example `ALLERGEN_BLOCKED`, `DIET_BLOCKED`, `RESTAURANT_CLOSED`, `CART_CHANGED` or `CONFIRMATION_EXPIRED`.

Interactive API docs: [/docs](https://twiggy-genie-api-d0x6.onrender.com/docs).

## How it behaves

- **Totals** are item prices only. There is no delivery fee or tax, so "under 300" means the same everywhere.
- **ETA** is the slowest dish's prep time plus travel: straight-line distance x 1.3, at 25 km/h, rounded up.
- **Location** is always the city centre. Addresses are stored as text and not geocoded.
- **Open or closed** depends only on `is_open`, as the dataset defines. `open_hours` is shown as information.
- **Budget:** search hides dishes above the user's default budget unless `max_price` is given.
- **Allergens** Twiggy has no data on (for example mustard) block ordering instead of being ignored. Fish has no tag in the data, so a fish allergy blocks dishes with fish, prawn, shrimp, crab or lobster in the name.
- **Allergens or diets mentioned in chat** (`extra_allergens`, `stricter_diet`) are remembered on the cart. They can only tighten the profile. `clear_cart` forgets them.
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

Live check, 16 ordering tasks with a plain MCP client and no LLM (add `--expiry` for a 10-minute expiry test):

```sh
cd backend && uv run python ../scripts/smoke_live.py https://twiggy-genie-api-d0x6.onrender.com
```

Backend tests use the separate `twiggy_test` database, which Compose creates.
