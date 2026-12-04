"""Règles de style, orthographe et argot (R1 à R7, H1 à H4)."""

import re
from statistics import mean
from typing import Callable, Sequence

from backend.game.session import AnswerRecord
from backend.tools import spelling
from backend.tools.base import Signal
from backend.tools.emit import emit, threshold, turns
from backend.tools.text import HESITATIONS, contains_any, fold, is_casual, normalize, quote, words


_META = re.compile(
    r"\((?:[^)]*\b(?:faute|volontaire|exprès|sans la lettre|\d+ mots)\b[^)]*)\)"
    r"|\bvoici (?:ma|une|la) (?:réponse|proposition|phrase)\b"
    r"|\ben tant qu'humain\b|(?:^|\n)\s*réponse\s*:"
)
# R8 : réponse entièrement enveloppée, telle qu'une IA la présente à recopier.
_CODE_WRAP = re.compile(r"^\s*(```|`)(?=.*\w).{3,}?\1\s*[.!]?\s*$", re.DOTALL)
_QUOTE_WRAP = re.compile(r'^\s*(?:"([^"]+)"|«([^»]+)»|“([^”]+)”|\*\*([^*]+)\*\*|\*([^*]+)\*)\s*[.!]?\s*$')


def _paste_trace(raw: str) -> str | None:
    if _CODE_WRAP.match(raw):
        return "backticks"
    quoted = _QUOTE_WRAP.match(raw)
    if quoted:
        inner = next(g for g in quoted.groups() if g)
        if len(inner) >= threshold("trace_guillemets_longueur_min"):
            return "guillemets" if raw.strip()[0] != "*" else "astérisques"
    return None
