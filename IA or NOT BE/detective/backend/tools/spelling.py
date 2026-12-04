"""Taux de mots inconnus d'un texte, d'après un dictionnaire Hunspell.

Si le dictionnaire est
indisponible, il s'abstient (None) sans interrompre le jeu.
"""

from functools import lru_cache
import os
from pathlib import Path
import re
from threading import Lock
from typing import Any
import unicodedata

from dotenv import dotenv_values

from backend.config import PROJECT_ROOT


DEFAULT_DICT_PATH = "../models/dict/fr"
_WORD = re.compile(r"\w+(?:['\-]\w+)*")
_SEPARATORS = re.compile(r"['\-]")

# Argot et abréviations SMS : comptés à part, comme indices humains, pas comme fautes.
SMS_SLANG = frozenset(
    "jsp mdr ptdr xptdr lol tkt pk pq bcp slt cc stp svp wsh oklm osef balec jpp "
    "tmtc dsl pr ds ke koi kwa msg jtm chui chuis jsuis ouais ouai nan chelou ouf "
    "relou meuf keum frr frérot tqt ct sah wallah nrv vrmt ptn mrc jrb azy bg "
    "askip dcp jcrois tfk rien-à-battre".split()
)

_lock = Lock()
_loaded = False
_dictionary: Any = None


def dictionary_path() -> Path:
    """DICT_PATH (sans extension) ; un chemin relatif part du dossier detective/."""
    configured = (
        os.environ.get("DICT_PATH")
        or dotenv_values(PROJECT_ROOT / ".env").get("DICT_PATH")
        or DEFAULT_DICT_PATH
    )
    return (PROJECT_ROOT / configured).resolve()


def load_dictionary() -> Any:
    """Charge le dictionnaire au premier appel ; renvoie None s'il est indisponible."""
    global _loaded, _dictionary
    with _lock:
        if not _loaded:
            try:
                from spylls.hunspell import Dictionary

                _dictionary = Dictionary.from_files(str(dictionary_path()))
            except Exception:  # absent, illisible, corrompu ou spylls non installé
                _dictionary = None
            _loaded = True
        return _dictionary


def extract_words(text: str) -> list[str]:
    """Mots à vérifier : sans ponctuation, nombres ni mots d'une lettre."""
    normalized = unicodedata.normalize("NFC", text).replace("’", "'")
    return [
        word
        for word in _WORD.findall(normalized.replace("_", " "))
        if len(word) > 1 and not any(character.isdigit() for character in word)
    ]


@lru_cache(maxsize=4096)
def _is_known(dictionary: Any, word: str) -> bool:
    if dictionary.lookup(word):
        return True
    parts = _SEPARATORS.split(word)
    # Élisions et inversions (« l'ordinateur », « penses-tu ») : par morceaux.
    return len(parts) > 1 and all(
        len(part) == 1 or dictionary.lookup(part) for part in parts
    )


def find_slang(text: str) -> list[str]:
    """Mots d'argot SMS présents ; ne dépend pas du dictionnaire."""
    return [word for word in extract_words(text) if word.lower() in SMS_SLANG]


def unknown_words(
    text: str, ignore: frozenset[str] = frozenset()
) -> tuple[list[str], int] | None:
    """(mots inconnus, mots vérifiés), ou None si l'outil s'abstient."""
    words = [word for word in extract_words(text) if word.lower() not in ignore]
    if not words:
        return None
    dictionary = load_dictionary()
    if dictionary is None:
        return None
    try:
        unknown = [word for word in words if not _is_known(dictionary, word)]
    except Exception:
        return None
    return unknown, len(words)


def unknown_word_rate(text: str) -> float | None:
    """Part de mots inconnus entre 0 et 1, ou None si l'outil s'abstient."""
    result = unknown_words(text)
    return None if result is None else len(result[0]) / result[1]
