"""Bilan des parties jouées avec l'étalon de recopie et la rafale.

    python scripts/bilan_parties.py            # toutes les parties de games/ avec mini-jeux
    python scripts/bilan_parties.py games/partie-…json

Pour chaque partie : débit de recopie, temps de chaque micro-réponse de la
rafale, rapport composition/recopie par tour, P(IA) complète et robuste,
verdict. Lecture seule : rien n'est modifié, aucun appel réseau.
"""

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OCULUS_ENABLED", "0")

from backend.engine.minijeux import debit_recopie, mesures_rafale  # noqa: E402
from backend.game.replay import rejudge  # noqa: E402


def _robust(data: dict) -> str:
    """P(IA) robuste (indices coûteux seuls) : disponible avec le moteur de l'étape 2."""
    try:
        from backend.engine.bayes import posterieures_partie
    except ImportError:
        return "— (étape 2)"
    return f"{round(posterieures_partie(data).robuste * 100)} %"


def bilan(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    mini = data.get("minijeux") or {}
    print(f"\n=== {path.name} ===")
    debit, raison = debit_recopie(mini.get("etalon"))
    etalon = mini.get("etalon") or {}
    if debit:
        print(f"Étalon : {len(etalon['reponse'])} caractères en {etalon['secondes']:.1f} s "
              f"→ recopie {debit:.2f} car./s")
    else:
        print(f"Étalon : abstention ({raison})")
    rafale = mesures_rafale(mini)
    if rafale["temps"]:
        mots = [c.get("reponse") for c in mini.get("rafale", [])]
        temps = " | ".join(f"{m!r} {t:.1f} s" if t else f"{m!r} —" for m, t in zip(mots, rafale["temps"]))
        print(f"Rafale : {temps}")
        if rafale["equivalents"]:
            print(f"  2e et 3e en caractères recopiables : {rafale['equivalents']}")
    else:
        print(f"Rafale : {rafale['abstention'] or 'absente'}")
    print("| Tour | Car. | s | Débit car./s | Composition / recopie |")
    print("|---|---|---|---|---|")
    for answer in data["answers"]:
        seconds = answer.get("response_seconds")
        length = len(answer["text"])
        rate = length / seconds if seconds else None
        ratio = f"{rate / debit:.2f}" if rate and debit else "—"
        print(f"| {answer['number']} | {length} | {seconds or 0:.1f} | "
              f"{rate or 0:.2f} | {ratio} |")
    from backend.game.replay import records_from_game
    from backend.tools.game_checks import register_constancy, relance_mesure
    records = records_from_game(data)
    relance = relance_mesure(records)
    if relance:
        print(f"Relance (tour {relance['tour']}) : {relance['secondes']:.1f} s, contre "
              f"{relance['mediane_courtes']:.1f} s en médiane sur tes réponses courtes "
              f"(rapport {relance['rapport']:.2f})")
    print(f"Registre constant : {'oui' if register_constancy(records) else 'non'}")
    judge_llm = data.get("juge_contenu")
    if judge_llm:
        print(f"Juge de contenu (LLM, ne vote pas) : P(IA) {judge_llm['p_ia']:.0%} — {judge_llm.get('raison', '')}")
    verdict = rejudge(data)
    print(f"P(IA) complète : {verdict.suspicion_percent} % ; robuste : {_robust(data)} ; "
          f"verdict : {verdict.label} — {verdict.certainty}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    paths = [Path(p) for p in sys.argv[1:]] or sorted((ROOT / "games").glob("partie-*.json"))
    selected = [p for p in paths if sys.argv[1:] or "minijeux" in json.loads(p.read_text(encoding="utf-8"))]
    if not selected:
        print("Aucune partie avec étalon et rafale pour l'instant : joue une partie avec "
              "python -m backend.cli --carnet")
        return 0
    for path in selected:
        bilan(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
