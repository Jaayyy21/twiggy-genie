"""Restaurant and dish names are free text from outside, so they are cleaned before anything
reads them. Descriptions are never cleaned or sent to a model at all: they stay in the database."""

import re
import unicodedata

MAX_NAME_LENGTH = 60


def clean_name(raw: str) -> str:
    """Plain letters, digits and simple punctuation on one short line."""
    text = unicodedata.normalize("NFKC", raw)
    # Categories starting with "C" are control and invisible characters (zero width, text
    # direction, tag characters). Turning them into spaces keeps the words around them apart.
    text = "".join(" " if unicodedata.category(char)[0] == "C" else char for char in text)
    text = re.sub(r"<[^>]*>", " ", text)  # whole tags first, then any leftover markup
    text = re.sub(r"[<>{}\[\]`*#|\\_~=]", " ", text)
    text = " ".join(text.split())
    return text[:MAX_NAME_LENGTH].rstrip()
