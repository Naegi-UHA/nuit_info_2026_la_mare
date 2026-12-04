"""Petites fonctions de texte partagées par les règles."""

import re
import unicodedata

from backend.tools import spelling


HESITATIONS = re.compile(
    r"\b(?:euh+|heu+|bah|ben|hum+|hmm+|(?:je |j'|j|ch)?sais pas|chai pas"
    r"|chépa|aucune idée|jsp)\b|(?:^|[,.…] *)(?:en)?fin\b|\.\.\.|…"
)


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("’", "'").lower()


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", normalize(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    return re.findall(r"\w+(?:['\-]\w+)*", normalize(text))


def is_hesitant(text: str) -> bool:
    return bool(HESITATIONS.search(normalize(text)))


def is_casual(text: str) -> bool:
    return is_hesitant(text) or bool(spelling.find_slang(text))


def contains_any(text: str, phrases: tuple[str, ...]) -> str | None:
    normalized = normalize(text)
    for phrase in phrases:
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", normalized):
            return phrase
    return None


def quote(text: str, limit: int = 50) -> str:
    """Citation coupée au mot entier, avec « … »."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[: limit + 1]
    cut = head.rsplit(" ", 1)[0] if " " in head else text[:limit]
    return cut.rstrip(" ,;:.!?") + "…"
