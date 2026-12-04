"""État d'enquête et sélection du piège suivant. Tout est calculé par le code."""

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
import random
import re
from typing import Any, Collection, Iterable, Sequence

import yaml

from backend.brain.scripted import load_questions
from backend.brain.turn import DetectiveTurn
from backend.config import PROJECT_ROOT
from backend.game.clock import event_active
from backend.game.session import AnswerRecord
from backend.game.style import CHRONO_WORDS, fix_grammar
from backend.scoring.judge import judge
from backend.tools.base import Signal
from backend.tools import spelling
from backend.tools.text import fold, is_casual, normalize
from backend.tools.trap_checks import check_recall


STRATEGY_PATH = PROJECT_ROOT / "data" / "trap_strategy.yaml"
FACTS_PATH = PROJECT_ROOT / "data" / "facts.yaml"
OPENING_TRAP = "etalon"
OPENING_INTRO = (
    "Inspecteur Léon, méfiant par métier. Je pose mon chapeau violet sur la table "
    "et j'ouvre ton dossier."
)
OPENING_DETAIL = "chapeau violet"
# Répliques qui dévoileraient la mécanique à une IA qui lit la question.
_REVEALS = re.compile(
    r"(?:test|piège|défi)\w* de (?:ta )?mémoire|test de mémoire|je (?:te )?(?:teste|vérifie)"
    r"|je (?:regarde|surveille|analyse|mesure|chronomètre) (?:tes|ton|ta)"
    r"|pour vérifier (?:si|que)|nuit de l.info|nuit de l'informatique|détails? d.un événement"
)


