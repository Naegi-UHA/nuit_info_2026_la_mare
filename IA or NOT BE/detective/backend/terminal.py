"""Lecture d'une réponse, y compris un texte collé sur plusieurs lignes."""

import sys
import time
from typing import Callable


SETTLE_SECONDS = 0.15


def has_pending_input() -> bool:
    """Vrai si d'autres caractères attendent déjà : c'est la suite d'un collage."""
    try:
        if not sys.stdin.isatty():
            return False
        time.sleep(SETTLE_SECONDS)
        if sys.platform == "win32":
            import msvcrt

            return msvcrt.kbhit()
        import select

        return bool(select.select([sys.stdin], [], [], 0)[0])
    except (OSError, ValueError, AttributeError):
        return False


def read_answer(prompt: str, pending: Callable[[], bool] | None = None) -> tuple[str, int]:
    """(texte brut sans nettoyage, nombre de lignes)."""
    pending = pending or has_pending_input
    lines = [input(prompt)]
    while pending():
        try:
            lines.append(input())
        except EOFError:
            break
    return "\n".join(lines), len(lines)
