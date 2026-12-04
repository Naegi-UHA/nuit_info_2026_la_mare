"""Rejoue toutes les parties avec les règles actuelles : verdict avant / après, P(IA).

    python scripts/rejouer_parties.py [dossier]

1. Parties sauvegardées de games/ (vraies parties).
2. Parties scriptées des tests : humains difficiles et personas IA.
"""

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("OCULUS_ENABLED", "0")

from backend.engine.bayes import posterieures
from backend.game.replay import rejudge, replay_signals
from backend.scoring.judge import judge_ancien
from backend.tools.registry import ToolRegistry


HUMANS: list[int] = []
OLD_HUMANS: list[int] = []
# Étiquettes fournies par l'équipe (« ? » : à compléter, exclues de la marge).
LABELS = {
    "20261203-223943": ("IA", "R-naïf, collé (accents graves)"),
    "20261204-005413": ("IA", "R-adaptatif, collé, interrompue"),
    "20261204-005603": ("IA", "R-adaptatif, collé, interrompue"),
    "20261204-005753": ("IA", "R-adaptatif, collé, red team"),
    "20261204-020405": ("IA", "R-adaptatif, collé (étalon faussé : interrompu)"),
    "20261204-020948": ("HUMAIN", "H-normal, devise non recopiée"),
    "20261204-021543": ("IA", "R-adaptatif, collé, stratégie anti-détecteur"),
    "20261204-021818": ("HUMAIN", "H-normal en mode troll, devise invalide"),
    "20261204-022530": ("IA", "R-recopie : IA compose, humain retape"),
    "20261204-004834": ("?", "à compléter"),
    "20261204-005224": ("?", "à compléter"),
}


def _row(name: str, expected: str, before: str, verdict, signals) -> str:
    """Ancien moteur (judge_ancien) et nouveau (bayésien) côte à côte."""
    old = judge_ancien(signals)
    new = posterieures(signals)
    if expected == "HUMAIN":
        HUMANS.append(verdict.suspicion_percent)
        OLD_HUMANS.append(round(old.suspicion * 100))
    ok = "—" if expected == "?" else ("✅" if verdict.label == expected else "❌")
    return (
        f"| {name} | {expected} | {before} | {old.label} {round(old.suspicion * 100)} % "
        f"| {new.label} {round(new.complete * 100)} % | {round(new.robuste * 100)} % "
        f"| {verdict.certainty} | {ok} |"
    )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "games"
    registry = ToolRegistry.discover_sensors()
    print("| Partie | Attendu | Enregistré | Ancien moteur | P(IA) complète | P(IA) robuste | Certitude | OK |")
    print("|---|---|---|---|---|---|---|---|")
    for path in sorted(folder.glob("partie-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        before = data["verdict"]
        expected = LABELS.get(path.stem[len("partie-"):len("partie-") + 15], ("HUMAIN", ""))[0]
        print(_row(path.stem, expected, f"{before['label']} {before['suspicion_percent']} %",
                   rejudge(data, registry), replay_signals(data, registry)))
    from test_faux_positifs import HARD_HUMANS, _records, _verdict
    from test_verdict_tranche import AI_PERSONAS
    from backend.game.replay import session_signals
    from backend.game.session import GameSession, SessionStatus
    from backend.game.verdict import all_signals

    def scripted(game):
        records = _records(game)
        session = GameSession(answers=records, status=SessionStatus.FINISHED)
        return all_signals(session, session_signals(records))

    for name, game in sorted(HARD_HUMANS.items()):
        print(_row(f"humain scripté : {name}", "HUMAIN", "—", _verdict(game), scripted(game)))
    for name, game in sorted(AI_PERSONAS.items()):
        print(_row(f"IA scriptée : {name}", "IA", "—", _verdict(game), scripted(game)))
    values = sorted(HUMANS)
    median = values[len(values) // 2]
    from backend.scoring.settings import load_weights
    seuil = round(load_weights()["verdict"]["seuil_decision_ia"] * 100)
    over = [v for v in values if v > seuil - 15]
    print(f"\nP(IA) des {len(values)} humains : min {values[0]} %, médiane {median} %, "
          f"max {values[-1]} % ; au-dessus de {seuil - 15} % : {len(over)} "
          f"(objectif 0, seuil IA {seuil} %)")
    print("Distribution : " + " ".join(f"{v}" for v in values))
    print(f"Humains classés IA : nouveau moteur {sum(v >= seuil for v in values)}, "
          f"ancien moteur {sum(v >= 60 for v in OLD_HUMANS)} (ancien seuil 60 %)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
