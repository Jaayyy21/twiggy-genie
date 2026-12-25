"""Ask versus act. If every word of a request is vague, code makes the model ask. Otherwise the
model may propose a question with a reason, and code decides if it is allowed.

Act when there is a dish, a cuisine or any usable limit (spicy, dessert, Jain lunch).
Ask one question only when nothing usable was given, or when the request points at something that
is not there ("make it two" with an empty cart). Never ask twice in a row."""

import re

from app.vocabulary import DIETS_BY_STRICTNESS

# Words that say nothing about which food. Hinglish included.
VAGUE_WORDS = set(
    "a an the i am im me my we us you to for of and is it some something anything nice good tasty "
    "yummy great best food eat eating meal hungry order get give find want like need please hi "
    "hello hey today now genie can could would will d "
    "kuch bhi accha acha achha khana khane ka ki hai do de dedo mujhe chahiye bhookh lagi khilao "
    "mangwao batao".split()
)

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
                "extra_allergens": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Allergens the user mentioned, if any",
                },
                "stricter_diet": {
                    "type": "string",
                    "enum": list(DIETS_BY_STRICTNESS),
                    "description": "A stricter diet the user mentioned, if any",
                },
            },
            "required": ["question", "reason"],
        },
    },
}


def says_nothing_usable(message: str) -> bool:
    """True if every word is vague. One real word, such as "spicy" or "lunch", is enough to act."""
    words = re.sub(r"[^\w\s]", "", message.lower()).split()
    return bool(words) and all(word in VAGUE_WORDS for word in words)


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
