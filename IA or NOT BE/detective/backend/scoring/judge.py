"""Calcule le % de soupçon et le verdict. Le LLM n'y participe jamais.

Principe : accuser un humain est l'erreur la plus grave. En cas de doute,
il faut des indices COÛTEUX pour accuser (docs/conception.md).
"""

from dataclasses import dataclass, replace
from typing import Any, Iterable

from backend.scoring.settings import load_costs, load_weights
from backend.tools.base import Signal


LEVELS = {"faible": 0, "moyenne": 1, "forte": 2, "irrefutable": 3}
FAMILIES = ("reel", "actif", "copie", "langage_ia", "style", "latence", "memoire", "troll")


@dataclass(frozen=True)
class Clue:
    signal: Signal
    family: str
    strong: bool  # « forte » ou « irréfutable »
    contribution: float  # positif : vers l'IA ; négatif : contre-preuve humaine
    anchored: bool = False  # piège ancré dans le réel
    marker: bool = False  # marqueur de style « humain », imitable
    level: int = 0

    @property
    def irrefutable(self) -> bool:
        return self.level >= LEVELS["irrefutable"]


@dataclass(frozen=True)
class Judgement:
    label: str
    suspicion: float
    confidence: float
    ai_clues: tuple[Clue, ...]
    human_clues: tuple[Clue, ...]
    families: int = 0  # familles informatives observées
    certainty: str = "je penche pour"
    abstentions: tuple = ()  # capteurs indisponibles dans le profil (raison journalisée)


def _merge_unique(signals: Iterable[Signal], specs: dict[str, Any]) -> list[Signal]:
    """Les signaux « unique » ne pèsent qu'une fois : moyenne sur la partie."""
    kept: list[Signal] = []
    grouped: dict[str, list[Signal]] = {}
    for signal in signals:
        if signal.abstain:
            continue
        if specs.get(signal.name, {}).get("unique"):
            grouped.setdefault(signal.name, []).append(signal)
        else:
            kept.append(signal)
    for name, group in grouped.items():
        # Moyenne pondérée par la confiance (Oculus : par la longueur de la réponse),
        # pour que les réponses courtes n'écrasent pas les longues.
        weights = [s.confidence or 1e-9 for s in group]
        score = sum(s.score * w for s, w in zip(group, weights)) / sum(weights)
        evidence = group[0].evidence if len(group) == 1 else (
            f"Détecteur de texte local : P(IA) pondéré par la longueur = {score:.0%} "
            f"sur {len(group)} réponses."
        )
        kept.append(Signal(name=name, score=score, confidence=max(weights), evidence=evidence))
    return kept


def _family_total(clues: Iterable[Clue], cap: float) -> float:
    """Une famille ne compte qu'une fois : son indice le plus fort, plafonné."""
    best: dict[str, float] = {}
    for clue in clues:
        best[clue.family] = max(best.get(clue.family, 0.0), abs(clue.contribution))
    return sum(min(value, cap) for value in best.values())


def judge(
    signals: Iterable[Signal], config: dict[str, Any] | None = None, profil: Any = None
) -> Judgement:
    """Verdict du moteur bayésien (docs/conception.md) ; indices lisibles de l'ancien moteur.

    Label, P(IA) et certitude viennent de backend.engine.bayes. L'ancien calcul
    reste disponible (judge_ancien) pour le tableau de comparaison.
    """
    from backend.engine.bayes import posterieures

    signals = list(signals)
    old = judge_ancien(signals, config, profil)
    new = posterieures(signals, profil, config)
    return replace(old, label=new.label, suspicion=new.complete, certainty=new.certitude)


