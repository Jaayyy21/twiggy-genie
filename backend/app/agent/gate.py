"""The confirmation gate: plain code decides whether a message is a yes. The model has no
place_order tool, so nothing it writes or reads can place an order."""

import re
from typing import Literal

YES_WORDS = {
    "yes", "y", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "place",
    "order", "go", "ahead", "proceed", "haan", "haanji", "han", "ha", "theek", "thik", "done", "👍",
    "हाँ", "हां",
}  # fmt: skip
NO_WORDS = {"no", "n", "nope", "nah", "cancel", "stop", "dont", "nahi", "nahin", "mat", "नहीं"}
# Words that may come with a yes or a no and do not change its meaning.
POLITE_WORDS = {
    "please", "thanks", "thank", "you", "it", "the", "this", "that", "order", "now", "do", "ji",
    "hai", "kar", "karo", "kardo", "actually", "genie",
}  # fmt: skip


def is_only(message: str, meaning: set[str]) -> bool:
    """True if at least one word has this meaning and every other word is merely polite. So
    "yes, but make it two" is not a yes, because of "but", "make" and "two"."""
    if "?" in message:
        return False
    words = re.sub(r"[^\w\s👍ािीुूेैोौंँ]", "", message.lower()).split()
    return any(word in meaning for word in words) and all(
        word in meaning | POLITE_WORDS for word in words
    )


def next_step(
    message: str, confirm_id: str | None, pending_id: str | None
) -> Literal["confirm", "decline", "refresh", "decide"]:
    """pending_id is the preview shown in the assistant's last turn, if there was one."""
    if confirm_id:
        return "confirm" if confirm_id == pending_id else "refresh"
    if pending_id and is_only(message, YES_WORDS):
        return "confirm"
    if pending_id and is_only(message, NO_WORDS):
        return "decline"
    return "decide"
