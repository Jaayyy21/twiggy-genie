"""Catches the worst thing a reply can get wrong: saying something that is not true.

It works on wording, so it can miss some. The cart panel, the preview and the order card are always
drawn from real data."""

import re

from app.agent.toolbox import Toolbox

SAYS_ADDED = re.compile(r"\b(i|have|has|been|i've)\s+(\w+\s+)?added\b|\badd kar di", re.I)
SAYS_ORDERED = re.compile(
    r"\border (is|has been|was) placed\b|\bi('ve| have)? (placed|ordered)\b", re.I
)
SAYS_CANCELLED = re.compile(
    r"(?<!not )(?<!be )(?<!not been )\bcancell?ed\b|\bcancel (kar di|ho ga)", re.I
)
PRICE = re.compile(r"(?:₹|\brs\.?)\s?(\d+)", re.I)


def false_claim(text: str, toolbox: Toolbox, known: str) -> str | None:
    """What is wrong with this reply, written as an instruction to the model, or None.
    `known` is everything the model was given: prompt, earlier messages and tool results."""
    done = {step["tool"] for step in toolbox.trace if step["ok"]}
    if SAYS_ADDED.search(text) and not toolbox.cart_changed:
        return (
            "Your reply says a dish was added, but the cart did not change in this turn. Do not "
            "change it now. Write the reply again and offer the dish as a question."
        )
    if SAYS_ORDERED.search(text):
        return "Nothing was ordered in this turn, and you cannot order. Write the reply again."
    if SAYS_CANCELLED.search(text) and not done & {"cancel_order", "track_order"}:
        return (
            "Your reply says an order was cancelled, but no tool did or showed that in this turn. "
            "If the user asked to cancel, call cancel_order now. Otherwise write the reply again."
        )
    known_numbers = set(re.findall(r"\d+", known.replace(",", "")))
    for price in PRICE.findall(text.replace(",", "")):
        if price not in known_numbers:
            return (
                f"₹{price} is in no tool result. Name only dishes, restaurants and prices that a "
                "tool returned. Search again if you need one, or offer a cuisine without a price."
            )
    return None
