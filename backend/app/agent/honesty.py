"""Catches the worst things a reply can get wrong: saying something that is not true, or saying it
in letters the user did not use.

It works on wording, so it can miss some. The cart panel, the preview and the order card are always
drawn from real data."""

import re

from app.agent.toolbox import Toolbox

SAYS_ADDED = re.compile(r"\b(i|have|has|been|i've)\s+(\w+\s+)?added\b|\badd kar di", re.I)
I_ORDERED = re.compile(r"\bi('ve| have)? (just )?(placed|ordered)\b", re.I)
ORDER_IS_PLACED = re.compile(r"\border (is|has been|was) placed\b", re.I)
SAYS_CANCELLED = re.compile(
    r"(?<!not )(?<!n't )(?<!be )(?<!not been )(?<!n't been )\bcancell?ed\b"
    r"|\bcancel (kar di|ho ga)",
    re.I,
)
PRICE = re.compile(r"(?:₹|\brs\.?)\s?(\d+)", re.I)


def wrong_alphabet(text: str, message: str) -> str | None:
    """Hindi or Chinese letters in reply to a message in Latin letters."""

    def foreign(words: str) -> bool:
        return any(letter.isalpha() and letter > "\u024f" for letter in words)

    if foreign(text) and not foreign(message):
        return "Write the reply again in the language of the user's message, in Latin letters."
    return None


def false_claim(text: str, toolbox: Toolbox, known: str) -> str | None:
    """What is wrong with this reply, written as an instruction to the model, or None.
    `known` is everything the model was given: prompt, earlier messages and tool results."""
    done = {step["tool"] for step in toolbox.trace if step["ok"]}
    if SAYS_ADDED.search(text) and not toolbox.cart_changed:
        return (
            "Your reply says a dish was added, but the cart did not change in this turn. Do not "
            "change it now. Write the reply again and offer the dish as a question."
        )
    # "Your order has been placed" is a true answer to "where is my order?". With dishes in the
    # cart it could be read as being about them, so then it is not accepted.
    about_an_earlier_order = "track_order" in done and not toolbox.cart.get("items")
    if I_ORDERED.search(text) or (ORDER_IS_PLACED.search(text) and not about_an_earlier_order):
        return (
            "Nothing was ordered in this turn, and you cannot order. If the user asks about an "
            "earlier order, call track_order and tell its status. Write the reply again."
        )
    if SAYS_CANCELLED.search(text) and "cancel_order" not in done:
        return (
            "Your reply says an order was cancelled, but cancel_order did not do that in this "
            "turn. If the user asked to cancel, call cancel_order now. Otherwise write the reply "
            "again without that."
        )
    known_numbers = set(re.findall(r"\d+", known.replace(",", "")))
    for price in PRICE.findall(text.replace(",", "")):
        if price not in known_numbers:
            return (
                f"₹{price} is in no tool result. Name only dishes, restaurants and prices that a "
                "tool returned. Search again if you need one, or offer a cuisine without a price."
            )
    return None
