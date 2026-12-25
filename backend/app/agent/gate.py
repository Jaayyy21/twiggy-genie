"""The confirmation gate: plain code decides whether a message is a yes. The model has no
place_order tool, so nothing it writes or reads can place an order."""

import re
import unicodedata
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
    "hai", "kar", "karo", "kardo", "genie", "🙏", "😊", "🙂",
}  # fmt: skip


def is_only(message: str, meaning: set[str]) -> bool:
    """True if at least one word has this meaning and every other word is merely polite. So
    "yes, but make it two" is not a yes, because of "but", "make" and "two"."""
    if "?" in message:
        return False
    words = words_of(message)
    return any(word in meaning for word in words) and all(
        word in meaning | POLITE_WORDS for word in words
    )


def words_of(message: str) -> list[str]:
    """Punctuation is dropped. Every emoji stays and is a word of its own, so 👎 is an unknown word
    and "ok 👎" is not a yes."""
    text = ""
    for letter in message.lower():
        kind = unicodedata.category(letter)
        if kind == "So":
            text += f" {letter} "
        elif kind[0] in "LMN" or letter.isspace():
            text += letter
    return text.replace("\ufe0f", "").split()


def is_yes(message: str) -> bool:
    words = words_of(message)
    laughing = words.count("ha") > 1  # one "ha" is a Hinglish yes, "ha ha" is not
    return is_only(message, YES_WORDS) and not laughing


def is_no(message: str) -> bool:
    # "actually" announces a change of mind, so it fits a no but never a yes.
    return is_only(re.sub(r"\bactually\b", "", message, flags=re.I), NO_WORDS)


def next_step(
    message: str, confirm_id: str | None, pending_id: str | None
) -> Literal["confirm", "decline", "refresh", "decide"]:
    """pending_id is the preview shown in the assistant's last turn, if there was one."""
    if confirm_id:
        return "confirm" if confirm_id == pending_id else "refresh"
    if pending_id and is_yes(message):
        return "confirm"
    if pending_id and is_no(message):
        return "decline"
    return "decide"
