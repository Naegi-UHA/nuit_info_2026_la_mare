"""Contrat de capteur (mission, section 2.1).

Chaque signal produit par les outils existants est rattaché à un capteur
déclaré dans backend/scoring/likelihoods.yaml : canal, coûts de falsification,
prérequis. Les outils existants ne sont pas réécrits : `filtrer` applique
le contrat à leurs signaux. Un capteur indisponible s'abstient (rapport de
vraisemblance = 1) et la raison est journalisée.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import yaml

from backend.engine.profil import ProfilSession
from backend.tools.base import Signal

CANAUX = ("CONTENU", "PRODUCTION", "INTERACTION", "SECRET")
COUTS = ("nul", "faible", "eleve")
_PATH = Path(__file__).resolve().parents[1] / "scoring" / "likelihoods.yaml"


@dataclass(frozen=True)
class Capteur:
    nom: str
    canal: str = "CONTENU"
    cout_ia: str = "nul"          # coût pour une IA de produire ce signal (s'il plaide humain)
    cout_humain: str = "nul"      # coût pour un humain de produire ce signal (s'il plaide IA)
    prerequis: tuple[str, ...] = ("texte",)
    calibre: bool = True          # False : mesuré et enregistré, mais ne vote pas

    def disponible(self, profil: ProfilSession) -> tuple[bool, str]:
        if not self.calibre:
            return False, f"{self.nom} : non calibré (aucune vraie partie), mesure seulement"
        manque = [p for p in self.prerequis if p not in profil.modalites]
        if manque:
            return False, f"{self.nom} : prérequis absent ({', '.join(manque)}, interface {profil.interface})"
        return True, ""

    def cout_pour(self, signal: Signal) -> str:
        """Coût de falsification pour le camp que le signal favorise."""
        return self.cout_humain if signal.score >= 0.5 else self.cout_ia

    @property
    def robuste(self) -> bool:
        """Utilisable face à un adversaire qui connaît le code : coûteux dans les deux sens."""
        return self.cout_ia == "eleve" and self.cout_humain == "eleve"


@dataclass(frozen=True)
class Abstention:
    capteur: str
    raison: str


@lru_cache(maxsize=1)
def catalogue() -> dict[str, Capteur]:
    data = yaml.safe_load(_PATH.read_text(encoding="utf-8")) or {}
    prerequis = data.get("prerequis", {}) or {}
    capteurs: dict[str, Capteur] = {}
    for nom in set(data.get("signaux", {})) | set(prerequis):
        spec = data.get("signaux", {}).get(nom, {})
        capteurs[nom] = Capteur(
            nom=nom, canal=spec.get("canal", "CONTENU"),
            cout_ia=spec.get("cout_ia", "nul"), cout_humain=spec.get("cout_humain", "nul"),
            prerequis=tuple(prerequis.get(nom, ["texte"])),
            calibre=bool(spec.get("calibre", True)),
        )
    for capteur in capteurs.values():
        assert capteur.canal in CANAUX, capteur
        assert {capteur.cout_ia, capteur.cout_humain} <= set(COUTS), capteur
    return capteurs


def capteur(nom: str) -> Capteur:
    return catalogue().get(nom, Capteur(nom=nom))


def filtrer(signaux: Iterable[Signal], profil: ProfilSession) -> tuple[list[Signal], list[Abstention]]:
    """Garde les signaux des capteurs disponibles ; les autres deviennent des abstentions."""
    gardes: list[Signal] = []
    abstentions: list[Abstention] = []
    for signal in signaux:
        ok, raison = capteur(signal.name).disponible(profil)
        if ok:
            gardes.append(signal)
        elif all(a.capteur != signal.name for a in abstentions):
            abstentions.append(Abstention(signal.name, raison))
    return gardes, abstentions
