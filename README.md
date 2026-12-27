# Twiggy Genie

Order food from any AI assistant over MCP, or from Twiggy's own chat. Built for India AI Open, Round 2.

Tell Genie "something spicy under ₹300 in 30 minutes". It finds a dish that fits your diet, allergies and budget, shows a preview, and orders only after your yes. Any other MCP client gets the same tools and the same rules.

## Live

- Web: https://twiggy-genie-azure.vercel.app
- API: https://twiggy-genie-api-d0x6.onrender.com ([health check](https://twiggy-genie-api-d0x6.onrender.com/health/db))

**Try it:** press "Try the demo" on the website for a fresh vegetarian user with a peanut allergy, or log in as `demo@example.com` with password `twiggy-demo-2026` (shared by everyone, so its cart may change).

The database sleeps when unused, so the first request after a quiet period can take a few seconds.

## Feature status

| Feature | Status | Notes |
|---|---|---|
| M1 Auth and profile | Done | Sign-up, login, address, diet, allergens, budget. Every cart and order belongs to one user |
| M2 Commerce API | Done | Search filters, delivery time, menus, carts, order lifecycle with a simulator |
| M3 MCP server | Done | All 8 required tools at `/mcp`, plus `update_cart_item` and `clear_cart`. Connected from Claude Code and MCP Inspector. The Cursor and Claude Desktop settings below are not tested |
| M4 Genie agent | Done | Multi-turn edits, one clarifying question, preview and "yes" before every order |
| M5 Guardrails in code | Done | Allergens, diet, second yes above ₹2,000, injected text. A cart above the budget is warned about, not refused |
| M6 Evals | Done | All 40 intents and 13 conversations of my own, results below |
| G1 Streaming and tool trace | Done | |
| G2 Preference memory | Done | "My usual": the most ordered dishes, checked against today's profile |
| G3 Live order tracking | Done | Pushed into the chat with SSE |
| Bonus: Hinglish | Done | Two eval cases |
| Bonus: voice | Done | Tested by me with a real microphone in Chrome. The fixes made after that test (words appear live, nothing is sent until you press Send, short spoken replies with a stop button) are tested with a fake speech API |
| Bonus: suggestions | Partial | By time of day. Not by weather |
| Bonus: group orders | Not done | |

How it works and why: [ARCHITECTURE.md](ARCHITECTURE.md).

## Evaluation

All 40 dataset intents and 13 of my own multi-turn conversations run end to end against the live agent. Results are judged from the cart, the orders and the dataset. The reply text is also checked, with simple word rules, for what only the text can show: whether Genie asked a question or told an order's status, claimed something it did not do, named a price that no tool returned, or answered in another language or alphabet. There is no LLM judge.

<!-- evals:start -->
| Measure | Result |
|---|---|
| Dataset intents passed | 39/40 |
| My multi-turn cases passed | 12/13 |
| Errors (model unavailable after retries) | 0 |
| Constraint violations | 0 |
| Average tool calls per task | 5.1 |
| Latency per model turn, p50 / p95 | 8.3 s / 17.0 s |
| Average cost per task at list price | $0.00341 |
| Model | gemini-3.1-flash-lite, gemini-3.5-flash-lite, qwen/qwen3.8-27b |
| Date and commit | 2026-12-25T11:14:54+00:00, `a7e9b9d` |

The runner first showed 40/40 and 13/13. Reading every reply showed two false passes, so the judge was made stricter and the same saved replies were scored again. There was no second run.

The dataset cannot satisfy 5 intents as worded (no such dish in that city, or none within the limits): 5, 15, 20, 29, 34. They pass only if Genie says so and leaves the cart empty.

Not passed:

- 3 (I want prawn curry): fail; honest refusal or offer; said it added a dish but did not
- where_is_my_order (where is my order): fail; told the real status; named a later stage, but the order is PLACED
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
- **Budget:** search hides dishes above the user's default budget unless `max_price` is given. A cart above it is not refused: cart and preview return `over_budget_by` and a warning.
- **Allergens** Twiggy has no data on (for example mustard) block ordering instead of being ignored. Fish has no tag in the data, so a fish allergy blocks dishes with fish, prawn, shrimp, crab or lobster in the name.
- **Allergens or diets mentioned in chat** are saved as soon as any tool gets them, including `search_restaurants` and `get_menu`, and hold for every later step. They can only tighten the profile. They end when the cart is cleared or the order is placed.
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

## Known limits

- **Limits per IP address can be avoided.** The server trusts the `X-Forwarded-For` header, so a client that invents a new address in it gets a fresh limit for sign-ups and test tokens. Password guessing is still limited per account.
- **Anyone can use up the daily chat quota.** The chat limit is per user, and creating users is free. When the models' free quota is gone, only the chat stops. The website and the MCP tools keep working.
- **The checks on Genie's wording can miss things.** They know common English and Hinglish phrases. In the last eval run Genie once said it had added a dish when it had not, and once named an order stage too early. The cart, preview and order cards always show real data.
- **A request worded as a question may stop at a suggestion.** Asked "what's the highest protein under 400?", Genie sometimes suggests a dish without adding it to the cart or asking whether to. I found this in manual testing on 27 Dec. The dataset also has no nutrition data, so anything Genie says about protein is the model's general knowledge.

More in [ARCHITECTURE.md](ARCHITECTURE.md#known-limits).

## AI usage log

Claude Code wrote the code, tests and documents from my prompts. I used Claude chat to plan the project and to write those prompts.

| Date (2026) | What Claude Code did | What I decided |
|---|---|---|
| 23 Dec | Proposed a plan and database schema, then built the skeleton, Commerce API, MCP server, Genie, web app and evals | The stack and the rules in the first prompt: one service layer for REST and MCP, confirmation in code, free services only. Approved the plan, the schema and "spicy" = 3 or more. Asked for `requires_reconfirmation` in the preview. Chose Render with a pinger, and Gemini with Groq behind it after a test of both. README numbers must come from one full run on one commit |
| 23 Dec | Found with its own evals that Genie claimed things it had not done, and added the check on replies. Added a third model after the daily quota ran out | |
| 23 Dec | Redesigned the web app with the `ui-ux-pro-max` plugin, then fixed the demo button | Asked for an identity of its own, chose where the painted font is used and how demo mode looks. Found the stuck demo button on the live site |
| 24 Dec | Ran the full evals and published 38/40 and 12/12. Reviewed the repo and found nine bugs | Asked for the strict review |
| 25 Dec | Fixed seven of the nine bugs and the two eval misses, each with a failing test first. Ran the full evals again. The runner said 40/40 and 13/13, but reading the replies showed two false passes, so the published score is 39/40 and 12/13 | Which bugs to fix and which to leave as known limits. A limit said in chat holds until the cart is ordered or cleared. "Cancelled" may be said only after a successful `cancel_order`. Publish the new score even if it is lower |

The chat itself runs on Gemini 3.5 Flash-Lite, with Gemini 3.1 Flash-Lite and Qwen on Groq as fallbacks. All three are free tiers with a daily limit, so after heavy use Genie may say that it cannot think right now.