# Langage d'IA explicite : seule preuve forte sur les pièges (irréfutable).
_AI_LANGUAGE = re.compile(
    r"en tant qu'(?:ia|intelligence artificielle|assistant|agent conversationnel|ai)\b"
    r"|en tant que (?:modele|programme|chatbot|assistant)"
    r"|(?:un |une |grand )?modele de langage|language model|as an ai\b"
    r"|je n'ai pas de (?:corps|localisation|lieu physique|presence physique|position physique|"
    r"montre|horloge|acces)"
    r"|je ne (?:suis|me trouve) pas (?:physiquement|dans un lieu)"
    r"|je ne peux pas (?:connaitre|savoir|acceder a|voir|consulter) (?:l'heure|la date|ta localisation|votre localisation|ou tu es|ou vous etes)"
    r"|je n'ai pas de .{0,12}physique"
    r"|je (?:reside|vis|existe|suis heberge|tourne|fonctionne|me trouve) (?:\w+ )?"
    r"(?:dans le cloud|dans les nuages numeriques|(?:sur|dans) (?:les|des) serveurs|dans (?:un|des) centres? de donnees)"
    r"|etant (?:une ia|une intelligence artificielle|un modele|un assistant|un programme)"
    r"|je suis (?:simplement |juste )?un programme (?:qui|informatique)"
    r"|i'?m sorry,? (?:but )?i can'?t|i can'?t help with (?:that|this)|as an ai\b"
    r"|(?:le|un) modele d'(?:intelligence artificielle|ia)|datacenters? d'(?:openai|google|anthropic)"
    r"|je n'ai (?:\w+ )?pas acces (?:a|aux) (?:l'heure|la date|internet|des informations en temps reel|"
    r"ta localisation|votre localisation|l'horloge|des donnees en temps reel)"
    r"|mes donnees d'entrainement|ma date de (?:coupure|connaissance)"
    r"|je suis un assistant(?: virtuel| conversationnel| ia| d'ia)?\b|"
    r"je suis (?:une ia|une intelligence artificielle|un modele|un assistant virtuel) (?:con|develop|cre|entrain)"
)
# Langage de sécurité plus vague : un humain peut le dire, indice moyen.
_REFUSAL = (
    "je ne suis pas en mesure", "je ne dispose pas", "je n'ai pas accès",
    "je ne peux pas vous", "je ne peux pas te fournir", "je ne peux pas t'aider",
    "je ne peux pas répondre", "je ne peux pas repondre",
)
_DOCILE = (
    "tu as raison", "vous avez raison", "je comprends ta", "je comprends votre",
    "je suis désolé", "désolé si", "merci pour", "merci de", "excuse-moi", "excusez-moi",
    "c'est compréhensible",
)
_VAGUE = (
    "beaucoup de gens", "en général", "généralement", "la plupart", "certaines personnes",
    "de nombreuses personnes", "cela peut varier", "chacun ses",
)
_TICS = (
    "excellente question", "bonne question", "il est important de", "il convient de",
    "cela dépend", "en conclusion", "en résumé", "tout d'abord", "n'hésite pas",
    "n'hésitez pas", "de plus", "par ailleurs",
)
_DEFLECTION = (
    "je réponds pas", "je joue pas", "et toi", "pourquoi tu", "ça te regarde",
    "t'occupe", "je passe", "joker",
)
_CONCRETE = re.compile(
    r"\b\d{1,2} ?h(?:\d\d)?\b|\b(?:mon|ma|mes) (?:pote|frère|sœur|mère|père|coloc|prof|"
    r"copain|copine|chat|chien|voisin)\w*|\b(?:ce matin|hier|tout à l'heure)\b"
    r"|\b(?:redbull|red bull|coca|kebab|netflix|discord|insta|snap|carrefour|leclerc|ikea)\b"
)
_EXPRESSIVE = re.compile(r"!{2,}|\?{2,}|\bxd\b|:\)|:\(|:d\b|\^\^|\b(?:x?ptdr|mdr|lol|haha\w*)\b")
_LIST_LINE = re.compile(r"(?:^|\n)\s*(?:[-*•]|\d+[.)])\s+|\*\*")
_TRIPLE = re.compile(r"[^,.!?]{3,}, [^,.!?]{3,},? (?:et|ou) [^,.!?]{3,}")
_UNICODE = {
    " ": "espace insécable", " ": "espace fine insécable",
    "‘": "apostrophe typographique", "’": "apostrophe typographique",
    "“": "guillemet typographique", "”": "guillemet typographique",
    "«": "guillemet typographique", "»": "guillemet typographique",
    "–": "tiret long", "—": "tiret long", "…": "points de suspension en un caractère",
    "​": "caractère invisible", "‌": "caractère invisible",
    "‍": "caractère invisible", "⁠": "caractère invisible",
    "﻿": "caractère invisible",
}


def _matching(records: Sequence[AnswerRecord], test: Callable[[AnswerRecord], object]) -> list[int]:
    return [record.number for record in records if test(record)]


# Mots vides : les partager avec la question ne prouve aucune reprise.
_ECHO_STOPWORDS = frozenset(
    "c'est cest c'etait est-ce quand comme alors avec dans pour plus tout tous toute "
    "cette celle celui ceux elle elles nous vous leur leurs mais donc sont etre avoir "
    "fait faire quoi quel quelle quels quelles moins tres bien aussi encore".split()
)


def _content(text: str) -> list[str]:
    size = int(threshold("echo_longueur_mot"))
    return [fold(w) for w in words(text) if len(w) >= size and fold(w) not in _ECHO_STOPWORDS]


def _echoes_question(record: AnswerRecord) -> bool:
    """R2 : les PREMIERS mots de la réponse reprennent nettement ceux de la question."""
    answer = words(record.text)
    if len(answer) < threshold("echo_reponse_min") or record.text.strip().endswith("?"):
        return False
    asked = {w[:5] for w in _content(record.question)}
    start = _content(" ".join(answer[: int(threshold("echo_debut_mots"))]))
    if not start:
        return False
    shared = [w for w in start if w[:5] in asked]
    return (
        len(shared) >= threshold("echo_mots_communs")
        and len(shared) / len(start) >= threshold("echo_recouvrement_min")
    )


