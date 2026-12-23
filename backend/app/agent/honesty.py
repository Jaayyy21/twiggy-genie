"""Catches the worst thing a reply can get wrong: saying something was done when it was not."""

import re

from app.agent.toolbox import Toolbox

SAYS_ADDED = re.compile(r"\b(i|have|has|been|i've)\s+(\w+\s+)?added\b|\badd kar di", re.I)
SAYS_ORDERED = re.compile(
    r"\border (is|has been|was) placed\b|\bi('ve| have)? (placed|ordered)\b", re.I
)


def false_claim(text: str, toolbox: Toolbox) -> str | None:
    """What is wrong with this reply, written as an instruction to the model, or None. It knows
    common English and Hinglish wordings, so it can miss some. The cart panel and the preview
    are always drawn from real data."""
    if SAYS_ADDED.search(text) and not toolbox.cart_changed:
        return (
            "Your reply says a dish was added, but the cart did not change in this turn. Do not "
            "change it now. Write the reply again and offer the dish as a question."
        )
    if SAYS_ORDERED.search(text):
        return "Nothing was ordered in this turn, and you cannot order. Write the reply again."
    return None
