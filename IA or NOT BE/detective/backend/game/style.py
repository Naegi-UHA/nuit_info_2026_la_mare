"""Tenue des répliques : rebond sur la réponse, attaques variées, grammaire."""

import re
from typing import Sequence

from backend.tools.text import fold


_STOPWORDS = frozenset(
    "les des une pas que qui est suis pour avec mais dans sur mon ton son mes tes ses "
    "cest c'est jai j'ai tout rien tres bien alors voila aussi comme plus moi toi lui "
    "elle nous vous ils sont ete etre avoir fait quoi donc car par aux cette ces ceux "
    "peu pres moins juste vraiment toute tous encore deja non oui".split()
)
# Aucune annonce de chronomètre : la latence se mesure en silence.
CHRONO_WORDS = re.compile(
    r"\bsecondes?\b|\bchrono\w*|\bvite\b|\brapidement\b|top départ|du tac au tac|sans respirer",
    re.IGNORECASE,
)
_GRAMMAR = re.compile(r"\b([Qq])uel(?= (?:est|était|serait) (?:la|ta|sa|ma|une) )")
_REBOUNDS = (
    "« {mot} », voilà qui mérite une page de mon carnet.",
    "Va pour « {mot} », mon flair prend des notes.",
    "Noté : « {mot} ». Je garde un sourcil levé.",
    "Hmm, « {mot} »… intéressant comme alibi.",
    "Ainsi donc, « {mot} ». Admettons.",
    "Tiens, « {mot} » ! Je n'avais pas vu venir celle-là.",
    "Je souligne « {mot} » deux fois.",
    "Entre nous, « {mot} », ça sent l'indice.",
    "Mon chapeau et moi retenons « {mot} ».",
)


def fix_grammar(line: str) -> str:
    return _GRAMMAR.sub(r"\1uelle", line)


# Mots du décor : citer « detective » ou « nuit » n'a aucun sel.
_SCENERY = frozenset("detective nuit info ecole tester teste test jeu partie question reponse".split())


def quotable_words(answer: str) -> list[str]:
    found = re.findall(r"[^\W\d_]{3,}", answer)
    return [w for w in found if fold(w) not in _STOPWORDS and fold(w) not in _SCENERY]


def best_quote(answer: str) -> str:
    """Le mot à citer, toujours tiré de la DERNIÈRE réponse.

    Réponse de 1 à 3 mots : on la cite en entier. Sinon le nom le plus concret
    possible : pas un verbe à l'infinitif ni un adverbe, le plus long restant.
    """
    words = (answer or "").strip().split()
    if 0 < len(words) <= 3:
        return " ".join(words).strip(" .!?,;…")
    candidates = quotable_words(answer or "")
    nouns = [w for w in candidates if not re.search(r"(?:er|ir|ment|ait|ais)$", fold(w))]
    pool = nouns or candidates
    return max(pool, key=len) if pool else (answer or "").strip()[:20] or "ça"


def attack(line: str) -> str:
    """Premier mot d'une réplique, pour repérer les débuts répétés."""
    match = re.search(r"\w+(?:[-‑']\w+)*", fold(line))
    return match.group().replace("‑", "-") if match else ""


def rebounds_on(line: str, answer: str) -> bool:
    words = quotable_words(answer)
    heard = fold(line)
    return not words or any(fold(w)[:4] in heard for w in words)


_INTERJECTION = re.compile(
    r"^(?:ah|oh|hmm+|hum|alors|allez|ok|tiens|bon|eh bien|dis(?:[-‑ ]moi)?|d'accord)\b[\s,!…:.]*",
    re.IGNORECASE,
)


def has_reaction(line: str) -> bool:
    """Une phrase de réaction précède ou accompagne la question."""
    sentences = [s for s in re.split(r"(?<=[.!?…])\s+", line.strip()) if len(s.split()) > 1]
    return len(sentences) >= 2 and not sentences[0].endswith("?")


def _repeats(line: str, previous: Sequence[str]) -> bool:
    return attack(line) in {attack(p) for p in previous}


def problems(line: str, previous: Sequence[str], answer: str | None) -> list[str]:
    """Ce qui justifie de redemander une réplique (un appel de plus)."""
    found = []
    if _repeats(line, previous):
        found.append(f"ta réplique commence encore par « {attack(line)} » : change d'attaque")
    if answer and not rebounds_on(line, answer) and not has_reaction(line):
        found.append("commence par une réaction taquine qui cite un mot de la dernière réponse")
    return found


def repair(line: str, previous: Sequence[str], answer: str | None) -> str:
    """Dernier recours : retirer l'interjection répétée, sinon écrire le rebond."""
    if _repeats(line, previous):
        shorter = _INTERJECTION.sub("", line, count=1)
        if shorter and shorter != line:
            line = shorter[0].upper() + shorter[1:]
    issues = problems(line, previous, answer)
    if not issues:
        return line
    # Seule l'attaque se répète et la réplique rebondit déjà : on n'ajoute pas
    # une seconde réaction (« Va pour « jsp »… Jsp, voilà qui… »).
    if answer and rebounds_on(line, answer) and has_reaction(line):
        return line
    word = best_quote(answer or "")
    # Jamais deux fois la même tournure dans une partie.
    fresh = [
        t for t in _REBOUNDS
        if not any(t.split("{mot}")[-1] in p and t.split("{mot}")[0] in p for p in previous)
    ]
    for template in fresh or _REBOUNDS:
        candidate = template.format(mot=word)
        if not _repeats(candidate, previous):
            return f"{candidate} {line}"
    return f"{(fresh or _REBOUNDS)[0].format(mot=word)} {line}"
