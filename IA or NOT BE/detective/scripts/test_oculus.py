"""Mesure Oculus : chargement, RAM, durée par réponse, P(IA).

    python scripts/test_oculus.py
"""

import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from backend.tools.emit import threshold
from backend.tools.sensors.hf_detector import ENGINE, free_ram_mb


# Exemples écrits à la main pour ce test.
HUMAN_SHORT = [
    "euh jsp trop, j'ai pas dormi depuis hier là",
    "bah un kebab vite fait avant de venir mdr",
    "chui à la fac avec les potes, on code",
    "non mais sérieux tu me prends pour un robot ?",
    "franchement j'ai la flemme de répondre à ça",
]
# Rédigés par une IA (Claude) dans le style d'un assistant, pas par ChatGPT.
ASSISTANT_STYLE = [
    "Excellente question ! Le petit-déjeuner est un moment essentiel de la journée. Personnellement, je privilégie un repas équilibré composé de céréales complètes, de fruits frais et d'une boisson chaude.",
    "Il est important de noter que la restauration rapide présente à la fois des avantages et des inconvénients. D'une part, elle offre un gain de temps considérable ; d'autre part, sa consommation régulière peut nuire à la santé.",
    "Je me trouve actuellement dans un environnement calme et propice à la réflexion. On peut y percevoir le léger bourdonnement des ordinateurs ainsi que quelques conversations discrètes en arrière-plan.",
    "Une conversation réussie repose avant tout sur l'écoute active, le respect mutuel et la clarté des échanges. Elle permet à chacun d'exprimer son point de vue tout en restant ouvert à celui des autres.",
    "Je comprends tout à fait votre curiosité. Cependant, je tiens à préciser que mes réponses sont formulées avec soin afin de vous apporter les informations les plus pertinentes possibles.",
]


def saved_answers() -> list[tuple[str, str]]:
    found = []
    for number, path in enumerate(sorted((ROOT / "games").glob("partie-*.json")), 1):
        game = json.loads(path.read_text(encoding="utf-8"))
        label = game["verdict"]["label"]
        for answer in game["answers"]:
            text = (answer.get("raw_text") or answer.get("text") or "").strip()
            found.append((f"partie {number} ({label}) t{answer['number']}", text))
    return found


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"Python : {sys.executable}")
    print(f"RAM libre avant : {free_ram_mb() or 0:.0f} Mo")
    started = time.monotonic()
    ENGINE.start()
    ENGINE.wait()
    print(f"Chargement : {time.monotonic() - started:.1f} s ; état : {ENGINE.status()}")
    if ENGINE.state != "actif":
        return 1
    # Sous Windows, le python de .venv est un lanceur : on compte aussi ses enfants.
    root = psutil.Process(ENGINE.worker.pid)
    infos = [p.memory_info() for p in (root, *root.children(recursive=True))]
    print(f"RAM du processus modèle : {sum(i.rss for i in infos) / 1e6:.0f} Mo "
          f"(pic : {sum(getattr(i, 'peak_wset', i.rss) for i in infos) / 1e6:.0f} Mo)")
    print(f"RAM libre après : {free_ram_mb() or 0:.0f} Mo")
    # La fiche remplit à 512 tokens ; sans remplissage le résultat doit être le même.
    sample = ASSISTANT_STYLE[0]
    for pad in (False, True):
        started = time.monotonic()
        value = ENGINE.worker(sample, pad)
        print(f"Contrôle {'avec' if pad else 'sans'} remplissage à 512 : "
              f"P(IA) = {value:.4f} en {time.monotonic() - started:.2f} s")

    minimum = threshold("oculus_mots_min")
    rows = (
        saved_answers()
        + [("humain court", t) for t in HUMAN_SHORT]
        + [("style assistant", t) for t in ASSISTANT_STYLE]
    )
    durations = []
    print("\n| Source | Réponse | Mots | P(IA) | En jeu | Durée |")
    print("|---|---|---|---|---|---|")
    for source, text in rows:
        started = time.monotonic()
        probability = ENGINE.predict(text)
        seconds = time.monotonic() - started
        durations.append(seconds)
        count = len(text.split())
        short = text.replace("\n", " ")
        short = short if len(short) <= 60 else short[:57] + "…"
        used = "compte" if count >= minimum else "abstention"
        value = "erreur" if probability is None else f"{probability:.1%}"
        print(f"| {source} | {short} | {count} | {value} | {used} | {seconds:.2f} s |")
    durations.sort()
    print(f"\nDurée par réponse : médiane {durations[len(durations) // 2]:.2f} s, "
          f"max {durations[-1]:.2f} s ; {len(rows)} réponses.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
