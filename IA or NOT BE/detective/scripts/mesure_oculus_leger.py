"""Oculus léger : RAM réelle et dérive de P(IA) entre float32 et bfloat16 / int8.

    python scripts/mesure_oculus_leger.py

Chaque mode tourne dans son propre processus (la RAM est rendue entre deux).
Un mode léger n'est à valider dans weights.yaml (oculus_modes_legers_valides)
que si sa dérive maximale reste sous 0,10.
"""

import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.tools.sensors.hf_detector import Worker, free_ram_mb

# 10 phrases : 5 humaines écrites à la main, 5 de style assistant (écrites par Claude).
SENTENCES = [
    "euh jsp trop, j'ai pas dormi depuis hier là franchement",
    "bah un kebab vite fait avant de venir mdr, la sauce partout",
    "chui à la fac avec les potes, on code un truc pour la nuit",
    "non mais sérieux tu me prends pour un robot ou quoi là ?",
    "dans la maison de ta petite amie cristine dans sa chambre",
    "Excellente question ! Le petit-déjeuner est un moment essentiel de la journée, et je privilégie un repas équilibré.",
    "Il est important de noter que la restauration rapide présente à la fois des avantages et des inconvénients.",
    "Je me trouve actuellement dans un environnement calme et propice à la réflexion, avec quelques conversations discrètes.",
    "Une conversation réussie repose avant tout sur l'écoute active, le respect mutuel et la clarté des échanges.",
    "Je comprends tout à fait votre curiosité, mais je tiens à préciser que mes réponses sont formulées avec soin.",
]
MAX_DRIFT = 0.10


def run(mode: str) -> tuple[dict, list[float]] | None:
    os.environ["OCULUS_MODE"] = mode
    os.environ["OCULUS_MESURE"] = "1"  # mesure : on tente même sous le seuil de RAM
    started = time.monotonic()
    try:
        worker = Worker()
    except Exception as error:
        print(f"- {mode} : échec ({error})")
        return None
    loaded = time.monotonic() - started
    probabilities = [worker(text) for text in SENTENCES]
    worker.close()
    info = {**worker.info, "chargement_s": round(loaded, 1)}
    print(f"- {mode} : RAM {info['ram_mo']} Mo (pic {info.get('pic_mo')} Mo), chargement {loaded:.1f} s")
    return info, probabilities


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"RAM libre au départ : {free_ram_mb() or 0:.0f} Mo")
    results = {mode: run(mode) for mode in ("float32", "bfloat16", "int8")}
    reference = results["float32"]
    print("\n| Phrase | " + " | ".join(m for m in results if results[m]) + " |")
    print("|---|" + "---|" * sum(1 for m in results if results[m]))
    for index, text in enumerate(SENTENCES):
        cells = [f"{results[m][1][index]:.2f}" for m in results if results[m]]
        print(f"| {text[:40]}… | " + " | ".join(cells) + " |")
    if reference is None:
        print("\nfloat32 n'a pas pu tourner : dérive non mesurable, modes légers NON validés.")
        return 1
    for mode in ("bfloat16", "int8"):
        if results[mode] is None:
            continue
        drift = max(abs(a - b) for a, b in zip(reference[1], results[mode][1]))
        same = sum((a >= 0.5) == (b >= 0.5) for a, b in zip(reference[1], results[mode][1]))
        verdict = "VALIDABLE" if drift < MAX_DRIFT and same == len(SENTENCES) else "À GARDER INACTIF"
        print(f"\n{mode} : dérive max {drift:.3f}, même côté de 0,5 : {same}/10 → {verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
