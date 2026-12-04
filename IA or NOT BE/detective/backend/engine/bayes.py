"""Moteur de décision bayésien (docs/conception.md, sections 3.1 à 3.5).

- 3.1 log-odds, a priori 50/50 ;
- 3.2 vraisemblances en mélange (H-normal, H-joueur, R-naïf, R-adaptatif) avec
      hypothèse d'imitation selon le coût de falsification ;
- 3.3 canaux : le plus fort en entier, puis ½, ¼…, plafond par canal ;
- 3.4 décision tranchée au seuil issu des coûts (0,67) ;
- 3.5 postérieures complète et robuste, certitude selon leur accord.

Le LLM n'intervient jamais ici. Calcul local, en microsecondes.
"""

from dataclasses import dataclass
from math import exp, log
from typing import Any, Iterable

from backend.engine.capteurs import Abstention, capteur, filtrer
from backend.engine.matrice import certitude_max, plafonner
from backend.engine.profil import TERMINAL, ProfilSession
from backend.scoring.settings import load_weights
from backend.tools.base import Signal


@dataclass(frozen=True)
class Indice:
    signal: Signal
    canal: str
    log_lr: float        # log P(o|R) − log P(o|H), après mélange et imitation
    log_lr_naif: float   # log λ : population naïve seule
    robuste: bool        # coûteux à falsifier pour le camp qu'il dessert
    poids: float = 1.0   # 1, ½, ¼… selon son rang dans le canal
    apport: float = 0.0  # log-odds effectivement ajoutés


@dataclass(frozen=True)
class Posterieures:
    complete: float
    robuste: float
    label: str
    certitude: str
    indices: tuple[Indice, ...]
    abstentions: tuple[Abstention, ...]
    canaux_couverts: int


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + exp(-x))


def _logit(p: float) -> float:
    return log(p / (1.0 - p))


def log_lr(signal: Signal, config: dict[str, Any]) -> tuple[float, float, bool]:
    """(log LR en mélange, log λ naïf, robuste ?) pour un signal observé."""
    bayes = config["bayes"]
    spec = config["signaux"].get(signal.name, {})
    naive = spec.get("poids", 1.0) * signal.confidence * (2 * signal.score - 1)
    lam = exp(naive)
    c = capteur(signal.name)
    f = bayes["imitation"][c.cout_ia]      # IA adaptative qui ressemble à un humain
    g = bayes["imitation"][c.cout_humain]  # humain joueur qui ressemble à une IA naïve
    a, b = bayes["alpha"], bayes["beta"]
    p_r = a * lam + (1 - a) * (f + (1 - f) * lam)   # divisé par P(o|H-normal)
    p_h = b + (1 - b) * (g * lam + (1 - g))
    robuste = (c.cout_humain if naive > 0 else c.cout_ia) == "eleve"
    return log(p_r / p_h), naive, robuste


def _merge_unique(signals: list[Signal], config: dict[str, Any]) -> list[Signal]:
    from backend.scoring.judge import _merge_unique as merge
    return merge(signals, config["signaux"])


def _canaux(indices: list[Indice], config: dict[str, Any]) -> tuple[float, list[Indice]]:
    """Agrégation par canal et par sens : 1, ½, ¼… puis plafond du canal."""
    bayes = config["bayes"]
    total, sortis = 0.0, []
    for canal in sorted({i.canal for i in indices}):
        somme = 0.0
        for sens in (1, -1):
            groupe = sorted((i for i in indices if i.canal == canal and i.log_lr * sens > 0),
                            key=lambda i: abs(i.log_lr), reverse=True)
            for rang, indice in enumerate(groupe):
                w = bayes["decroissance"] ** rang
                somme += w * indice.log_lr
                sortis.append(Indice(**{**indice.__dict__, "poids": w, "apport": w * indice.log_lr}))
        cap = bayes["plafond_canal"][canal]
        total += max(-cap, min(cap, somme))
    return total, sortis


def posterieures(
    signals: Iterable[Signal], profil: ProfilSession | None = None, config: dict[str, Any] | None = None
) -> Posterieures:
    config = config or load_weights()
    bayes = config["bayes"]
    gardes, abstentions = filtrer([s for s in signals if not s.abstain], profil or TERMINAL)
    indices = []
    for signal in _merge_unique(gardes, config):
        value, naive, robust = log_lr(signal, config)
        if value:
            indices.append(Indice(signal, capteur(signal.name).canal, value, naive, robust))
    prior = _logit(bayes["prior_ia"])
    l_robuste, robustes = _canaux([i for i in indices if i.robuste], config)
    l_gratuit, gratuits = _canaux([i for i in indices if not i.robuste], config)
    cap = bayes["plafond_gratuit"]
    l_gratuit_borne = max(-cap, min(cap, l_gratuit))
    complete = _sigmoid(prior + l_robuste + l_gratuit_borne)
    robuste = _sigmoid(prior + l_robuste)
    rules = config["verdict"]
    label = "IA" if complete >= rules["seuil_decision_ia"] else "HUMAIN"
    certitude = certitude_de(complete, robuste, label, bayes)
    # Matrice de dégradation : « presque sûr » exige des preuves coûteuses de 2 canaux.
    sens = 1 if label == "IA" else -1
    couteux = {i.canal for i in robustes if i.log_lr * sens > 0}
    certitude = plafonner(certitude, certitude_max(couteux, len(couteux)))
    tous = sorted(robustes + gratuits, key=lambda i: (not i.robuste, -abs(i.apport)))
    return Posterieures(complete, robuste, label, certitude, tuple(tous), tuple(abstentions),
                        len({i.canal for i in tous}))


def certitude_de(complete: float, robuste: float, label: str, bayes: dict[str, Any]) -> str:
    """Tableau de conception.md 3.5, du point de vue du verdict rendu."""
    if label == "HUMAIN":
        complete, robuste = 1 - complete, 1 - robuste
    if complete > bayes["presque_sur"] and robuste > bayes["presque_sur"]:
        return "presque sûr"
    if complete > 0.5 and robuste > bayes["assez_sur_robuste"]:
        return "assez sûr"
    return "je penche pour"


def posterieures_partie(data: dict[str, Any]) -> Posterieures:
    """Postérieures d'une partie sauvegardée (rejeu déterministe)."""
    from backend.game.replay import replay_signals
    return posterieures(replay_signals(data))
