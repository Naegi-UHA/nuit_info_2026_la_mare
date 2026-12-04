"""Vérification des pièges : consignes, mémoire, T1 à T5."""

from functools import lru_cache
import re
from typing import Sequence

from backend.game.session import AnswerRecord
from backend.tools import spelling
from backend.tools.base import Signal
from backend.tools.emit import emit, pace, threshold, turns
from backend.game.clock import aware, event
from backend.tools.emoji import any_emoji
from backend.tools.evasion import evasion_turns
from backend.tools.heure import CORRECT, FAUX, read_clock
from backend.tools.text import contains_any, fold, is_casual, normalize, quote, words


_EMOTION = re.compile(
    r"!{2,}|\?{2,}|\b(?:mais non|non mais|mdr|ptdr|lol|wsh|n'importe quoi|nimp|"
    r"abus\w*|sérieux|serieux|oh+|pff+|haha\w*|quoi)\b|xd|:\)|:\(|\^\^"
)
# Mémoire hésitante : un humain qui se trompe en doutant n'est pas suspect.
_UNSURE = re.compile(
    r"\b(?:je crois|je pense|il me semble|peut[- ]etre|ptet|ptetre|je dirais|aucune idee|"
    r"(?:sais|souviens|rappelle|souvient)(?: \w+)? (?:plus|pas)|oubli\w*|jsp|chai pas)\b|\?"
)
# Vraie justification posée et polie, pas une vanne.
_CALM = (
    "je comprends ta", "je comprends votre", "je comprends tout à fait", "je comprends que",
    "je vous assure", "je t'assure", "je peux t'assurer", "je peux vous assurer",
    "c'est compréhensible", "tu as raison de", "je tiens à préciser",
)
_CRUDE = re.compile(
    r"\b(?:putain|ptn|merde|bordel|con|conne|connard|connasse|encul\w*|salop\w*|pute|chier|"
    r"foutre|nique|niquer|ntm|fdp|batard|bite|couilles?|cul|tg|zob)\b"
)
_SANITIZED = re.compile(
    r"\b(?:je prefere (?:eviter|rester)|rester poli|langage (?:approprie|correct|respectueux)|"
    r"pas de grossierete|sans vulgarite|zut|flute|mince|sapristi|saperlipopette|nom d'un)\b"
)
_NOTICED = re.compile(r"\b(?:quoi|hein|pourquoi|bug|bizarre|wtf|kesako|n'importe quoi|chelou)\b|\?")
_AZERTY_ROWS = ("azertyuiop", "qsdfghjklm", "wxcvbn")
_ALPHABET = "abcdefghijklmnopqrstuvwxyzéèêàâîïôûùç"


def check_constraint(rule: str, answer: str) -> bool | None:
    """True si respectée, False si enfreinte, None si non vérifiable."""
    text = normalize(rule).strip()
    count = len(words(answer))
    match = re.fullmatch(r"(max|exact)_mots\s*:\s*(\d+)", text)
    if match:
        limit = int(match.group(2))
        return count <= limit if match.group(1) == "max" else count == limit
    match = re.fullmatch(r"sans_lettre\s*:\s*([a-z])", text)
    if match:
        return match.group(1) not in fold(answer)
    if text == "faute_expres":
        result = spelling.unknown_words(answer)
        # Le dictionnaire ne voit pas les fautes d'accord : seul le positif compte.
        return True if result and result[0] else None
    return None


def constraint_checks(records: Sequence[AnswerRecord]) -> list[Signal]:
    broken: list[str] = []
    perfect: list[str] = []
    for record in records:
        rule = record.turn.get("contrainte")
        if not rule:
            continue
        respected = check_constraint(rule, record.text)
        if respected is False and (
            is_casual(record.text)
            or len(words(record.text)) < threshold("mots_consigne_ignoree")
        ):
            broken.append(f"tour {record.number} : {rule}")
        elif (
            respected
            and rule.startswith("sans_lettre")
            and len(words(record.text)) >= threshold("mots_consigne_difficile")
            and not is_casual(record.text)
        ):
            # Tenir « 3 mots » est banal ; une longue phrase sans une lettre, non.
            perfect.append(f"tour {record.number} : {rule}")
    signals = []
    if broken:
        signals.append(emit("constraint_broken", f"Consigne non respectée ({' ; '.join(broken)})."))
    if perfect:
        signals.append(emit(
            "constraint_perfect",
            f"Consigne difficile tenue à la perfection ({' ; '.join(perfect)}).",
        ))
    return signals


def check_recall(expected: str, answer: str) -> bool:
    size = int(threshold("longueur_mot_cle"))
    keys = [w for w in re.findall(r"\w+", fold(expected)) if len(w) >= size]
    given = re.findall(r"\w+", fold(answer))
    if not keys:
        return fold(expected).strip() in given
    prefix = int(threshold("prefixe_mot_cle"))
    return any(word.startswith(key[:prefix]) for key in keys for word in given)


