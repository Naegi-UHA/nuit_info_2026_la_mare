"""Comportement sur l'ensemble de la partie (L1 à L3, H5)."""

import re
from math import log
from statistics import mean, median, pstdev
from typing import Sequence

from backend.game.session import AnswerRecord
from backend.scoring.settings import load_weights
from backend.tools.base import Signal
from backend.tools.emit import emit, pace, threshold, turns
from backend.tools.text import is_casual, normalize, words


_OPINION = re.compile(
    r"\bj(?:'| )?(aime pas|aime bien|aime|adore|déteste|kiffe pas|kiffe)\s+"
    r"(?:trop |vraiment |pas )?(?:le |la |les |l'|des |du )?(\w{4,})"
)


def _variation(values: list[float]) -> float:
    average = mean(values)
    return pstdev(values) / average if average else 0.0


def _correlation(xs: list[float], ys: list[float]) -> float:
    if not pstdev(xs) or not pstdev(ys):
        return 0.0
    mx, my = mean(xs), mean(ys)
    return mean((x - mx) * (y - my) for x, y in zip(xs, ys)) / (pstdev(xs) * pstdev(ys))


def relay_likelihood(seconds: list[float]) -> float:
    """Log-rapport de vraisemblance cumulé « relais » contre « humain ».

    Modèle : ln(temps) normal autour de la médiane de la partie ; écart-type
    large pour un humain (le temps suit la longueur et la réflexion), serré
    pour un relais (copier, attendre l'IA, coller : durée quasi fixe).
    """
    logs = [log(s) for s in seconds]
    middle = median(logs)
    wide, narrow = threshold("relais_ecart_humain"), threshold("relais_ecart_relais")
    return sum(
        log(wide / narrow) + 0.5 * ((y - middle) / wide) ** 2 - 0.5 * ((y - middle) / narrow) ** 2
        for y in logs
    )


