"""Verdict toujours tranché (HUMAIN ou IA), avec P(IA), certitude et doutes.

Le label, le % et la certitude viennent de judge() ; le LLM ne fait que rédiger.
"""

from dataclasses import dataclass
import re
from typing import Sequence

from backend.game.session import GameSession
from backend.scoring.judge import Clue, Judgement, judge
from backend.scoring.settings import load_weights
from backend.tools.base import Signal


@dataclass(frozen=True)
class Verdict:
    label: str  # « HUMAIN » ou « IA »
    suspicion_percent: int  # P(IA) en %
    confidence_percent: int
    evidence: tuple[str, ...]
    uncertainty: str  # ce qui me fait douter
    what_would_change_my_mind: str
    counter_evidence: tuple[str, ...] = ()
    conclusion: str = ""
    explanation: str = ""  # ce qui pèse contre ce verdict
    path: tuple[str, ...] = ()
    families: int = 0  # familles informatives observées (sur 8)
    certainty: str = "je penche pour"  # « presque sûr », « assez sûr », « je penche pour »


def all_signals(session: GameSession, session_signals: Sequence[Signal]) -> list[Signal]:
    per_turn = [
        signal.model_copy(update={"evidence": f"Tour {record.number} : {signal.evidence}"})
        for record in session.answers
        for signal in record.signals
        if not signal.abstain
    ]
    return [*per_turn, *session_signals]


_LEVEL_NAMES = ("indice faible", "indice moyen", "preuve forte", "preuve irréfutable")


def _lines(clues: tuple[Clue, ...], limit: int) -> tuple[str, ...]:
    lines = dict.fromkeys(f"[{_LEVEL_NAMES[clue.level]}] {clue.signal.evidence}" for clue in clues)
    return tuple(lines)[:limit]


def _against(result: Judgement) -> str:
    """Ce qui pèse contre le verdict rendu (calculé, jamais inventé)."""
    other = result.human_clues if result.label == "IA" else result.ai_clues
    if other:
        best = other[0].signal.evidence.rstrip(".")
        more = f", et {len(other) - 1} autre(s) indice(s)" if len(other) > 1 else ""
        return f"Ce qui pèse contre ce verdict : {best}{more}."
    if result.label == "HUMAIN":
        return ("Ce qui pèse contre ce verdict : rien de concret, mais une IA bien "
                "déguisée ne laisse pas forcément de trace.")
    return ("Ce qui pèse contre ce verdict : aucune contre-preuve humaine, mais un humain "
            "peut aussi coller un texte.")


def _doubt(result: Judgement) -> str:
    names = {c.signal.name for c in (*result.ai_clues, *result.human_clues)}
    if result.certainty == "je penche pour":
        return "Les indices sont maigres : je tranche, mais de justesse."
    if names & {"troll_repeated", "evasion_humor", "crude_language"} and result.label == "IA":
        return "Ton humour me trouble : c'est un réflexe très humain."
    if result.label == "HUMAIN":
        return "Un indice de style n'est pas une preuve : une IA peut imiter le désordre."
    return "Un humain pressé peut aussi coller un texte tout prêt."


_TIPPING_POINT = {
    "IA": "Il aurait fallu qu'aucune trace nette n'apparaisse (langage d'IA, réponse "
          "collée) et que des réflexes humains, humour ou esquive, prennent le dessus.",
    "HUMAIN": "Il m'aurait fallu une trace nette : langage d'IA explicite, réponse collée "
              "entre accents graves, ou deux preuves fortes de natures différentes.",
}
_CONCLUSIONS = {
    "IA": "Dossier bouclé : je crois qu'une IA tient la plume.",
    "HUMAIN": "Dossier classé : je te crois de chair et d'os.",
}
# Le LLM ne doit pas répéter l'en-tête « Verdict : X – … ».
_REPEATED_LABEL = re.compile(
    r"^\s*(?:le\s+)?verdict\s*(?:est\s*)?:?\s*(?:IA|HUMAIN|IND[ÉE]TERMIN[ÉE])?\s*(?:[–—:,-]\s*)?",
    re.IGNORECASE,
)


def clean_conclusion(text: str, label: str) -> str | None:
    """Retire l'en-tête répété ; refuse un texte qui contredit le verdict."""
    cleaned = _REPEATED_LABEL.sub("", text).strip()
    if not cleaned or re.search(r"ind[ée]termin", text, re.IGNORECASE):
        return None
    opposite = "HUMAIN" if label == "IA" else "IA"
    if re.search(rf"\bverdict\b[^.]*\b{opposite}\b", cleaned):
        return None
    return cleaned[0].upper() + cleaned[1:]


def create_verdict(session: GameSession, session_signals: Sequence[Signal] = ()) -> Verdict:
    rules = load_weights()["verdict"]
    result: Judgement = judge(all_signals(session, session_signals))
    return Verdict(
        label=result.label,
        suspicion_percent=round(result.suspicion * 100),
        confidence_percent=round(result.confidence * 100),
        evidence=_lines(result.ai_clues, rules["preuves_affichees"]),
        counter_evidence=_lines(result.human_clues, rules["contre_preuves_affichees"]),
        explanation=_against(result),
        uncertainty=_doubt(result),
        what_would_change_my_mind=_TIPPING_POINT[result.label],
        conclusion=_CONCLUSIONS[result.label],
        families=result.families,
        certainty=result.certainty,
    )
