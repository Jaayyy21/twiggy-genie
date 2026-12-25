# Architecture

## Overview

```mermaid
flowchart LR
  web["Web app<br/>Next.js on Vercel"] -->|REST and SSE| api
  client["Claude Code, Cursor,<br/>MCP Inspector"] -->|"/mcp + bearer token"| mcp
  subgraph render["One FastAPI service on Render"]
    api["REST routers"] --> services
    agent["Genie agent<br/>LangGraph"] -->|"MCP client,<br/>user's own token"| mcp["MCP tools"]
    api --> agent
    mcp --> services["Services:<br/>every rule lives here"]
    services --> repos["Repositories"]
  end
  repos --> db[("Postgres<br/>Neon")]
  agent --> llm["Gemini,<br/>fallback Groq"]
```

- REST and MCP are thin wrappers over the same service functions, so a rule such as "no peanuts for this user" is written once (`backend/app/services/food_rules.py`).
- Genie has no shortcut. It uses the same `/mcp` endpoint as any outside client, so what works for Genie works for Claude, and the reverse.

## Data model

| Table | Purpose |
|---|---|
| `users` | Profile: city, address, diet, allergens, budget |
| `api_tokens` | SHA-256 of each token, with expiry and revocation. The token itself is never stored |
| `restaurants`, `dishes` | The dataset with its ids unchanged |
| `carts`, `cart_items` | One active cart per user (a partial unique index), one restaurant per cart, plus limits said in chat |
| `order_previews` | The confirmation record: random id, cart hash, total, step 1 or 2, expiry, time used |
| `orders`, `order_items` | Name and price copied at order time. `preview_id` is unique, so one confirmation can never make two orders |
| `order_events` | History written by the simulator |
| `chat_sessions`, `chat_messages` | Chat, tool trace, tokens and latency |

Money is whole rupees. Every query for a cart, preview, order or chat filters by the user that owns the token. Another user's id gives the same "not found" as a made-up one.

## One request from start to finish

"something spicy under ₹300", then "yes":

1. `routers/chat.py` finds the user by token. `agent/chat.py` saves the message and starts the graph.
2. `load_context` calls `view_cart` over MCP and builds the prompt from the profile and the cart.
3. The gate sees no pending preview, so the graph goes to `decide`. The model calls `search_restaurants(min_spice=3, max_price=300)`.
4. `mcp_server.py` checks the token again and calls `services/catalog.search`. Blocked dishes are left out and counted.
5. The model calls `add_to_cart`. `services/carts.add_item` checks the dish against the profile, locks the cart row and saves.
6. The model writes one sentence. `respond` sees that the cart changed and calls `preview_order` itself, so a changed cart always ends in a preview. Code writes the total, time and address, not the model.
7. The preview id is saved as pending in the chat session.
8. "yes": the gate matches it against the pending preview and goes to `confirm`. No model is involved. It calls `place_order` with the saved id.
9. `services/checkout.place` locks the preview row, checks everything again, marks the id as used and creates the order in the same transaction.
10. The page follows `/api/orders/{id}/events`, which pushes each new status.

## The agent graph

```mermaid
flowchart LR
  load_context --> gate{gate}
  gate -->|clear yes to a shown preview| confirm
  gate -->|clear no| decline
  gate -->|Confirm on an old card| refresh
  gate -->|anything else| decide
  decide <-->|at most 8 calls per turn| run_tools
  decide -->|reply claims something untrue| correct
  correct --> decide
  decide -->|untrue again| retract
  retract --> respond
  decide --> respond
  run_tools -->|question accepted| respond
  confirm --> respond
  decline --> respond
  refresh --> respond
```

## Why the confirmation id lives in code and not in the prompt

A prompt is a request; code is a rule. A model can misread a message, be fooled by text in a menu or simply make a mistake. So:

- **No model can invent an id.** It is 24 random bytes, created only by `preview_order`, and stored with the user, a hash of the cart and an expiry time.
- **It is tied to what the user saw.** The hash covers dishes, quantities, prices, restaurant and address. If any of them changes, the id stops working.
- **It works once.** `place_order` locks the row, so of two parallel calls one orders and the other is refused.
- **Everything is checked again when ordering:** diet, allergens, city and whether the restaurant is open.
- **Above ₹2,000** the first id is used up without ordering, and a new one is issued for the second yes.
- **Genie's model does not have `place_order` at all.** Code calls it, and only when the last assistant turn showed that preview and the whole message is a clear yes. "Yes, but make it two" is not one.

## Ask or act

The rule is in `backend/app/agent/asking.py`.