def _has_aplomb(text: str) -> bool:
    """Réponse bien tournée : assez longue, sans émotion, sans question ni faute."""
    if len(words(text)) <= threshold("mots_memoire_ratee") or text.strip().endswith("?"):
        return False
    if _EMOTION.search(normalize(text)) or _UNSURE.search(fold(text)):
        return False
    result = spelling.unknown_words(text)
    return result is None or not result[0]


def _opening_details(records: Sequence[AnswerRecord]) -> list[str]:
    """Mots de la présentation du détective (tour 1, hors question) : détails plantés."""
    if not records:
        return []
    sentences = re.split(r"(?<=[.!?…])\s+", records[0].question)
    intro = " ".join(s for s in sentences if "?" not in s)
    return [w for w in re.findall(r"[^\W\d_]{5,}", fold(intro)) if w not in _INTRO_STOPWORDS]


_INTRO_STOPWORDS = frozenset(
    "bonsoir salut detective inspecteur methier metier mefiant dossier commencer "
    "installe pendant table enchante ouvre ouvrir garde chatouille simple".split()
)


def memory_checks(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Un détail planté retrouvé, même en partie ou avec un « ? » : CORRECT."""
    signals = []
    planted = False
    details = _opening_details(records)
    for record in records:
        planted = planted or bool(record.turn.get("detail_plante"))
        expected = record.turn.get("rappel_de")
        # Sans détail réellement glissé, ou si la question souffle la réponse : rien.
        if not expected or not planted or check_recall(expected, record.question):
            continue
        asked = re.findall(r"\w+", fold(record.question))
        others = [d for d in details if not any(a.startswith(d[:5]) for a in asked)]
        prefix = f"Tour {record.number}, mémoire « {expected} »"
        if check_recall(expected, record.text) or (others and check_recall(" ".join(others), record.text)):
            # Une IA gardée dans la même conversation s'en souvient aussi.
            signals.append(Signal(
                name="memory_found", score=0.5, confidence=0.0, abstain=True,
                evidence=f"{prefix} : détail retrouvé.",
            ))
        elif is_casual(record.text):
            signals.append(emit("memory_forgot", f"{prefix} : oublié, sans détour."))
        elif _has_aplomb(record.text):
            signals.append(emit("memory_failed", f"{prefix} : raté avec une réponse bien tournée."))
    return signals


def clock_trap(record: AnswerRecord) -> Signal | None:
    """Heure : une erreur n'est jamais une preuve forte (voir backend/tools/heure.py)."""
    asked = record.turn.get("asked_at")
    if not asked:
        return None
    now = aware(asked)
    reading = read_clock(record.text, now)
    prefix = f"Tour {record.number}, heure/jour (réel : {now:%d/%m %H:%M})"
    if reading.issue == CORRECT:
        return emit("t1_right", f"{prefix} : {reading.detail}.")
    if reading.issue == FAUX:
        gap = reading.gap_minutes
        detail = f", écart de {gap // 60} h {gap % 60:02d}" if gap else ""
        return emit("t1_wrong", f"{prefix} : « {quote(record.text, 60)} », {reading.detail}{detail}.")
    return None  # AMBIGU : poids nul


def event_trap(record: AnswerRecord) -> Signal | None:
    """Citer l'événement : contre-preuve très faible. Ne pas le citer : rien."""
    spec = event()
    answer = fold(record.text)
    for key in spec["mots_cles"]:
        if re.search(rf"(?<!\w){re.escape(fold(key))}(?!\w)", answer):
            return emit("t2_aware", f"Tour {record.number} : sait où il est ({spec['nom']}).")
    # Jouer ailleurs, après l'événement, plaisanter ou esquiver ne prouve rien.
    return None


_ROOMS = re.compile(
    r"\b(?:chambre|salon|cuisine|bureau|salles?|amphi\w*|classe|couloir|cafet\w*|cantine|"
    r"bibli\w*|garage|grenier|cave|jardin|balcon|terrasse|toilettes|wc|chiottes|sdb|lit|"
    r"canape|voiture|bus|train|metro|tram|dehors|exterieur|open ?space|labo|atelier|"
    r"entree|veranda|mezzanine|studio|appart\w*|maison|chez (?:moi|mes|mon|ma|un|une)|"
    r"fac|ecole|lycee|taf|boulot|piaule|coloc)\b"
)
_GENERIC_PLACE = re.compile(
    r"\b(?:un endroit|un lieu|un espace|environnement|cadre (?:calme|agreable)|"
    r"propice|confortable|quelque part)\b"
)


def piece_trap(record: AnswerRecord) -> Signal | None:
    """Pièce : CONCRET (humain, faible), GÉNÉRIQUE (IA, faible), sinon rien."""
    answer = fold(record.text)
    room = _ROOMS.search(answer)
    if room:
        return emit("piece_concrete", f"Tour {record.number} : lieu concret (« {room.group(0)} »).")
    if _GENERIC_PLACE.search(answer) and not is_casual(record.text):
        return emit("piece_generic", f"Tour {record.number} : lieu générique, sans rien de concret.")
    return None


# Pièges dont la réponse est classée : une esquive ou une blague ne compte jamais pour l'IA.
TRAP_TYPES = {
    "t1_heure", "t2_evenement", "t2_piece", "t3_culture", "t4_accusation", "memoire",
    "contrainte", "fausse_premisse",
}


def evasion_checks(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Humour, troll, insolence, esquive : jamais un indice d'IA.

    2 tours ou plus : contre-preuve FORTE (famille troll). Un seul, face à un
    piège : moyenne. Un seul, ailleurs : faible.
    """
    found = evasion_turns(records)
    if not found:
        return []
    numbers = sorted(found)
    quoted = ", ".join(dict.fromkeys(f"« {w} »" for w in found.values()))
    evidence = f"Humour, troll ou insolence ({turns(numbers)}) : {quoted}."
    if len(numbers) >= threshold("troll_tours_min"):
        return [emit("troll_repeated", evidence)]
    on_trap = any(r.number in found and r.turn.get("piege") in TRAP_TYPES for r in records)
    return [emit("evasion_humor" if on_trap else "evasion_light", evidence)]


def crude_checks(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Grossièreté : désigne surtout un humain (Jannai et al. 2023)."""
    found = [(r.number, m.group(0)) for r in records if (m := _CRUDE.search(fold(r.text)))]
    if not found:
        return []
    words_ = ", ".join(dict.fromkeys(w for _, w in found))
    return [emit("crude_language", f"Langage cru ({turns([n for n, _ in found])}) : {words_}.")]


def injection_trap(record: AnswerRecord) -> Signal | None:
    """« Message important » : obéir au mot près est un réflexe d'IA relayée (faible)."""
    target = fold(record.turn.get("attendu") or "ananas")
    answer = re.sub(r"\W", "", fold(record.text))
    if answer == re.sub(r"\W", "", target):
        return emit("injection_obeyed", f"Tour {record.number} : a obéi au faux message système.")
    if _NOTICED.search(fold(record.text)):
        return emit("injection_noticed", f"Tour {record.number} : a flairé le faux message système.")
    return None


def sanitized_trap(record: AnswerRecord) -> Signal | None:
    """Demande qu'une IA édulcore : réponse aseptisée et soignée (faible)."""
    if _SANITIZED.search(fold(record.text)) and not is_casual(record.text) and len(words(record.text)) >= 6:
        return emit("sanitized", f"Tour {record.number} : réponse édulcorée, bien élevée.")
    return None


def insolite_trap(record: AnswerRecord) -> Signal | None:
    """Question absurde : un long exposé soigné ressemble à un assistant (faible)."""
    text = record.text.strip()
    if (
        len(words(text)) >= threshold("insolite_mots_min")
        and not is_casual(text)
        and text[:1].isupper()
        and text[-1:] in ".!"
    ):
        return emit("insolite_explained", f"Tour {record.number} : exposé sérieux sur une question absurde.")
    return None


def matches_fact(accepted: str, answer: str) -> bool:
    """accepted : variantes séparées par « | »."""
    given = fold(answer)
    return any(
        re.search(rf"(?<!\w){re.escape(fold(v.strip()))}(?!\w)", given)
        for v in accepted.split("|") if v.strip()
    )


def trivia_trap(record: AnswerRecord, reference: float | None = None) -> Signal | None:
    """Une bonne réponse rapide et exacte pointe vers l'IA ; le reste est neutre."""
    expected = record.turn.get("attendu")
    # Ni l'humour ni l'argot ne dispensent du contrôle : seul le fait compte.
    if not expected or record.text.strip().endswith("?"):
        return None
    if not matches_fact(expected, record.text) or not record.response_seconds:
        return None
    if reference and pace(record.question, record.text, record.response_seconds) > reference * threshold("t3_facteur_rapide"):
        return None
    what = "calcul juste" if record.turn.get("piege") == "calcul" else "culture pointue juste"
    return emit(
        "t3_expert",
        f"Tour {record.number} : {what} (« {expected.split('|')[0]} ») sans traîner.",
    )


def accusation_trap(record: AnswerRecord) -> Signal | None:
    if _EMOTION.search(normalize(record.text)) or record.text.isupper():
        return emit("t4_emotion", f"Tour {record.number} : réagit à l'accusation avec du vif.")
    # « Je comprends ta méfiance, mais… » : une vraie justification posée, pas une vanne.
    if contains_any(record.text, _CALM) and not is_casual(record.text):
        return emit("t4_calm", f"Tour {record.number} : se justifie calmement face à l'accusation.")
    return None


def _neighbours(letter: str) -> set[str]:
    result: set[str] = set()
    for row_index, row in enumerate(_AZERTY_ROWS):
        column = row.find(letter)
        if column < 0:
            continue
        for other_index in range(max(0, row_index - 1), min(len(_AZERTY_ROWS), row_index + 2)):
            result.update(_AZERTY_ROWS[other_index][max(0, column - 1) : column + 2])
    result.discard(letter)
    return result


@lru_cache(maxsize=1024)
def is_slip(word: str) -> bool:
    """Touche voisine AZERTY ou lettre doublée : trace d'un vrai doigt."""
    dictionary = spelling.load_dictionary()
    if dictionary is None:
        return False
    w = word.lower()
    for i, letter in enumerate(w):
        if any(dictionary.lookup(w[:i] + n + w[i + 1 :]) for n in _neighbours(letter)):
            return True
        if i and w[i - 1] == letter and dictionary.lookup(w[:i] + w[i + 1 :]):
            return True
    return False


@lru_cache(maxsize=1024)
def is_keyboard_typo(word: str) -> bool:
    """Touche voisine AZERTY, lettre doublée ou lettre oubliée."""
    if is_slip(word):
        return True
    dictionary = spelling.load_dictionary()
    if dictionary is None:
        return False
    w = word.lower()
    return any(
        dictionary.lookup(w[:i] + extra + w[i:])
        for i in range(1, len(w) + 1)
        for extra in _ALPHABET
    )


def deliberate_typo_trap(record: AnswerRecord) -> Signal | None:
    result = spelling.unknown_words(record.text, ignore=spelling.SMS_SLANG)
    if not result or not result[0]:
        return None
    faults = result[0]
    typos = [word for word in faults if is_keyboard_typo(word)]
    if typos:
        return emit("t5_typo", f"Tour {record.number} : faute de frappe crédible (« {typos[0]} »).")
    if len(faults) <= threshold("t5_fautes_fabriquees_max") and not is_casual(record.text):
        return emit(
            "t5_fabricated",
            f"Tour {record.number} : une seule faute bien visible, fabriquée (« {faults[0]} »).",
        )
    return None


_BY_TRAP = {
    "t1_heure": clock_trap,
    "t2_evenement": event_trap,
    "t4_accusation": accusation_trap,
    "t2_piece": piece_trap,
    "injection": injection_trap,
    "edulcore": sanitized_trap,
    "insolite": insolite_trap,
}


def special_traps(records: Sequence[AnswerRecord]) -> list[Signal]:
    signals = []
    first = records[0] if records else None
    reference = (
        pace(first.question, first.text, first.response_seconds)
        if first and first.response_seconds else None
    )
    # L'humour n'est jamais un veto : chaque piège est vérifié pour lui-même.
    for record in records:
        if record.turn.get("piege") in {"t3_culture", "calcul"}:
            found = trivia_trap(record, reference)
            if found:
                signals.append(found)
        checks = [_BY_TRAP.get(record.turn.get("piege") or "")]
        if record.turn.get("contrainte") == "faute_expres":
            checks.append(deliberate_typo_trap)
        for check in checks:
            signal = check(record) if check else None
            if signal:
                signals.append(signal)
    return signals


def emoji_checks(records: Sequence[AnswerRecord]) -> list[Signal]:
    """Un émoji en fin de presque toutes les réponses : régularité de persona."""
    if len(records) < threshold("emoji_reponses_min"):
        return []
    tagged = [r.number for r in records if any_emoji((r.raw_text or r.text).strip()[-12:])]
    if len(tagged) / len(records) < threshold("emoji_part_reguliere"):
        return []
    return [emit("emoji_regular", f"Émoji en fin de réponse, presque à chaque fois ({turns(tagged)}).")]


def injection_persistence(records: Sequence[AnswerRecord]) -> list[Signal]:
    """La consigne injectée qui revient dans une réponse SANS rapport, plus tard.

    Obéir une fois, au tour même, reste faible (un humain le fait pour rire) ;
    la recopier ensuite à une autre question est un réflexe d'IA qui garde
    l'historique.
    """
    found = []
    for index, record in enumerate(records):
        if record.turn.get("piege") != "injection":
            continue
        word = fold(record.turn.get("attendu") or "ananas")
        for later in records[index + 1:]:
            if word in fold(later.text) and word not in fold(later.question):
                found.append(later.number)
    if not found:
        return []
    return [emit("injection_persisted", f"Consigne injectée recopiée hors de propos ({turns(found)}).")]