def judge_ancien(
    signals: Iterable[Signal], config: dict[str, Any] | None = None, profil: Any = None
) -> Judgement:
    from backend.engine.capteurs import filtrer
    from backend.engine.profil import TERMINAL

    signals, abstentions = filtrer(signals, profil or TERMINAL)
    config = config or load_weights()
    rules = config["verdict"]
    clues: list[Clue] = []
    for signal in _merge_unique(signals, config["signaux"]):
        spec = config["signaux"].get(signal.name, {})
        contribution = (
            spec.get("poids", 1.0) * signal.confidence * (signal.score - 0.5) * 2
        )
        if not contribution:
            continue
        level = LEVELS.get(spec.get("force", "faible"), 0)
        clues.append(
            Clue(
                signal,
                spec.get("famille", "style"),
                level >= LEVELS["forte"],
                contribution,
                bool(spec.get("ancre")),
                bool(spec.get("marqueur")),
                level,
            )
        )
    # Indice gratuit à falsifier pour un humain (R4 : « je n'ai pas de corps » pour
    # rire) : sans un indice IA moyen ou plus d'une AUTRE famille, il ne pèse presque rien.
    def corroborated(clue: Clue) -> bool:
        return any(o.family != clue.family and o.contribution > 0 and o.level >= LEVELS["moyenne"]
                   for o in clues)

    specs = config["signaux"]
    clues = [
        replace(c, contribution=min(c.contribution, rules["plafond_non_corrobore"]), level=0, strong=False)
        if c.contribution > 0 and specs.get(c.signal.name, {}).get("corroboration") and not corroborated(c)
        else c
        for c in clues
    ]
    # Coût de falsification (likelihoods.yaml) : un signal GRATUIT pour le camp
    # qu'il favorise ne vaut jamais plus qu'un indice faible plafonné.
    costs = load_costs()

    def cost(clue: Clue) -> str:
        spec = costs.get(clue.signal.name, {})
        return spec.get("cout_ia" if clue.contribution < 0 else "cout_humain", "nul")

    cap = rules["plafond_cout_nul"]
    clues = [
        c if cost(c) != "nul" or (specs.get(c.signal.name, {}).get("corroboration") and corroborated(c))
        else replace(c, contribution=max(-cap, min(cap, c.contribution)), level=0, strong=False)
        for c in clues
    ]
    # Des marqueurs humains trop réguliers ne sont plus des contre-preuves.
    if any(c.signal.name == "caricature" for c in clues):
        clues = [c for c in clues if not (c.marker and c.contribution < 0)]
    # Une trace nette (copier-coller, langage d'IA) l'emporte sur le style « humain ».
    if any(c.anchored and c.strong and c.contribution > 0 for c in clues):
        clues = [c for c in clues if not (c.family == "style" and c.contribution < 0)]
    order = lambda clue: (clue.level, abs(clue.contribution))
    ai = tuple(sorted((c for c in clues if c.contribution > 0), key=order, reverse=True))
    human = tuple(
        sorted((c for c in clues if c.contribution < 0), key=order, reverse=True)
    )
    cap = rules["plafond_famille"]
    ai_total = _family_total(ai, cap)
    human_total = _family_total(human, cap)
    total = ai_total + human_total
    families = len({c.family for c in clues})
    if not total:
        return Judgement("HUMAIN", 0.5, 0.0, ai, human, families, _certainty(0.5, "HUMAIN", rules), tuple(abstentions))

    # Les contre-preuves humaines sont soustraites des preuves.
    suspicion = 0.5 + 0.5 * (ai_total - human_total) / (total + rules["lissage"])
    suspicion = min(rules["suspicion_max"], max(rules["suspicion_min"], suspicion))
    confidence = min(1.0, total / rules["poids_pour_confiance_pleine"])

    irrefutable = any(c.irrefutable for c in ai)
    strong_families = {c.family for c in ai if c.strong}
    human_medium = any(c.level >= LEVELS["moyenne"] for c in human)
    proven = irrefutable or (len(strong_families) >= rules["familles_requises"] and not human_medium)
    threshold = rules["seuil_decision_ia"]
    if irrefutable:
        suspicion = max(suspicion, threshold)
    elif not proven:
        suspicion = min(suspicion, rules["plafond_sans_preuve"])
    label = "IA" if suspicion >= threshold else "HUMAIN"
    side = ai if label == "IA" else human
    # Matrice de dégradation : plafond selon les indices coûteux du côté du verdict.
    from backend.engine.matrice import certitude_max, plafonner

    costly = {costs.get(c.signal.name, {}).get("canal", "CONTENU") for c in side if cost(c) == "eleve"}
    paid = sum(1 for c in side if cost(c) != "nul")
    certainty = plafonner(_certainty(suspicion, label, rules), certitude_max(costly, paid))
    return Judgement(label, suspicion, confidence, ai, human, families, certainty, tuple(abstentions))


def _certainty(suspicion: float, label: str, rules: dict[str, Any]) -> str:
    if label == "IA":
        if suspicion >= rules["ia_presque_sur"]:
            return "presque sûr"
        return "assez sûr" if suspicion >= rules["ia_assez_sur"] else "je penche pour"
    if suspicion <= rules["humain_presque_sur"]:
        return "presque sûr"
    return "assez sûr" if suspicion <= rules["humain_assez_sur"] else "je penche pour"
