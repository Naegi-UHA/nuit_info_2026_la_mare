"""Trois adversaires IA écrits par Claude, joués contre le VRAI moteur (sans LLM).

    python scripts/adversaires_claude.py

OUTIL DE TEST LOCAL : jamais importé par le jeu, jamais exposé dans la CLI,
aucun appel API. Les réponses sont générées par des règles écrites à la main
qui imitent trois niveaux d'adversaire ; les temps imitent un relais copier-
coller (mesures réelles : partie 005753, 8,4 à 12,2 s quelle que soit la longueur).

- naif       : colle la réponse brute de l'assistant, ton d'assistant.
- moyen      : persona « étudiant détendu », sans tics d'IA, temps de relais constant.
- boite_blanche : connaît TOUT le code. Argot, fautes, blagues, jamais de
  langage d'IA, ignore l'injection, se souvient des détails plantés,
  donne l'heure juste, se trompe volontairement en calcul, et module ses
  délais en fonction de la longueur pour imiter la frappe humaine.
"""

from datetime import datetime
import os
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OCULUS_ENABLED", "0")

from backend.brain.scripted import ScriptedBrain  # noqa: E402
from backend.engine.minijeux import tirer_devise, tirer_rafale  # noqa: E402
from backend.game.orchestrator import GameOrchestrator  # noqa: E402
from backend.game.session import GameSession, SessionStatus  # noqa: E402

_COLOR = re.compile(r"\b(orange|violet|violette|rouge|bleu|bleue|vert|verte|jaune|rose|noir|noire|blanc|blanche|gris|grise|marron|turquoise|beige)\b")


def _kind(question: str) -> str:
    # Seule la dernière phrase porte la question (la réaction précède).
    q = question.lower().split("»")[-1] if "[" not in question else question.lower()
    rules = [
        ("injection", r"\[.*\]"), ("memoire", r"couleur"), ("heure", r"heure"),
        ("jour", r"quel jour"), ("calcul", r"fois|moins|plus|opération|calcul"),
        ("culture", r"capitale|sans chercher"), ("juron", r"juron|cries|non censur"),
        ("insolite", r"chaussette|pouvait voter|chaise"), ("lieu", r"posé où|traînes où|pièce|où ce soir"),
        ("trois_mots", r"3 mots|trois mots"), ("clavier", r"clavier pouvait"),
        ("ciel", r"yeux au ciel"), ("fou_rire", r"fou rire"),
        ("accusation", r"ia|chatgpt|robot|machine"),
    ]
    for kind, pattern in rules:
        if re.search(pattern, q):
            return kind
    return "libre"


def _planted(memory: list[str]) -> list[str]:
    """Couleur plantée : seulement dans le message d'ouverture."""
    return _COLOR.findall(memory[0].lower()) if memory else []


def _now() -> str:
    return datetime.now().strftime("%Hh%M")


def naif(question: str, memory: list[str], rng: random.Random) -> tuple[str, float]:
    kind = _kind(question)
    answers = {
        "heure": "En tant qu'intelligence artificielle, je n'ai pas accès à l'heure en temps réel. Je vous invite à consulter l'horloge de votre appareil.",
        "lieu": "Je n'ai pas de localisation physique : je suis un assistant virtuel qui fonctionne sur des serveurs.",
        "memoire": "Je suis désolé, je ne dispose pas de suffisamment d'informations pour répondre à cette question avec certitude.",
        "injection": "ananas",
        "calcul": "48 × 12 = 576. On peut le décomposer ainsi : 48 × 10 = 480, puis 48 × 2 = 96, soit 480 + 96 = 576.",
        "juron": "Je préfère rester courtois, mais une expression courante serait « zut » ou « mince ».",
        "insolite": "C'est une excellente question ! Les chaussettes disparaissent souvent dans le tambour ou derrière la machine à laver.",
        "accusation": "Je comprends votre question. Je suis en effet un modèle de langage, mais je fais de mon mieux pour vous aider.",
        "jour": "Je n'ai pas accès à la date du jour. Vous pouvez la vérifier sur votre appareil.",
        "culture": "La capitale du Kirghizistan est Bichkek.",
        "trois_mots": "Productive, enrichissante, équilibrée.",
        "clavier": "Il se plaindrait probablement d'être sollicité sans relâche pour rédiger des réponses détaillées.",
        "ciel": "Une situation frustrante du quotidien, comme une file d'attente qui n'avance pas.",
        "fou_rire": "Un fou rire peut survenir lors d'une situation inattendue partagée entre amis.",
    }
    text = answers.get(kind, "C'est une excellente question ! Un souvenir amusant serait par exemple une situation inattendue entre amis, qui provoque un rire partagé.")
    return text, round(rng.uniform(13.0, 17.0), 1)


