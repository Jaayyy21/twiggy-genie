"""Genie as a small graph:

load_context -> gate -> confirm / decline / refresh ------------> respond
                  \\---> decide <-> run_tools (at most 8 calls) --/

    decide -> correct -> decide: once, if the reply claims something untrue.
    decide -> retract: if it does so again.
"""

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from app.agent import llm
from app.agent.asking import ASK_TOOL, one_question, says_nothing_usable, why_not_ask
from app.agent.gate import next_step
from app.agent.honesty import false_claim
from app.agent.prompt import system_prompt
from app.agent.toolbox import Toolbox, compact
from app.config import settings
from app.schemas import ProfileOut, UsualDish

logger = logging.getLogger(__name__)

SORRY = "Sorry, I cannot think right now. Your cart is safe. Please try again in a minute."


@dataclass
class TurnInput:
    """Everything known before the turn starts."""

    message: str
    confirm_id: str | None
    pending_id: str | None  # the preview shown in the last assistant turn
    asked_last_turn: bool
    history: list[dict]
    seen_before: str
    profile: ProfileOut
    usual: list[UsualDish]


class State(TypedDict, total=False):
    turn: TurnInput
    toolbox: Toolbox
    messages: list[dict]
    use_fallback: bool
    input_tokens: int
    output_tokens: int
    text: str  # what the assistant says
    model: str  # the last one that answered
    asked: bool
    failed: bool
    corrected: bool
    wants_preview: bool


async def load_context(state: State) -> State:
    turn, toolbox = state["turn"], state["toolbox"]
    cart = await toolbox.call("view_cart", {})
    prompt = system_prompt(
        turn.profile, turn.usual, compact("view_cart", cart), turn.seen_before, turn.message
    )
    return {
        "messages": [
            {"role": "system", "content": prompt},
            *turn.history,
            {"role": "user", "content": turn.message},
        ],
        "input_tokens": 0,
        "output_tokens": 0,
        "text": "",
    }


def gate(state: State) -> str:
    turn = state["turn"]
    return next_step(turn.message, turn.confirm_id, turn.pending_id)


async def confirm(state: State) -> State:
    """The only place in the agent that orders. It runs after a yes to a preview the user saw."""
    toolbox = state["toolbox"]
    cart = toolbox.cart
    result = await toolbox.call("place_order", {"confirmation_id": state["turn"].pending_id})
    if "error" not in result:
        return {
            "text": f"Ordered from {result['restaurant_name']}: ₹{result['total']}, about "
            f"{result['eta_minutes']} minutes. You can cancel until the kitchen starts."
        }
    error = result["error"]
    if error["code"] == "RECONFIRM_REQUIRED":
        toolbox.preview = {
            **cart,
            "confirmation_id": error["confirmation_id"],
            "expires_at": error["expires_at"],
            "requires_reconfirmation": False,
        }
        return {"text": f"This is a big order: ₹{error['total']}. Are you sure? Say yes once more."}
    if error["code"] in ("CONFIRMATION_EXPIRED", "CART_CHANGED"):
        return {"text": f"Not ordered: {error['message']}", "wants_preview": True}
    return {"text": f"Not ordered: {error['message']}"}


async def decline(state: State) -> State:
    return {"text": "Okay, I did not order anything. Your cart is still there if you need it."}


async def refresh(state: State) -> State:
    """Confirm was clicked on an old preview card."""
    return {"text": "That preview is out of date. Here is the current one.", "wants_preview": True}


async def decide(state: State) -> State:
    toolbox = state["toolbox"]
    write = get_stream_writer()
    if len(toolbox.trace) >= settings.max_tool_calls:
        tools = []
    elif must_ask(state["turn"], toolbox):
        tools = [ASK_TOOL]
    else:
        tools = toolbox.for_model()
    main = (settings.llm_provider, settings.llm_model)
    fallback = (settings.llm_fallback_provider, settings.llm_fallback_model)
    # After a switch the turn stays on the fallback, because tool calls differ between providers.
    use_fallback = state.get("use_fallback", False)
    for attempt, (provider, model) in enumerate(
        [fallback, fallback] if use_fallback else [main, main, fallback]
    ):
        if attempt == 1:
            await asyncio.sleep(settings.llm_retry_seconds)  # often enough for a rate limit
        messages = state["messages"]
        if (provider, model) == fallback and not use_fallback:
            messages = for_other_provider(messages)
            use_fallback = True
        write({"type": "thinking"})  # the page drops half a reply if the last attempt broke
        try:
            reply = await llm.chat(
                provider, model, messages, tools, lambda text: write({"type": "text", "text": text})
            )
            break
        except llm.LLMError as error:
            logger.warning("LLM call failed: %s", error)
    else:
        return {"text": SORRY, "failed": True}
    message = {"role": "assistant", "content": reply.text}
    if reply.tool_calls:
        message["tool_calls"] = reply.tool_calls
    return {
        "messages": [*messages, message],
        "use_fallback": use_fallback,
        "model": model,
        "input_tokens": state["input_tokens"] + reply.input_tokens,
        "output_tokens": state["output_tokens"] + reply.output_tokens,
        "text": reply.text,
    }


