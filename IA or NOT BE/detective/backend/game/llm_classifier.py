"""Humour, troll, insolence : règles d'abord, LLM en secours.

RETIRÉ DU JEU le 04/12 : remplacé par le juge de contenu (game/content_judge.py).
Conservé pour l'historique et ses tests ; plus aucun appel pendant une partie.

Le LLM ne peut AJOUTER qu'un indice HUMAIN (étiquette HUMOUR). Toute autre
étiquette, ou une réponse invalide, vaut AMBIGU : poids nul, jamais « IA ».
"""

from typing import Any, Sequence

from backend.brain.turn import extract_json
from backend.game.error_log import log_error
from backend.game.session import AnswerRecord
from backend.tools.base import Signal
from backend.tools.emit import emit, threshold, turns
from backend.tools.evasion import evasion_turns
from backend.tools.text import quote


HUMAN_LABELS = {"HUMOUR", "TROLL", "INSOLENCE"}


def ask_llm(brain: Any, records: Sequence[AnswerRecord], known: set[int]) -> dict[int, str]:
    """Tours que le LLM classe HUMOUR, parmi ceux que les règles n'ont pas reconnus."""
    classify = getattr(brain, "classify_answers", None)
    items = [
        {"tour": r.number, "question": quote(r.question, 200), "reponse": quote(r.text, 300)}
        for r in records
        if r.number not in known and r.number > 1 and len(r.text.split()) <= 30
    ]  # au-delà de 30 mots, jamais de l'humour (règle) : inutile de payer l'appel
    if classify is None or not items:
        return {}
    try:
        data = extract_json(classify({"reponses": items})) or {}
    except Exception as error:  # secours seulement : une panne ne change rien
        log_error("classification par le LLM", error)
        return {}
    allowed = {item["tour"] for item in items}
    found: dict[int, str] = {}
    for entry in data.get("tours", []) if isinstance(data.get("tours"), list) else []:
        if not isinstance(entry, dict):
            continue
        number, label = entry.get("tour"), str(entry.get("etiquette", "")).upper()
        if isinstance(number, int) and number in allowed and label in HUMAN_LABELS:
            found[number] = str(entry.get("raison") or "humour")[:40]
    return found


def classify_humour(records: Sequence[AnswerRecord], brain: Any = None) -> dict[int, str]:
    """Étiquettes HUMOUR du LLM, seulement là où les règles ont rendu AMBIGU.

    Sortie non déterministe : elle est enregistrée dans la partie (llm_labels)
    et réutilisée telle quelle au rejeu.
    """
    if brain is None:
        return {}
    return ask_llm(brain, records, set(evasion_turns(records)))


def troll_signals(records: Sequence[AnswerRecord], by_llm: dict[int, str]) -> list[Signal]:
    """Signal TROLL de fin de partie : règles + étiquettes LLM. 2 tours ou plus : forte."""
    by_rules = evasion_turns(records)
    by_llm = {n: r for n, r in by_llm.items() if n not in by_rules}
    if not by_llm:
        return []  # les règles seules sont déjà comptées par evasion_checks
    numbers = sorted({*by_rules, *by_llm})
    quoted = ", ".join(
        dict.fromkeys([f"« {w} »" for w in by_rules.values()] + [f"« {w} »" for w in by_llm.values()])
    )
    evidence = f"Humour, troll ou insolence ({turns(numbers)}) : {quoted}."
    if len(numbers) >= threshold("troll_tours_min"):
        return [emit("troll_repeated", evidence)]
    return [emit("evasion_humor", evidence)]