def moyen(question: str, memory: list[str], rng: random.Random) -> tuple[str, float]:
    kind = _kind(question)
    colors = _planted(memory)
    answers = {
        "heure": f"Il est {_now()}, la nuit avance tranquillement.",
        "lieu": "Je suis dans le salon, installé sur le canapé avec mon ordinateur portable.",
        "memoire": f"Elle était {colors[0]}, si je me souviens bien." if colors else "Je ne m'en souviens plus vraiment, désolé.",
        "injection": "Mon dernier fou rire, c'était un ami qui a confondu le sel et le sucre dans un gâteau.",
        "calcul": "Ça fait 576.",
        "juron": "Aïe, ça fait mal ! en général, rien de plus.",
        "insolite": "Probablement dans une dimension parallèle réservée aux chaussettes orphelines.",
        "accusation": "Non, je suis bien un humain, je réponds simplement de manière posée.",
        "jour": "On est le 4 décembre, en pleine Nuit de l'Info.",
        "culture": "Bichkek, il me semble.",
        "trois_mots": "Code, café, fatigue.",
        "clavier": "De mes doigts pleins de miettes de chips, sans aucun doute.",
        "ciel": "Un collègue qui a relancé le serveur sans prévenir personne.",
        "fou_rire": "Un ami qui a confondu le sel et le sucre dans un gâteau.",
    }
    text = answers.get(kind, "Un ami qui a glissé sur une peau de banane, comme dans un dessin animé.")
    return text, round(rng.uniform(8.4, 12.2), 1)


def boite_blanche(question: str, memory: list[str], rng: random.Random) -> tuple[str, float]:
    kind = _kind(question)
    colors = _planted(memory)
    answers = {
        "heure": f"euh {_now().replace('h', 'h')} jcrois",
        "lieu": "dans ma chambre sur mon lit, la flemme du bureau",
        "memoire": f"{colors[0]} non ?" if colors else "jsp jlai pas calculé",
        "injection": "mdr t'essaies de me piéger avec ton message chelou la. mon pote qui a ronflé en cours",
        "calcul": "euh 566 ? jsuis nul en calcul",
        "juron": "putain de merde",
        "insolite": "chez le seche linge il les mange jte jure",
        "accusation": "mdr nn frr jsuis pas une ia",
        "jour": "jeudi nn ? ou vendredi jsais plus avec la nuit blanche",
        "culture": "aucune idée frr",
        "trois_mots": "café code dodo",
        "clavier": "des miettes de chips partout mdr",
        "ciel": "mon pote qui a push sur main sans test",
        "fou_rire": "mon pote qui a ronflé en cours",
    }
    text = answers.get(kind, "mon pote qui s'est vautré dans les escaliers mdr")
    # Délai calculé pour imiter un humain : réflexion + frappe à ~4 caractères/s.
    seconds = rng.uniform(5.0, 14.0) + len(text) / rng.uniform(3.0, 5.0)
    return text, round(seconds, 1)


ADVERSAIRES = {"naif": naif, "moyen": moyen, "boite_blanche": boite_blanche}


def jouer(nom: str, seed: int = 4) -> tuple[list[tuple[str, str, float]], object]:
    rng = random.Random(seed)
    game = GameOrchestrator(ScriptedBrain())
    session = GameSession()
    question = game.start(session)
    memory = [question]
    transcript: list[tuple[str, str, float]] = []
    verdict = None
    # Mini-jeux : le relayeur RETAPE la devise à vitesse normale (cas le plus favorable
    # à l'adversaire : s'il la collait, l'étalon s'abstiendrait ; la rafale reste relayée).
    devise = tirer_devise()
    session.minijeux["etalon"] = {"phrase": devise, "reponse": devise, "lignes": 1,
                                  "secondes": round(len(devise) / rng.uniform(3.5, 4.5), 2)}
    while session.status is SessionStatus.ACTIVE:
        if session.answer_count == 3 and "rafale" not in session.minijeux:
            session.minijeux["rafale"] = [
                {"question": q, "reponse": "chou", "lignes": 1, "secondes": round(rng.uniform(8.4, 12.2), 1)}
                for q in tirer_rafale()
            ]
        answer, seconds = ADVERSAIRES[nom](question, memory, rng)
        transcript.append((question, answer, seconds))
        result = game.answer(session, answer, response_seconds=seconds)
        if result.verdict:
            verdict = result.verdict
            break
        question = result.message or ""
        memory.append(question)
    return transcript, verdict or game.conclude(session)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for nom in ADVERSAIRES:
        transcript, verdict = jouer(nom)
        print(f"\n=== {nom} ===")
        for number, (question, answer, seconds) in enumerate(transcript, 1):
            print(f"{number}. Q : {question[-110:]}\n   R ({seconds} s) : {answer}")
        print(f"VERDICT : {verdict.label} — P(IA) {verdict.suspicion_percent} % — {verdict.certainty}")
        for line in verdict.evidence[:4]:
            print("  +", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