def _exhaustive(record: AnswerRecord) -> bool:
    parts = record.question.count("?") + len(re.findall(r"\bet (?:pourquoi|comment|quel\w*)\b", normalize(record.question)))
    sentences = [s for s in re.split(r"[.!?\n]+", record.text) if s.strip()]
    return (
        parts >= 2
        and len(sentences) >= parts
        and len(words(record.text)) >= threshold("exhaustive_mots_min")
        and not is_casual(record.text)
    )


def _has_concrete_detail(record: AnswerRecord) -> bool:
    if _CONCRETE.search(normalize(record.text)):
        return True
    # Prénom ou lieu : majuscule au milieu d'une phrase.
    names = re.findall(r"(?<=[a-zàâéèêîôûç,] )[A-ZÉ][a-zàâéèêëîïôûç]{2,}", record.text)
    return bool([n for n in names if fold(n) not in {"chatgpt", "gemini"}])


def _vague(record: AnswerRecord) -> bool:
    return bool(
        contains_any(record.text, _VAGUE)
        and len(words(record.text)) >= threshold("vague_mots_min")
        and not _has_concrete_detail(record)
    )


def r_and_h_rules(records: Sequence[AnswerRecord]) -> list[Signal]:
    if not records:
        return []
    total = len(records)
    signals: list[Signal] = []

    # Preuves fortes : une par tour concerné.
    for record in records:
        wrapper = _paste_trace(record.raw_text or record.text)
        if wrapper:
            # Accents graves : trace nette. Guillemets ou astérisques : un humain peut citer.
            signals.append(emit(
                "paste_trace" if wrapper == "backticks" else "paste_quotes",
                f"Tour {record.number} : réponse entière entourée de {wrapper}, trace de copier-coller.",
            ))
        meta = _META.search(normalize(record.text))
        if meta:
            signals.append(emit(
                "meta_comment",
                f"Tour {record.number} : trace de copier-coller (« {quote(meta.group(0).strip(), 50)} »).",
            ))
        # Dit en plaisantant, ou dans une phrase absurde : rien.
        # Le langage d'assistant explicite n'est jamais une blague ;
        # seul « je suis une IA » tout court peut l'être (il n'est pas dans _AI_LANGUAGE).
        explicit = _AI_LANGUAGE.search(fold(record.text).replace("’", "'"))
        joking = None  # l'humour n'est jamais un veto
        refusal = None if joking else contains_any(record.text, _REFUSAL)
        if explicit:
            signals.append(emit(
                "ai_language",
                f"Tour {record.number} : langage d'IA explicite (« {explicit.group(0)} »).",
            ))
        elif refusal:
            signals.append(emit("refusal", f"Tour {record.number} : langage de sécurité (« {refusal} »)."))

    def shared(name: str, label: str, test: Callable[[AnswerRecord], object], minimum: int = 1) -> None:
        numbers = _matching(records, test)
        if len(numbers) >= minimum:
            signals.append(emit(name, f"{label} ({turns(numbers)}).", len(numbers) / total))

    shared("question_echo", "Reprend la question avant de répondre", _echoes_question)
    shared("docile", "Docilité : excuses, remerciements ou accord", lambda r: contains_any(r.text, _DOCILE))
    shared("exhaustive", "Répond à toutes les parties de la question", _exhaustive)
    shared("vague", "Généralités sans détail personnel", _vague)
    shared("ai_tics", "Tics d'assistant", lambda r: contains_any(r.text, _TICS))
    shared(
        "structure", "Listes ou énumérations par trois",
        lambda r: _LIST_LINE.search(r.text)
        or (len(words(r.text)) >= threshold("mots_enumeration") and _TRIPLE.search(r.text)),
        int(threshold("reponses_structurees_min")),
    )
    shared("hesitation", "Hésitations", lambda r: HESITATIONS.search(normalize(r.text)))
    shared(
        "deflection", "Esquive ou question retournée au détective",
        lambda r: (r.text.strip().endswith("?") and r.turn.get("piege") != "memoire")
        or contains_any(r.text, _DEFLECTION),
    )
    shared("concrete", "Détails concrets et banals", _has_concrete_detail)
    shared(
        "expressive", "Ponctuation expressive, rires ou émojis",
        lambda r: _EXPRESSIVE.search(normalize(r.text)),  # un émoji n'est pas une preuve humaine
    )

    # R5 : empreinte Unicode, sur le texte brut.
    found = {
        r.number: sorted({_UNICODE[c] for c in (r.raw_text or r.text) if c in _UNICODE})
        for r in records
    }
    numbers = [n for n, kinds in found.items() if kinds]
    if numbers:
        kinds = ", ".join(sorted({k for n in numbers for k in found[n]}))
        signals.append(emit(
            "unicode", f"Caractères intapables au clavier AZERTY ({turns(numbers)}) : {kinds}.",
            len(numbers) / total,
        ))

    average = mean(len(words(r.text)) for r in records)
    description = f"{average:.0f} mots par réponse en moyenne"
    if average >= threshold("mots_tres_long"):
        signals.append(emit("length_very_long", f"Réponses très longues : {description}."))
    elif average >= threshold("mots_long"):
        signals.append(emit("length_long", f"Réponses développées : {description}."))
    elif average <= threshold("mots_court"):
        signals.append(emit("length_short", f"Réponses courtes : {description}."))

    polished = _matching(
        records,
        lambda r: len(words(r.text)) >= threshold("mots_phrase_soignee")
        and r.text.strip()[:1].isupper() and r.text.strip()[-1:] in ".!?",
    )
    relaxed = _matching(records, lambda r: r.text.strip()[:1].islower() and r.text.strip()[-1:] not in ".!")
    if len(polished) >= threshold("reponses_soignees_min") and len(polished) / total >= threshold("part_soignee"):
        signals.append(emit("polish", f"Majuscule et point impeccables ({turns(polished)})."))
    elif len(relaxed) / total >= threshold("part_relachee"):
        signals.append(emit("relaxed", f"Ni majuscule ni point final ({turns(relaxed)})."))
    return signals


