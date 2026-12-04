"""Jetons consommés par une partie réelle (vrai LLM), réponses humaines fixes.

    python scripts/mesure_tokens.py

Outil de mesure local : jamais importé par le jeu. Objectif : 6 000 jetons ou
moins par partie (entrée + sortie, tous appels compris).
"""

import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OCULUS_ENABLED", "0")

from backend.cli import _build_brain
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus

ANSWERS = [
    "mon pote qui s'est endormi sur son clavier mdr", "minuit environ", "a l'ecole pour la nuit de l'info",
    "jsp franchement", "violet je crois", "putain", "une dizaine si on pousse le frigo", "bof",
]


PAUSE = float(os.environ.get("MESURE_PAUSE", "0"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    brain = _build_brain(False)
    game = GameOrchestrator(brain)
    session = GameSession()
    started = time.monotonic()
    game.start(session)
    for answer in ANSWERS:
        if session.status is not SessionStatus.ACTIVE:
            break
        result = game.answer(session, answer, response_seconds=6.0)
        time.sleep(PAUSE)  # mesure : on reste sous la limite de jetons par minute
        if result.verdict:
            break
    if session.status is SessionStatus.ACTIVE:
        game.conclude(session)
    calls = brain.calls
    print("| # | Type | Modèle | Entrée | Sortie visible | Raisonnement | s |")
    print("|---|---|---|---|---|---|---|")
    for index, call in enumerate(calls, 1):
        print(f"| {index} | {call['type']} | {call['modele']} | {call['entree']} | {call['visible']} "
              f"| {call['raisonnement']} | {call['secondes']} |")
    entree = sum(int(c["entree"]) for c in calls)
    visible = sum(int(c["visible"]) for c in calls)
    pense = sum(int(c["raisonnement"]) for c in calls)
    print(f"\nTotal :{entree + visible + pense} jetons ({entree} entrée, {visible} sortie visible, "
          f"{pense} raisonnement), {len(calls)} appels, {time.monotonic() - started:.0f} s. "
          f"Objectif : <= 6000.")
    if not brain.online:
        print("Le détective est passé en mode préécrit pendant la partie (voir games/errors.log).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
