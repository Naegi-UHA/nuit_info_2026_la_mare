"""Sauvegarde de chaque partie terminée, pour régler les poids après coup."""

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from typing import Sequence

from backend.game.session import GameSession
from backend.game.verdict import Verdict
from backend.tools.base import Signal


GAMES_DIR = Path(__file__).resolve().parents[2] / "games"


def save_game(
    session: GameSession,
    verdict: Verdict,
    session_signals: Sequence[Signal],
    directory: Path | None = None,
    llm_labels: dict[int, str] | None = None,
    content_judge: dict | None = None,
) -> Path:
    directory = directory or GAMES_DIR
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = directory / f"partie-{now:%Y%m%d-%H%M%S-%f}.json"
    data = {
        "saved_at": now.isoformat(timespec="seconds"),
        "weekday": now.strftime("%A"),
        "verdict": asdict(verdict),
        "session_signals": [s.model_dump() for s in session_signals],
        # Sorties non déterministes réutilisées par le rejeu (même entrée, même verdict).
        "llm_labels": {str(k): v for k, v in (llm_labels or {}).items()},
        "minijeux": session.minijeux,
        "juge_contenu": content_judge,
        "answers": [
            {
                "number": r.number,
                "asked_at": r.turn.get("asked_at"),
                "question": r.question,
                "question_type": r.turn.get("piege"),
                "brain": r.turn,
                "text": r.text,
                "raw_text": r.raw_text,
                "line_count": r.line_count,
                "response_seconds": r.response_seconds,
                "signals": [s.model_dump() for s in r.signals if not s.abstain],
            }
            for r in session.answers
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
