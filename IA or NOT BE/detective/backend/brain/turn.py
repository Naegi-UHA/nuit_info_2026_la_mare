"""Sortie structurée du cerveau, avec repli si le JSON est invalide."""

import json
import re

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


FALLBACK_LINE = "Mon carnet a bavé, on reprend : cite un truc que tu vois là, 5 mots max."


class DetectiveTurn(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", str_strip_whitespace=True)

    replique: str = Field(min_length=1)
    piege: str | None = None
    contrainte: str | None = None
    detail_plante: str | None = None
    rappel_de: str | None = None
    attendu: str | None = None
    delai: str | None = None
    hypothese: str | None = None

    @field_validator(
        "piege", "contrainte", "detail_plante", "rappel_de", "attendu", "delai",
        "hypothese", mode="before",
    )
    @classmethod
    def _optional_text(cls, value: object) -> str | None:
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
        if not isinstance(value, str) or value.strip().lower() in {"", "null", "none"}:
            return None
        return value


def extract_json(raw: str) -> dict[str, object] | None:
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def parse_turn(raw: str) -> tuple[DetectiveTurn, bool]:
    """Renvoie (tour, JSON valide). Ne lève jamais : le jeu continue."""
    data = extract_json(raw)
    if data is not None:
        try:
            return DetectiveTurn.model_validate(data), True
        except ValidationError:
            pass
    match = re.search(r'"replique"\s*:\s*("(?:[^"\\]|\\.)*")', raw)
    if match:
        try:
            text = json.loads(match.group(1)).strip()
        except json.JSONDecodeError:
            text = ""
        if text:
            return DetectiveTurn(replique=text), False
    plain = raw.strip()
    if plain and not plain.startswith(("{", "[", "```")):
        return DetectiveTurn(replique=plain), False
    return DetectiveTurn(replique=FALLBACK_LINE, piege="rapidite", contrainte="max_mots:5"), False
