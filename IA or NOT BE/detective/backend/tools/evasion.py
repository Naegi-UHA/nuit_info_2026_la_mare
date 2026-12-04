"""Esquive, humour, insolence : des réflexes HUMAINS, jamais un indice d'IA.

Blague, sous-entendu, refus de répondre, « ça te regarde pas », question
renvoyée au détective. Recherche : Jones & Bergen 2025 (arXiv 2503.23674),
Jannai et al. 2023 (arXiv 2305.20010).
"""

import re
from typing import Any, Sequence

from backend.tools.text import fold, words


_EVASION = re.compile(
    r"\b(?:"
    # refus, insolence
    r"ca te regarde|ca vous regarde|ca te concerne|t'?occupe|occupe[- ]toi|mele[- ]toi|"
    r"tes oignons|tes affaires|c'?est perso|c'?est prive|pas envie|j'?ai pas envie|"
    r"je (?:te |vous )?(?:le )?dirai pas|je (?:le )?dis pas|je reponds? pas|je repondrai pas|"
    r"je prefere pas|j'?prefere pas|je passe|joker|no comment|sans commentaire|"
    r"je joue pas|j'?ai pas a te|pas oblige|t'?es qui (?:toi|pour)|de quoi je me mele|"
    r"lache[- ]moi|laisse[- ]moi tranquille|va te faire|ta gueule|osef|balek|on s'?en fout|"
    r"relou|chiant|saoulant|soulant|m'?en fous|m'?en fiche|rien a (?:faire|foutre)|"
    # humour, sous-entendu, mystère
    r"coquin\w*|bizarre\w*|louche\w*|chelou\w*|secret\w*|confidentiel\w*|mystere\w*|"
    r"devine|a toi de deviner|tu (?:le )?sauras pas|ca reste entre nous|"
    r"batcave|sur la lune|dans ton cul|chez ta (?:mere|soeur)|hihi|hehe|"
    # moquerie sur l'entourage du détective (« ta sœur », « ton futur beau-frère »)
    r"ta (?:petite amie|copine|meuf|femme|soeur|sœur|seur|mere|daronne|grand[- ]?mere|tante|cousine)|"
    r"ton (?:futur |frere|pere|daron|cousin|oncle)\w*|beau[- ]?frere|belle[- ]?(?:mere|soeur|sœur)|"
    # question renvoyée
    r"et toi|pourquoi tu (?:veux|demandes)|ca t'?interesse|t'?es curieux|trop curieux|"
    r"curieux toi"
    r")\b"
    r"|😏|😂|🤣|😜|😉|🙃|🤫|;\)|;-\)"
)


# Sur-précision moqueuse : « 23h 54 et 12 sec 4 centièmes ».
_MOCK_PRECISION = re.compile(
    r"\d+\s*(?:s|sec\w*)\b\D{0,12}\d+\s*(?:centi\w*|milli\w*)|\bcentiemes?\b|\bmillisecondes?\b"
    r"|\bnanosecondes?\b|\bpile poil\b"
)


_LONG_ANSWER = 30


def evasion(text: str, allow_question: bool = True) -> str | None:
    """Renvoie l'expression d'esquive ou d'humour trouvée, sinon None."""
    folded = fold(text)
    # Un long texte soigné n'est pas une vanne : « Et toi ? » à la fin d'un
    # pavé est un réflexe d'assistant, pas de l'insolence.
    if len(words(text)) > _LONG_ANSWER:
        return None
    if _MOCK_PRECISION.search(folded):
        return "sur-précision moqueuse"
    found = _EVASION.search(folded)
    if found:
        return found.group(0).strip()
    stripped = folded.strip()
    # Question courte renvoyée au détective (« et toi ? », « tu crois ? »).
    if allow_question and stripped.endswith("?") and len(words(text)) <= 6 and re.search(r"\b(?:toi|tu|t'?)\b", stripped):
        return "question renvoyée"
    return None


def evasion_turns(records: Sequence[Any]) -> dict[int, str]:
    """Tours où les règles voient de l'humour, du troll ou une esquive.

    Au piège mémoire, un « ? » final n'est pas une question renvoyée : c'est
    une hésitation sur le souvenir.
    """
    found: dict[int, str] = {}
    for record in records:
        memory = record.turn.get("piege") == "memoire"
        from backend.tools.style_checks import _AI_LANGUAGE  # import tardif : cycle

        if _AI_LANGUAGE.search(fold(record.text)):
            continue  # langage d'assistant : jamais compté comme humour
        hit = evasion(record.text, allow_question=not memory)
        if hit:
            found[record.number] = hit
    return found