def independent_latency(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Temps sans lien avec la longueur, sur toute la partie (jamais un seuil de lenteur)."""
    pairs = [(len(r.text), r.response_seconds) for r in records if r.response_seconds and r.response_seconds > 0]
    if len(pairs) < threshold("latence_tours_min"):
        return []
    lengths = [float(n) for n, _ in pairs]
    seconds = [float(s) for _, s in pairs]
    if max(lengths) < threshold("relais_etendue_longueur") * max(1.0, min(lengths)):
        return []  # réponses de même taille : un temps constant est normal
    correlation = _correlation(_ranks(lengths), _ranks(seconds))
    ratio = relay_likelihood(seconds)
    if ratio < threshold("relais_log_rapport_min") or correlation > threshold("latence_correlation_faible"):
        return []
    return [emit("latency_flat", f"Temps indépendant de la longueur ({min(lengths):.0f} à {max(lengths):.0f} "
                 f"caractères, {min(seconds):.1f} à {max(seconds):.1f} s, log-rapport {ratio:+.1f}).")]


def _ranks(values: list[float]) -> list[float]:
    ordered = sorted(values)
    return [ordered.index(v) + (ordered.count(v) - 1) / 2 for v in values]


def latency(records: Sequence[AnswerRecord]) -> list[Signal]:
    flat = independent_latency(records)
    if flat:
        return flat
    levels = load_weights()["difficulte_pieges"]
    pairs = [
        (levels[r.turn["piege"]], r.response_seconds)
        for r in records
        if r.response_seconds is not None and r.turn.get("piege") in levels
    ]
    if len(pairs) < threshold("latence_tours_min"):
        return []
    difficulty = [float(d) for d, _ in pairs]
    seconds = [s for _, s in pairs]
    correlation = _correlation(difficulty, seconds)
    if correlation >= threshold("latence_correlation_forte"):
        detail = f"corrélation difficulté/temps {correlation:+.2f}"
        return [emit("latency_adaptive", f"Plus lent sur les questions difficiles ({detail}).")]
    return []


def latency_against_reference(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Compare chaque tour à l'étalon du tour 1, jamais à un seuil fixe."""
    if not records or not records[0].response_seconds:
        return []
    base = pace(records[0].question, records[0].text, records[0].response_seconds)
    slow = [
        r.number for r in records[1:]
        if r.response_seconds
        and pace(r.question, r.text, r.response_seconds) > base * threshold("latence_facteur_etalon")
    ]
    if len(slow) < threshold("latence_depassements_min"):
        return []
    return [emit("latency_overrun", f"Bien plus lent que sur la première réponse ({turns(slow)}).")]


def uniformity(records: Sequence[AnswerRecord]) -> list[Signal]:
    if len(records) < threshold("uniformite_tours_min"):
        return []
    lengths = [float(len(words(r.text))) for r in records]
    sentences = [float(len([s for s in re.split(r"[.!?\n]+", r.text) if s.strip()])) for r in records]
    registers = {is_casual(r.text) for r in records}
    span = f"{min(lengths):.0f} à {max(lengths):.0f} mots"
    limit = threshold("uniformite_variation")
    if (
        mean(lengths) >= threshold("uniformite_mots_min")
        and _variation(lengths) <= limit
        and _variation(sentences) <= threshold("variabilite_variation")
        and len(registers) == 1
    ):
        return [emit("uniformity", f"Même longueur, même structure, même registre à chaque tour ({span}).")]
    if _variation(lengths) >= threshold("variabilite_variation"):
        return [emit("variability", f"Longueur très variable d'un tour à l'autre ({span}).")]
    return []


def lexical_richness(records: Sequence[AnswerRecord]) -> list[Signal]:
    every = [w for r in records for w in words(r.text)]
    if len(every) < threshold("lexique_mots_min"):
        return []
    diversity = len(set(every)) / len(every)
    per_turn = [mean(len(w) for w in words(r.text)) for r in records if words(r.text)]
    if (
        diversity >= threshold("lexique_diversite")
        and mean(per_turn) >= threshold("lexique_longueur_mot")
        and _variation(per_turn) <= threshold("lexique_variation")
    ):
        return [emit(
            "lexical_richness",
            f"Vocabulaire riche et stable ({diversity:.0%} de mots différents, "
            f"{mean(per_turn):.1f} lettres par mot).",
        )]
    return []


def contradictions(records: Sequence[AnswerRecord]) -> list[Signal]:
    seen: dict[str, tuple[bool, int]] = {}
    for record in records:
        for verb, thing in _OPINION.findall(normalize(record.text)):
            positive = "pas" not in verb and verb != "déteste"
            before = seen.get(thing)
            if before and before[0] != positive and before[1] != record.number:
                return [emit(
                    "contradiction",
                    f"Avis contradictoire sur « {thing} » (tours {before[1]} et {record.number}).",
                )]
            seen[thing] = (positive, record.number)
    return []


def register_constancy(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Registre soigné sur TOUS les tours : majuscule initiale, aucun argot SMS.

    Indice faible du canal CONTENU (gratuit des deux côtés). Les vraies parties
    humaines étiquetées commencent presque toutes au moins un tour en minuscule.
    """
    texts = [r.text.strip() for r in records if any(c.isalpha() for c in r.text)]
    if len(texts) < threshold("registre_tours_min"):
        return []
    starts = [next(c for c in t if c.isalpha()).isupper() for t in texts]
    if all(starts) and not any(is_casual(t) for t in texts):
        return [emit("registre_constant",
                     f"Registre soigné et constant sur {len(texts)} tours (majuscule initiale partout, aucun argot).")]
    return []


def relance_mesure(records: Sequence[AnswerRecord]) -> dict | None:
    """Temps de la relance comparé aux autres réponses courtes du même visiteur.

    NON CALIBRÉ : mesure seulement (scripts/bilan_parties.py), aucun seuil.
    """
    asked = [r for r in records if r.turn.get("piege") == "relance" and r.response_seconds]
    others = [r.response_seconds for r in records
              if r.turn.get("piege") != "relance" and r.response_seconds and len(r.text) < 40]
    if not asked or not others:
        return None
    ordered = sorted(others)
    reference = ordered[len(ordered) // 2]
    return {"tour": asked[0].number, "secondes": asked[0].response_seconds,
            "mediane_courtes": reference, "rapport": round(asked[0].response_seconds / reference, 2)}
