"""Ask versus act. The model proposes a question with a reason; this code decides if it may.

Act when there is a dish, a cuisine or any usable limit (spicy, dessert, Jain lunch).
Ask one question only when nothing usable was given, or when the request points at something that
is not there ("make it two" with an empty cart). Never ask twice in a row."""

ASK_TOOL = {
    "type": "function",
    "function": {
        "name": "ask_user",
        "description": (
            "Ask the user one short question and end the turn. Only for a request with nothing "
            "to search for ('something nice') or one that points at a dish when there is none "
            "('make it two' with an empty cart). Never ask about diet, allergens, city, address "
            "or budget: they are known."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "reason": {"type": "string", "enum": ["nothing_usable", "missing_target"]},
            },
            "required": ["question", "reason"],
        },
    },
}


def why_not_ask(
    reason: str, asked_last_turn: bool, cart_has_items: bool, cart_changed: bool
) -> str | None:
    """None if the question is allowed. Otherwise the instruction the model gets back."""
    if asked_last_turn:
        return "You already asked last turn. Pick a sensible default, act, and say what you chose."
    if cart_changed:
        return "You already changed the cart. Finish without a question."
    if reason == "missing_target" and cart_has_items:
        return "The cart has dishes, so the request is about them. Act on the cart."
    return None


def one_question(text: str) -> str:
    """Keep only the first question, in case the model wrote several."""
    first, mark, _ = text.strip().partition("?")
    return first + "?" if mark else first