@lru_cache(maxsize=1)
def load_strategy() -> dict[str, Any]:
    return yaml.safe_load(STRATEGY_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_facts() -> dict[str, Any]:
    return yaml.safe_load(FACTS_PATH.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Lead:
    key: str
    name: str
    weight: float
    strength: str
    trigger: str


@dataclass(frozen=True)
class Choice:
    trap: str
    name: str
    lead: Lead
    forced: bool = False  # piège ancré imposé par la règle des deux


@dataclass(frozen=True)
class Investigation:
    suspicion: float
    leads: tuple[Lead, ...]
    used: tuple[str, ...]


_NOTHING = Lead("rien", "rien d'anormal", 0.0, "faible", "aucun indice marquant")


def investigate(records: Sequence[AnswerRecord], signals: Iterable[Signal]) -> Investigation:
    strategy = load_strategy()
    rules = strategy["regles"]
    judgement = judge(signals)
    leads = []
    messy = bool(records) and is_messy(records[-1].text)
    for key, spec in strategy["pistes"].items():
        if key == "style_propre" and messy:
            continue
        clues = [c for c in judgement.ai_clues if c.signal.name in spec["signaux"]]
        if not clues:
            continue
        weight = spec["priorite"] * sum(c.contribution for c in clues)
        strength = (
            "forte" if weight >= rules["force_forte"]
            else "moyenne" if weight >= rules["force_moyenne"]
            else "faible"
        )
        top = max(clues, key=lambda c: c.contribution)
        leads.append(Lead(key, spec["nom"], weight, strength, top.signal.evidence))
    leads.sort(key=lambda lead: lead.weight, reverse=True)
    used = tuple(r.turn["trap_id"] for r in records if r.turn.get("trap_id"))
    return Investigation(judgement.suspicion, tuple(leads), used)


def is_messy(text: str) -> bool:
    """Fautes, argot ou minuscule initiale : jamais « ton style est lisse »."""
    letters = [c for c in text if c.isalpha()]
    if letters and letters[0].islower():
        return True
    if is_casual(text):
        return True
    unknown = spelling.unknown_words(text)
    return bool(unknown and unknown[0])


def select_trap(
    leads: Sequence[Lead],
    used: Sequence[str],
    answers_received: int,
    planted_detail: bool,
    excluded: Collection[str] = (),
    last_words: int = 0,
) -> Choice:
    """Piège de la prochaine question. Jamais deux fois le même type ni groupe."""
    strategy = load_strategy()
    rules, traps = strategy["regles"], strategy["pieges"]
    used_types = {traps[key]["type"] for key in used if key in traps}
    used_groups = {traps[key].get("groupe") for key in used if key in traps} - {None}
    free = {
        key for key, trap in traps.items()
        if key not in used and key not in excluded
        and trap["type"] not in used_types
        and trap.get("groupe") not in used_groups
        and (trap.get("besoin") != "detail_plante" or planted_detail)
        and (trap.get("besoin") != "anecdote" or last_words >= 12)
    }
    checkpoints = rules["ancres_requis_apres_reponses"]
    anchored_used = sum(1 for key in used if traps.get(key, {}).get("ancre"))
    must_anchor = (
        answers_received in checkpoints
        and anchored_used <= checkpoints.index(answers_received)
    )
    if must_anchor:
        free = {key for key in free if traps[key].get("ancre")} or free

    ordered = [*leads, _NOTHING]
    confirming = answers_received in rules["confirmation_apres_reponses"] and bool(leads)

    def pick(lead: Lead, pool: set[str]) -> str | None:
        scores = strategy["pistes"][lead.key]["pieges"]
        candidates = [key for key in scores if key in pool]
        if not candidates:
            return None
        return max(candidates, key=lambda key: (scores[key], traps[key]["decisif"]))

    pools = [free]
    if confirming:
        pools.insert(0, {key for key in free if traps[key].get("fort")})
    for pool in pools:
        for lead in ordered:
            key = pick(lead, pool)
            if key:
                if must_anchor and lead is _NOTHING and leads:
                    return Choice(key, traps[key]["nom"], leads[0], forced=True)
                return Choice(key, traps[key]["nom"], lead)
    # Pistes épuisées : le piège libre le plus décisif.
    key = max(free or set(traps) - set(excluded), key=lambda item: traps[item]["decisif"])
    return Choice(key, traps[key]["nom"], _NOTHING)


def instruction(choice: Choice) -> dict[str, str]:
    """Ce que le code transmet au cerveau."""
    return {
        "trap_id": choice.trap,
        "piege": load_strategy()["pieges"][choice.trap]["type"],
        "consigne": load_strategy()["pieges"][choice.trap]["consigne"],
        "piste_visee": choice.lead.name,
        "indice_declencheur": choice.lead.trigger,
    }


def reveals_mechanics(line: str) -> bool:
    return bool(_REVEALS.search(normalize(line).replace("‑", "-")))


def _question_from_bank(turn: DetectiveTurn, kind: str, rng: random.Random) -> tuple[str, str]:
    """La question factuelle vient de la banque ; du LLM on ne garde que la réaction."""
    entry = rng.choice(load_facts()[kind])
    sentences = re.split(r"(?<=[.!?…])\s+", turn.replique)
    reaction = next(
        (s for s in sentences if "?" not in s and not CHRONO_WORDS.search(s)), ""
    )
    return f"{reaction} {entry['question']}".strip(), "|".join(entry["reponses"])


def intact(line: str, trap: dict[str, Any]) -> bool:
    """La reformulation du LLM contient-elle encore tout le piège ?"""
    if reveals_mechanics(line) or CHRONO_WORDS.search(line):
        return False
    if trap.get("interdit") and re.search(trap["interdit"], line, re.IGNORECASE):
        return False
    return all(re.search(p, line, re.IGNORECASE) for p in trap.get("exige", ()))


def enforce(
    turn: DetectiveTurn,
    choice: Choice,
    planted: str | None,
    rng: random.Random | None = None,
) -> DetectiveTurn:
    """Impose les métadonnées vérifiables ; remplace une réplique qui casse le piège."""
    trap = load_strategy()["pieges"][choice.trap]
    expected = recall = None
    if "banque" in trap:
        line, expected = _question_from_bank(turn, trap["banque"], rng or random.Random())
        off_target = False
    else:
        off_target = not intact(turn.replique, trap)
        if choice.trap == "memoire_rappel":
            precise = precise_recall(planted, turn.replique) if planted else None
            if precise:
                # Question sur un détail précis : « de quelle couleur était mon chapeau ? »
                (line, recall), off_target = precise, False
                return _turn(line, trap, turn, recall=recall)
            recall = turn.rappel_de or planted
            # Une question qui souffle la réponse annule le piège.
            off_target = off_target or recall is None or check_recall(recall, turn.replique)
        line = trap["secours"] if off_target else turn.replique
    return DetectiveTurn(
        replique=fix_grammar(line),
        piege=trap["type"],
        contrainte=trap.get("contrainte"),
        detail_plante=None if off_target else turn.detail_plante,
        rappel_de=recall,
        attendu=expected,
        hypothese=turn.hypothese,
    )


def _turn(line: str, trap: dict[str, Any], turn: DetectiveTurn, recall: str | None) -> DetectiveTurn:
    return DetectiveTurn(
        replique=fix_grammar(line), piege=trap["type"], contrainte=trap.get("contrainte"),
        rappel_de=recall, hypothese=turn.hypothese,
    )


_COLOURS = (
    "violet|violette|jaune|orange|rouge|bleu|bleue|vert|verte|rose|noir|noire|blanc|blanche|"
    "gris|grise|marron|turquoise|dore|doree|argente|argentee|beige|kaki|fuchsia"
)


def precise_recall(planted: str, llm_line: str) -> tuple[str, str] | None:
    """« chapeau violet » → (« …de quelle couleur était mon chapeau ? », « violet »)."""
    found = re.fullmatch(rf"\s*(?:(?:mon|ma|mes|le|la|un|une)\s+)?((?:[\w'-]+\s+){{1,3}})({_COLOURS})\s*", fold(planted))
    if not found:
        return None
    parts = planted.split()[:-1]
    if parts and fold(parts[0]) in {"mon", "ma", "mes", "le", "la", "un", "une"}:
        parts = parts[1:]
    noun = " ".join(parts)
    sentences = re.split(r"(?<=[.!?…])\s+", llm_line)
    reaction = next((s for s in sentences if "?" not in s and not CHRONO_WORDS.search(s)
                     and not check_recall(found.group(2), s)), "")
    return f"{reaction} Au tout début, de quelle couleur était mon {noun} ?".strip(), found.group(2)


def opening(turn: DetectiveTurn, rng: random.Random | None = None) -> DetectiveTurn:
    """Tour 1 : présentation du détective + étalon court et original, sans piège.

    La question vient toujours de la banque (jamais de petit-déjeuner ni de
    small talk) ; du LLM on ne garde que la présentation, sans question.
    """
    rng = rng or random.Random()
    sentences = re.split(r"(?<=[.!?…])\s+", turn.replique.strip())
    intro = " ".join(s for s in sentences if s and "?" not in s and not CHRONO_WORDS.search(s))
    detail = turn.detail_plante
    if not intro or reveals_mechanics(intro) or not detail or not check_recall(detail, intro):
        intro, detail = OPENING_INTRO, OPENING_DETAIL
    question = rng.choice(load_questions()["etalons"])
    return DetectiveTurn(
        replique=fix_grammar(f"{intro} {question}"),
        piege=OPENING_TRAP,
        detail_plante=detail,
        hypothese=turn.hypothese,
    )


def excluded_traps(now: datetime) -> set[str]:
    """Pièges impossibles à cette date (événement hors fenêtre)."""
    if event_active(now):
        return set()
    return {k for k, t in load_strategy()["pieges"].items() if t.get("fenetre_evenement")}


def notebook_line(choice: Choice) -> str:
    strength = f" ({choice.lead.strength})" if choice.lead.key != "rien" else ""
    kind = "piège ancré obligatoire" if choice.forced else "piège choisi"
    return f"Piste : {choice.lead.name}{strength} → {kind} : {choice.name}"


def investigation_path(records: Sequence[AnswerRecord], signals: Iterable[Signal]) -> tuple[str, ...]:
    """Le cheminement : quel indice a mené à quel piège, et ce qu'il a donné."""
    results: dict[int, str] = {}
    for signal in signals:
        match = re.match(r"Tour (\d+)[, ]", signal.evidence)
        if match and not signal.abstain:
            outcome = re.sub(r"^Tour \d+(?:\([^)]*\)|[^:(])*: ", "", signal.evidence)
            results.setdefault(int(match.group(1)), outcome)
    steps = []
    for record in records:
        name = record.turn.get("trap_name")
        if not name:
            continue
        lead = record.turn.get("lead")
        why = (
            f"après « {record.turn.get('trigger')} », " if lead and lead != "rien d'anormal" else ""
        )
        outcome = results.get(record.number, f"tu as répondu « {record.text[:50]} »")
        steps.append(f"Question {record.number} : {why}j'ai choisi « {name} » → {outcome}")
    return tuple(steps)
