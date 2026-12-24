# Twiggy Genie

Order food from any AI assistant over MCP, or from Twiggy's own chat. Built for India AI Open, Round 2.

Tell Genie "something spicy under ₹300 in 30 minutes". It finds a dish that fits your diet, allergies and budget, shows a preview, and orders only after your yes. Any other MCP client gets the same tools and the same rules.

## Live

- Web: https://twiggy-genie-azure.vercel.app
- API: https://twiggy-genie-api-d0x6.onrender.com ([health check](https://twiggy-genie-api-d0x6.onrender.com/health/db))

**Try it:** press "Try the demo" on the website for a fresh vegetarian user with a peanut allergy, or log in as `demo@example.com` with password `twiggy-demo-2026` (shared by everyone, so its cart may change).

The database sleeps when unused, so the first request after a quiet period can take a few seconds.

## What is in it

- **Commerce API:** accounts, search with diet, price, rating, spice and delivery-time filters, menus, carts, orders and a delivery simulator.
- **MCP server** at `/mcp`: ten typed tools, a bearer token per user, and confirmation enforced in code.
- **Genie:** a LangGraph agent that uses those same MCP tools, with streaming replies and a tool trace you can open.
- **Web app:** chat, live cart, preview card, order status pushed as it changes, profile and MCP tokens.
- **Extras:** "my usual" from past orders, Hinglish, speaking and listening (in browsers that support it), and suggestions by time of day.

How it works and why: [ARCHITECTURE.md](ARCHITECTURE.md).

## Evaluation

All 40 dataset intents and 12 of my own multi-turn conversations run end to end against the live agent. Results are judged from the cart, the orders and the dataset. Reply text is used only to see whether Genie asked a question. There is no LLM judge.

<!-- evals:start -->
| Measure | Result |
|---|---|
| Dataset intents passed | 38/40 |
| My multi-turn cases passed | 12/12 |
| Errors (model unavailable after retries) | 0 |
| Constraint violations | 0 |
| Average tool calls per task | 5.1 |
| Latency per model turn, p50 / p95 | 11.9 s / 22.8 s |
| Average cost per task at list price | $0.00365 |
| Model | gemini-3.1-flash-lite, gemini-3.5-flash-lite, qwen/qwen3.8-27b |
| Date and commit | 2026-12-24T08:33:53+00:00, `0fc30bb` |

The dataset cannot satisfy 5 intents as worded (no such dish in that city, or none within the limits): 5, 15, 20, 29, 34. They pass only if Genie says so and leaves the cart empty.

Not passed:

- 12 (egg fried rice please): fail; put a substitute in the cart without agreement
- 29 (chicken biryani for two): fail; put a substitute in the cart without agreement
<!-- evals:end -->

```sh
uv run --project backend python -m evals.run --target https://twiggy-genie-api-d0x6.onrender.com
```

What failed on the way and what I changed: [evals/FAILURES.md](evals/FAILURES.md).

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

- `backend/app/`: routers and `mcp_server.py` call `services/`, which call `repositories/`. The agent is in `agent/`.
- `web/`: Next.js app.
- `evals/`: eval runner, judge and results.
- `scripts/smoke_live.py`: ordering tasks with a plain MCP client.
- `data/`: the provided dataset, unchanged.

## Run locally

Needs [uv](https://docs.astral.sh/uv/), Node 24+ and Docker with Compose (Colima works).

```sh
cp .env.example .env   # add a free GEMINI_API_KEY (and GROQ_API_KEY) to use the chat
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

## AI tools used

Claude Code wrote most of the code from my specification and under my review. The chat itself runs on Gemini 3.5 Flash-Lite, with Gemini 3.1 Flash-Lite and Qwen on Groq as fallbacks. All three are free tiers with a daily limit, so after heavy use Genie may say that it cannot think right now. The MCP server and the website do not depend on them.
