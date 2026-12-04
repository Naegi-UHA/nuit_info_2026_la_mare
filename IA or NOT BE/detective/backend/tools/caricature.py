"""Détecte une IA qui « joue l'humain » : le désordre y est trop régulier."""

from statistics import mean, pstdev
from typing import Sequence

from backend.game.session import AnswerRecord
from backend.scoring.settings import load_weights
from backend.tools import spelling
from backend.tools.base import Signal
from backend.tools.emit import emit, threshold
from backend.tools.style_checks import _EXPRESSIVE, _has_concrete_detail
from backend.tools.text import HESITATIONS, normalize, words
from backend.tools.trap_checks import is_slip


def _variation(values: list[float]) -> float:
    average = mean(values)
    return pstdev(values) / average if average else 0.0


def caricature(records: Sequence[AnswerRecord]) -> list[Signal]:
    total = len(records)
    if total < threshold("caricature_tours_min"):
        return []
    densities: list[float] = []
    lengths: list[float] = []
    faults: list[str] = []
    for record in records:
        text = normalize(record.text)
        result = spelling.unknown_words(record.text, ignore=spelling.SMS_SLANG)
        unknown = result[0] if result else []
        faults += unknown
        markers = (
            len(spelling.find_slang(record.text))
            + len(HESITATIONS.findall(text))
            + len(_EXPRESSIVE.findall(text))
            + len(unknown)
        )
        count = len(words(record.text)) or 1
        lengths.append(float(count))
        densities.append(markers / count)
    marked = [d for d in densities if d > 0]
    if len(marked) / total < threshold("caricature_part_marquee"):
        return []
    steady_density = _variation(densities) <= threshold("caricature_variation_densite")
    steady_length = _variation(lengths) <= threshold("caricature_variation_longueur")
    if not (steady_density or steady_length):
        return []

    reasons = [f"marqueurs « humains » dans {len(marked)} réponses sur {total}"]
    if steady_density:
        reasons.append("à une densité constante")
    if steady_length and max(lengths) <= threshold("caricature_mots_courts"):
        reasons.append("réponses courtes de longueur très régulière")
    extras = 0
    if len(faults) >= threshold("caricature_fautes_min") and not any(map(is_slip, faults)):
        reasons.append("aucune faute de doigt parmi les fautes")
        extras += 1
    written = tuple(load_weights()["argot_ecrit"])
    placed = [r for r in records if set(words(r.text)) & set(written)]
    if len(placed) / total >= threshold("caricature_part_argot_ecrit"):
        reasons.append("rires écrits placés partout")
        extras += 1
    invented = [
        r for r in records
        if r.response_seconds
        and _has_concrete_detail(r)
        and len(r.text) / r.response_seconds >= threshold("caricature_caracteres_par_seconde")
    ]
    if len(invented) / total >= threshold("caricature_part_details"):
        reasons.append("vie détaillée trop vite")
        extras += 1
    return [emit("caricature", f"Humain trop appliqué : {', '.join(reasons)}.", extras / 3)]