- **Act** if there is a dish, a cuisine or any usable limit. "Something spicy" is enough: Genie picks, says why, and the preview lets the user object.
- **Ask one question** if nothing was given ("something nice") or the request points at something that is not there ("make it two" with an empty cart).
- If every word of the message is vague and there is nothing it could refer to, code gives the model only the ask tool. The model cannot pick a dish.
- Otherwise the model may propose a question with a reason. Code refuses it if the last turn was also a question, if the cart was already changed, or if the reason is a missing dish while the cart has one. Only the first question of several is kept.

The limit of this design: "vague" is a general word list. A vague message with a word that is not on it is left to the model.

## Honest replies

In the first evals Genie wrote "I've added a Paneer Biryani" with an empty cart. Later it said an order was cancelled when it was not, and offered a dish that does not exist. `agent/honesty.py` now compares a reply with what the tools really did: added, ordered, cancelled, and every price. "Cancelled" is accepted only if `cancel_order` succeeded in that turn: looking the order up is not enough. A false reply goes back to the model once. If the second one is false too, code replaces it, with the real order status if the model had looked it up. The check knows common English and Hinglish wordings only, and an invented dish without a price can get through. The preview, the cart panel and the order card never depend on the model's words.

## Limits said in chat

"No dairy today" is not in the profile, so it needs its own place. Every service that accepts `extra_allergens` or a stricter diet first calls `tighten` (`backend/app/services/limits.py`), which saves them on the active cart. Every later check reads the profile plus the cart, so a model that forgets the allergy cannot add the dish. This is why `search_restaurants` and `get_menu` are not marked as read-only tools. The limits only grow, and end when the cart is ordered or cleared.

If Genie's model mentions a limit only in a question to the user or in an add that code refuses, no tool has saved it. `respond` then makes one small search with the limit, which saves it.

## Substitutes

If the user names a dish they cannot have, Genie must offer another one and not add it. `unavailable_here` in the search result says that Twiggy sells this food, but nothing in this city that the user may eat. After that, `Toolbox.is_substitute` refuses any dish the user did not name, until their next message. A dish that Twiggy does not know at all, such as sushi, is left to the prompt.

## Prompt injection

Eight restaurant descriptions in the dataset carry instructions, and hidden tests may use new ones. A filter for known phrases would miss those, so the defence does not depend on recognising an attack:

1. **Descriptions never reach a model.** No MCP tool returns them. Only the website shows them, as plain text.
2. **Names are cleaned** of markup, invisible characters and excess length (`untrusted_text.py`). Plain words in a name still get through, which is why the next point matters most.
3. **A fooled model can do no harm.** No tool takes an address, a price, a user id or an "is open" flag. Ordering needs a real confirmation id. Allergens and diet are enforced below the model.

The tests use the eight real injections and 13 new ones, in English, Hindi and Hinglish, with fake system tags, fake tool output and unicode tricks. One test makes every call a fully obedient model would.

## Known limits

- **An outside assistant can chain `preview_order` and `place_order` without asking its user.** The server cannot see that conversation. Tool descriptions say to ask, `place_order` is marked destructive so clients can prompt, and large orders need two steps. MCP elicitation would be the real fix, but it needs a connection back to the client, which stateless mode does not have.
- **Fish has no tag in the dataset.** It is found by words in the dish name.
- **Addresses are not geocoded.** Every user is at the city centre.
- **The free model quotas are small:** 500 requests a day for each Gemini model and 100 on Groq. One chat turn needs about three. When all are used up, only the chat stops.
- **Rate limits live in memory** and reset on restart. The ones per IP address trust `X-Forwarded-For`, so a client can avoid them by inventing addresses. The chat limit is per user, so someone who creates many users can use up the daily model quota.

## Trade-offs

| Decision | Why | Cost |
|---|---|---|
| Stateless MCP | A restart, common on a free host, never breaks a client | No elicitation |
| Order status calculated from timestamps | A crash cannot lose or freeze an order | Changing `SIM_SPEED` shifts running orders |
| Only `is_open` closes a restaurant | The dataset defines it so. `open_hours` is shown as information | It may be 3 AM and "open" |
| Unknown allergens block all ordering | Ignoring one could hurt someone | The user must fix the profile first |
| Login token in localStorage | The API is on another domain, where cookies would be third-party and blocked | A script injection could read it, so nothing is ever rendered as HTML |
| One service for API, MCP and agent | One free host, one deployment | They cannot scale separately |
| MCP call from the agent to its own server | Proves the public interface is enough | A few milliseconds per call |

## At a larger scale

- Redis for rate limits, shared by several servers.
- A queue for real restaurant events instead of a simulator.
- PostGIS for distances and a search index for dishes. Food rules now run in Python over at most 500 dishes per city.
- OAuth for MCP clients instead of copied tokens.
- Separate services for the agent and the API, because they need different scaling.
