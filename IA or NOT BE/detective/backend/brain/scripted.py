"""Mode préécrit : un détective sans LLM, qui renvoie le même JSON que l'API."""

from functools import lru_cache
import json
import random
from typing import Any

import yaml

from backend.config import PROJECT_ROOT
from backend.tools.text import is_hesitant, words
from backend.tools.trap_checks import check_constraint


QUESTIONS_PATH = PROJECT_ROOT / "data" / "trap_questions.yaml"
SHORT_ANSWER_WORDS = 5
LONG_ANSWER_WORDS = 25


@lru_cache(maxsize=1)
def load_questions() -> dict[str, Any]:
    return yaml.safe_load(QUESTIONS_PATH.read_text(encoding="utf-8"))


def _situation(answer: dict[str, Any]) -> str:
    text = str(answer.get("text", ""))
    rule = answer.get("contrainte")
    if rule:
        respected = check_constraint(rule, text)
        if respected is not None:
            return "contrainte_respectee" if respected else "contrainte_ratee"
    if is_hesitant(text):
        return "hesitation"
    if len(words(text)) <= SHORT_ANSWER_WORDS:
        return "reponse_courte"
    if len(words(text)) >= LONG_ANSWER_WORDS:
        return "reponse_longue"
    return "generique"


class ScriptedBrain:
    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._used: set[str] = set()

    def _pick(self, options: list[Any]) -> Any:
        """Au hasard, sans répéter tant qu'il reste du neuf."""
        fresh = [o for o in options if str(o) not in self._used] or options
        choice = self._rng.choice(fresh)
        self._used.add(str(choice))
        return choice

    def generate_message(self, context: dict[str, Any]) -> str:
        book = load_questions()
        if context.get("phase") == "opening":
            start = self._pick(book["ouvertures"])
            return json.dumps(  # le programme ajoute la question d'étalon
                {"replique": start["replique"], "detail_plante": start["detail"]},
                ensure_ascii=False,
            )
        trap = (context.get("enquete") or {}).get("trap_id", "opinion")
        question = self._pick(book["pieges"].get(trap) or book["pieges"]["opinion"])
        expected = None
        if isinstance(question, dict):
            question, expected = question["question"], question["attendu"]
        answers = context.get("answers") or []
        if answers:
            pique = self._pick(book["piques"][_situation(answers[-1])])
            question = f"{pique} {question}"
        return json.dumps({"replique": question, "attendu": expected}, ensure_ascii=False)