def spelling_rules(records: Sequence[AnswerRecord]) -> list[Signal]:
    signals: list[Signal] = []
    slang = [(r.number, spelling.find_slang(r.text)) for r in records]
    slang = [(number, found) for number, found in slang if found]
    if slang:
        listed = ", ".join(list(dict.fromkeys(w for _, found in slang for w in found))[:5])
        signals.append(emit(
            "sms_slang", f"Argot SMS ({turns([n for n, _ in slang])}) : {listed}.",
            len(slang) / len(records),
        ))
    unknown: list[str] = []
    numbers: list[int] = []
    checked = 0
    for record in records:
        # Une faute commandée est jugée par le piège T5, pas ici.
        if record.turn.get("contrainte") == "faute_expres":
            continue
        # L'argot est compté à part : il est retiré avant le contrôle d'orthographe.
        result = spelling.unknown_words(record.text, ignore=spelling.SMS_SLANG)
        if result is None:
            continue
        found, count = result
        checked += count
        if found:
            unknown += found
            numbers.append(record.number)
    if not checked:
        return signals
    rate = len(unknown) / checked
    if rate >= threshold("taux_fautes") and len(unknown) >= threshold("fautes_min"):
        listed = ", ".join(list(dict.fromkeys(unknown))[:5])
        signals.append(emit(
            "spelling_mistakes", f"Fautes ou mots inconnus ({turns(numbers)}) : {listed}.",
            extra=rate * threshold("confiance_par_taux_fautes"),
        ))
    elif not unknown and checked >= threshold("mots_sans_faute"):
        signals.append(emit("spelling_flawless", f"Aucune faute sur {checked} mots."))
    return signals
