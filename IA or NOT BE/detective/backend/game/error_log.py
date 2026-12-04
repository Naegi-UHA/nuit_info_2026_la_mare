"""Journal des incidents (games/errors.log), sans clé ni contenu du .env."""

from datetime import datetime
import os
from pathlib import Path
import re
import traceback

from dotenv import dotenv_values

from backend.config import PROJECT_ROOT


LOG_PATH = PROJECT_ROOT / "games" / "errors.log"
MESSAGE_LIMIT = 300
_KEY_SHAPES = re.compile(r"(?:gsk_|xai-|sk-|AIza|pplx-)[A-Za-z0-9_\-]{6,}")


def scrub(text: str) -> str:
    secrets: list[str] = []
    try:
        values = {**os.environ, **dotenv_values(PROJECT_ROOT / ".env")}
        secrets = [
            value for name, value in values.items()
            if value and len(value) >= 8 and re.search(r"KEY|TOKEN|SECRET|PASSWORD", name)
        ]
    except Exception:
        pass
    for secret in secrets:
        text = text.replace(secret, "***")
    return _KEY_SHAPES.sub("***", text)


def log_error(where: str, error: BaseException | str, path: Path | None = None) -> None:
    """Ne lève jamais : journaliser ne doit pas casser la partie."""
    try:
        path = path or LOG_PATH
        if isinstance(error, BaseException):
            frames = traceback.extract_tb(error.__traceback__)[-3:]
            place = " <- ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames))
            detail = f"{type(error).__name__}: {error}"[:MESSAGE_LIMIT] + (f" [{place}]" if place else "")
        else:
            detail = error[:MESSAGE_LIMIT]
        line = scrub(f"{datetime.now().isoformat(timespec='seconds')} {where} : {detail}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(line.replace("\n", " ") + "\n")
    except Exception:
        pass
