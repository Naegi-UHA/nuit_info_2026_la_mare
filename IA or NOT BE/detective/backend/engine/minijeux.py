"""Mini-jeux hors des 8 tours : étalon de recopie et rafale (mission 4.1, 4.2).

Le visiteur n'est comparé qu'à LUI-MÊME. Aucun seuil absolu de lenteur : tout
s'exprime en « caractères qu'il aurait eu le temps de recopier ».
Les textes des mini-jeux ne passent jamais dans les analyses de style.
"""

from difflib import SequenceMatcher
from pathlib import Path
import secrets
from typing import Any, Sequence

import yaml

from backend.tools.base import Signal
from backend.tools.emit import emit, threshold, turns
from backend.tools.text import normalize

_BANK = Path(__file__).resolve().parents[2] / "data" / "etalons.yaml"


def banque() -> dict[str, list[str]]:
    return yaml.safe_load(_BANK.read_text(encoding="utf-8"))


def tirer_devise() -> str:
    return secrets.choice(banque()["devises"])


def tirer_rafale() -> list[str]:
    return secrets.SystemRandom().sample(banque()["rafale"], 3)


def debit_recopie(etalon: dict[str, Any] | None) -> tuple[float | None, str]:
    """Débit de transcription personnel (car./s), ou None et la raison de l'abstention."""
    if not etalon or not etalon.get("secondes"):
        return None, "étalon sauté"
    phrase, copie = normalize(etalon["phrase"]), normalize(etalon.get("reponse") or "")
    if etalon.get("lignes", 1) > 1:
        return None, "étalon collé (plusieurs lignes)"
    if SequenceMatcher(None, phrase, copie).ratio() < threshold("etalon_ressemblance_min"):
        return None, "étalon raté ou incohérent"
    debit = len(etalon["reponse"]) / etalon["secondes"]
    if not threshold("etalon_debit_min") <= debit <= threshold("etalon_debit_max"):
        bornes = f"{threshold('etalon_debit_min'):g} à {threshold('etalon_debit_max'):g}"
        return None, f"étalon hors plage ({debit:.1f} car./s, valide de {bornes})"
    return debit, ""


def compose_vs_recopie(minijeux: dict[str, Any], records: Sequence[Any]) -> list[Signal]:
    """On ne compose pas plus vite qu'on ne recopie."""
    debit, _ = debit_recopie(minijeux.get("etalon"))
    if debit is None:
        return []
    vites = [
        r.number for r in records
        if r.response_seconds and r.line_count == 1 and len(r.text) >= threshold("compose_longueur_min")
        and len(r.text) / r.response_seconds > debit * threshold("compose_facteur")
    ]
    if len(vites) < threshold("compose_tours_min"):
        return []
    return [emit("compose_vite", f"Réponses composées plus vite que ta propre recopie "
                                 f"({debit:.1f} car./s) : {turns(vites)}.")]


def mesures_rafale(minijeux: dict[str, Any]) -> dict[str, Any]:
    """Temps des micro-réponses et équivalent en caractères recopiables.

    AUCUN seuil : notre seule vraie partie relayée (005753) était plus RAPIDE
    que les humains. On mesure, on enregistre, on calibrera sur de vraies parties.
    """
    debit, raison = debit_recopie(minijeux.get("etalon"))
    coups = minijeux.get("rafale") or []
    temps = [c.get("secondes") for c in coups]
    return {
        "temps": temps,
        "debit_recopie": debit,
        "abstention": raison or ("rafale absente" if len(coups) < 3 else ""),
        # 2e et 3e seulement : la 1re inclut la découverte du jeu.
        "equivalents": [round(t * debit, 1) for t in temps[1:3] if t] if debit else [],
    }


def rafale(minijeux: dict[str, Any]) -> list[Signal]:
    """Capteur déclaré (likelihoods.yaml) mais NON CALIBRÉ : il ne vote pas encore."""
    return []


def collages(minijeux: dict[str, Any]) -> list[Signal]:
    """Réponses que la page web a vu coller (« tour 3 », « rafale »)."""
    vus = minijeux.get("collages") or []
    if not vus:
        return []
    preuve = f"Réponse collée, pas tapée : {', '.join(vus)}."
    if len(vus) == 1:
        return [emit("collage_web", preuve)]
    return [emit("collage_repete", preuve, min(1.0, len(vus) - 2.0))]


def signaux(minijeux: dict[str, Any] | None, records: Sequence[Any]) -> list[Signal]:
    minijeux = minijeux or {}
    return [*collages(minijeux), *compose_vs_recopie(minijeux, records), *rafale(minijeux)]