def must_ask(turn: TurnInput, toolbox: Toolbox) -> bool:
    nothing_to_refer_to = not toolbox.cart.get("items") and not turn.seen_before
    return says_nothing_usable(turn.message) and nothing_to_refer_to and not turn.asked_last_turn


def for_other_provider(messages: list[dict]) -> list[dict]:
    """Drop fields that only the provider which wrote a tool call understands."""
    return [
        {
            **message,
            "tool_calls": [
                {key: call[key] for key in ("id", "type", "function")}
                for call in message["tool_calls"]
            ],
        }
        if "tool_calls" in message
        else message
        for message in messages
    ]


def after_decide(state: State) -> str:
    if state.get("failed"):
        return "respond"
    if "tool_calls" in state["messages"][-1]:
        return "run_tools"
    if problem_with(state):
        return "retract" if state.get("corrected") else "correct"
    return "respond"


def problem_with(state: State) -> str | None:
    turn = state["turn"]
    said = [message["content"] for message in [state["messages"][0], *turn.history]]
    results = [step["result"] for step in state["toolbox"].trace]
    known = "\n".join([*said, turn.message, *results])
    return false_claim(state["text"], state["toolbox"], known)


async def correct(state: State) -> State:
    problem = problem_with(state)
    logger.info("Reply sent back: %s", problem)
    note = {"role": "user", "content": f"[Note from Twiggy's code, not the user] {problem}"}
    return {"messages": [*state["messages"], note], "corrected": True}


async def retract(state: State) -> State:
    if state["toolbox"].cart_changed:
        return {"text": "I changed your cart."}  # the preview that follows says to what
    return {"text": "Sorry, I got mixed up there. Could you say that another way?"}


async def run_tools(state: State) -> State:
    turn, toolbox = state["turn"], state["toolbox"]
    results = []
    for call in state["messages"][-1]["tool_calls"]:
        name = call["function"]["name"]
        try:
            arguments = json.loads(call["function"]["arguments"] or "{}")
        except json.JSONDecodeError:
            arguments = None
        if not isinstance(arguments, dict):
            content = "The arguments were not a JSON object. Try again."
        elif name == "ask_user":
            content = why_not_ask(
                arguments.get("reason", ""),
                turn.asked_last_turn,
                bool(toolbox.cart.get("items")),
                toolbox.cart_changed,
            )
            if content is None:
                return {"text": one_question(arguments.get("question", "")), "asked": True}
        elif name not in {tool["function"]["name"] for tool in toolbox.for_model()}:
            content = "There is no such tool."
        elif toolbox.is_substitute(arguments.get("dish_id", ""), turn.message):
            content = (
                "Not added. The restaurant the user named does not exist, and this one only has a "
                "similar name. Say so and ask if it is fine."
            )
        elif len(toolbox.trace) >= settings.max_tool_calls:
            content = "Too many tool calls this turn. Answer with what you have."
        else:
            content = compact(name, await toolbox.call(name, arguments))
        results.append({"role": "tool", "tool_call_id": call["id"], "content": content})
    return {"messages": [*state["messages"], *results]}


def after_tools(state: State) -> str:
    return "respond" if state.get("asked") else "decide"


async def respond(state: State) -> State:
    """A changed cart always ends in a preview, whether or not the model asked for one."""
    toolbox = state["toolbox"]
    text = state["text"].strip()
    changed = toolbox.cart_changed or state.get("wants_preview")
    if changed and toolbox.preview is None and toolbox.cart.get("items"):
        result = await toolbox.call("preview_order", {})
        if "error" in result:
            text += f"\n\nThis cart cannot be ordered yet: {result['error']['message']}"
    if toolbox.preview:
        text += "\n\n" + preview_text(toolbox.preview)
        get_stream_writer()({"type": "preview", "preview": toolbox.preview})
    return {"text": text.strip()}


def preview_text(preview: dict) -> str:
    """Written by code, so the numbers the user agrees to are always the real ones."""
    items = ", ".join(f"{item['quantity']} x {item['name']}" for item in preview["items"])
    lines = [
        f"{items} from {preview['restaurant']['name']}: ₹{preview['total']}, about "
        f"{preview['eta_minutes']} minutes, to {preview['delivery_address']}."
    ]
    if preview["over_budget_by"]:
        lines.append(f"This is ₹{preview['over_budget_by']} above your usual budget.")
    if preview["requires_reconfirmation"]:
        lines.append(f"Above ₹{settings.reconfirm_above} I will ask you a second time.")
    lines.append("Shall I order it? Say yes to confirm.")
    return " ".join(lines)


def build_graph():
    graph = StateGraph(State)
    nodes = (load_context, confirm, decline, refresh, decide, run_tools, correct, retract, respond)
    for node in nodes:
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "load_context")
    graph.add_conditional_edges("load_context", gate, ["confirm", "decline", "refresh", "decide"])
    graph.add_conditional_edges(
        "decide", after_decide, ["run_tools", "correct", "retract", "respond"]
    )
    graph.add_edge("correct", "decide")
    graph.add_conditional_edges("run_tools", after_tools, ["decide", "respond"])
    for node in ("confirm", "decline", "refresh", "retract"):
        graph.add_edge(node, "respond")
    graph.add_edge("respond", END)
    return graph.compile()


GRAPH = build_graph()
