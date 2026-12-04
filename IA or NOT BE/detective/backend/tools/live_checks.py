"""Capteurs rapides : collage, débit, markdown et rupture avec l'étalon.

Même interface que les autres outils : des Signal à partir des réponses reçues.
"""

import re
from statistics import mean, median
from typing import Sequence

from backend.game.session import AnswerRecord
from backend.tools.base import Signal
from backend.tools.emit import emit, threshold, turns
from backend.tools.emoji import layout_emoji
from backend.tools.text import is_casual, words


_MARKDOWN = re.compile(r"\*\*[^*]+\*\*|(?:^|\n)#{1,4} |```|(?:^|\n)\s*(?:[-*]|\d+\.) \S")


def _speed(record: AnswerRecord) -> float | None:
    """Débit apparent : caractères par seconde, lecture de la question comprise."""
    if not record.response_seconds:
        return None
    return len(record.raw_text or record.text) / record.response_seconds


def _is_clean(record: AnswerRecord) -> bool:
    text = record.text.strip()
    return text[:1].isupper() and text[-1:] in ".!?" and not is_casual(text)


def pasted_block(records: Sequence[AnswerRecord]) -> list[Signal]:
    pasted = [r for r in records if r.line_count >= threshold("collage_lignes_min")]
    if not pasted:
        return []
    detail = ", ".join(f"{r.line_count} lignes au tour {r.number}" for r in pasted)
    return [emit("pasted_block", f"Texte arrivé d'un bloc ({detail}).", len(pasted) / len(records))]


def typing_burst(records: Sequence[AnswerRecord]) -> list[Signal]:
    fast = [
        r.number for r in records
        if (_speed(r) or 0) >= threshold("debit_rafale")
        and len(r.text) >= threshold("debit_longueur_min")
    ]
    if not fast:
        return []
    return [emit("typing_burst", f"Débit trop rapide pour des doigts ({turns(fast)}).", len(fast) / len(records))]


def markdown(records: Sequence[AnswerRecord]) -> list[Signal]:
    found = [
        r.number for r in records
        if _MARKDOWN.search(r.raw_text or r.text) or layout_emoji(r.raw_text or r.text)
    ]
    if not found:
        return []
    return [emit("markdown", f"Mise en forme markdown ({turns(found)}).", len(found) / len(records))]


def rupture(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Changement de source : chaque réponse contre l'étalon et les précédentes.

    Seules les ruptures vers « propre, long, d'un bloc » comptent : devenir
    court et brouillon n'est jamais un indice d'IA.
    """
    broken: list[int] = []
    reasons: dict[str, None] = {}
    before: list[AnswerRecord] = []
    for record in records:
        # Les réponses déjà en rupture ne déplacent pas la référence.
        reference = [r for r in before if r.number not in broken]
        count = len(words(record.text))
        if reference and count >= threshold("rupture_mots_min"):
            found = []
            usual = mean(len(words(r.text)) for r in reference)
            if count >= usual * threshold("rupture_facteur_longueur"):
                found.append("longueur qui explose")
            if _is_clean(record) and not any(_is_clean(r) for r in reference):
                found.append("style soudain impeccable")
            speeds = [s for r in reference if (s := _speed(r))]
            speed = _speed(record)
            if (
                speeds and speed and speed >= threshold("rupture_debit_min")
                and speed >= median(speeds) * threshold("rupture_facteur_debit")
            ):
                found.append("débit qui explose")
            if record.line_count > 1 and all(r.line_count == 1 for r in reference):
                found.append("plusieurs lignes d'un coup")
            if len(found) >= threshold("rupture_criteres_min"):
                broken.append(record.number)
                reasons.update(dict.fromkeys(found))
        before.append(record)
    if not broken:
        return []
    return [emit(
        "rupture", f"Rupture avec l'étalon ({turns(broken)}) : {', '.join(reasons)}.",
        len(broken) / len(records),
    )]
