"""Juge de contenu LLM en fin de partie (un seul appel, à la place du classifieur d'humour).

Indice du canal CONTENU, falsifiable par une persona : coût nul des deux côtés,
donc borné par le mélange (conception.md 3.2). Par défaut il NE VOTE PAS
(mission, section 3 : « le LLM n'intervient jamais dans une décision »).
Il vote seulement si weights.yaml bayes.juge_llm_vote vaut true.

Sortie non déterministe : enregistrée dans la partie (« juge_contenu ») et
relue telle quelle au rejeu.
"""

from typing import Any, Sequence

from backend.brain.turn import extract_json
from backend.game.error_log import log_error
from backend.game.session import AnswerRecord
from backend.tools.base import Signal
from backend.tools.text import quote


def juge_contenu(records: Sequence[AnswerRecord], brain: Any = None) -> dict[str, Any] | None:
    ask = getattr(brain, "classify_answers", None)
    if ask is None or not records:
        return None
    conversation = [
        {"detective": quote(r.question, 160), "visiteur": quote(r.text, 300)} for r in records
    ]
    try:
        data = extract_json(ask({"conversation": conversation})) or {}
        p = float(data["p_ia"]) / 100
    except Exception as error:  # panne ou quota : le juge s'abstient
        log_error("juge de contenu", error)
        return None
    return {"p_ia": min(1.0, max(0.0, p)), "raison": str(data.get("raison") or "")[:120]}


def juge_signal(result: dict[str, Any] | None) -> list[Signal]:
    if not result:
        return []
    p = float(result["p_ia"])
    return [Signal(
        name="juge_llm", score=p, confidence=0.5,
        evidence=f"Juge de contenu (LLM) : P(IA) = {p:.0%} ({result.get('raison') or 'sans raison'}).",
    )]
