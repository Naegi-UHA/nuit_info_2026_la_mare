"""Matrice de dégradation (mission, section 2.3).

Pour chaque scénario : capteurs perdus, canaux de pièges à privilégier,
certitude maximale affichable. Les décisions ne dépendent JAMAIS du LLM :
le scénario « pas de LLM » ne change ni les capteurs ni la certitude.
"""

from dataclasses import replace

from backend.engine.capteurs import capteur, catalogue
from backend.engine.profil import TERMINAL, ProfilSession

ORDRE_CERTITUDE = ("je penche pour", "assez sûr", "presque sûr")

SCENARIOS: dict[str, ProfilSession] = {
    "terminal": TERMINAL,
    "mobile": replace(TERMINAL, interface="web", appareil="mobile", modalite="inconnue"),
    "dictee": replace(TERMINAL, interface="web", modalite="dictee"),
    "ime": replace(TERMINAL, interface="web", modalite="ime"),
    "sans_llm": replace(TERMINAL, llm=False, quota_restant=0),
    "sans_oculus": replace(TERMINAL, oculus=False),
}


def capteurs_perdus(profil: ProfilSession) -> set[str]:
    return {nom for nom, c in catalogue().items() if not c.disponible(profil)[0]}


def canaux_privilegies(profil: ProfilSession) -> tuple[str, ...]:
    """Quand le débit n'est pas fiable, on mise sur les pièges SECRET et INTERACTION."""
    if "debit_fiable" not in profil.modalites:
        return ("SECRET", "INTERACTION")
    return ("SECRET", "INTERACTION", "PRODUCTION")


def certitude_max(canaux_couteux: set[str], indices_non_gratuits: int) -> str:
    """Plafond de certitude selon les indices coûteux observés dans le sens du verdict.

    - aucun indice non gratuit : « je penche pour » (« je n'ai pu observer que ton style ») ;
    - preuve coûteuse dans 2 canaux différents : « presque sûr » ;
    - sinon : « assez sûr » au mieux.
    """
    if indices_non_gratuits == 0:
        return "je penche pour"
    return "presque sûr" if len(canaux_couteux) >= 2 else "assez sûr"


def plafonner(certitude: str, plafond: str) -> str:
    rang = min(ORDRE_CERTITUDE.index(certitude), ORDRE_CERTITUDE.index(plafond))
    return ORDRE_CERTITUDE[rang]


def couverture(profil: ProfilSession) -> tuple[int, int]:
    """Nombre de canaux dont au moins un capteur est disponible, sur 4."""
    canaux = {c.canal for c in catalogue().values() if c.disponible(profil)[0]}
    canaux |= {"CONTENU"}  # le texte est toujours là
    return len(canaux), 4


__all__ = ["SCENARIOS", "canaux_privilegies", "capteur", "capteurs_perdus", "certitude_max",
           "couverture", "plafonner"]
