import json
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from backend.game.session import AnswerRecord, GameSession, SessionStatus
from backend.tools.base import Signal


STATE_PATH = Path(__file__).resolve().parents[2] / ".game_session.json"


class SessionStateError(ValueError):
    """Raised when a saved game cannot be safely resumed."""


class _StoredAnswer(BaseModel):
    number: int
    text: str
    signals: list[Signal]
    suspicion: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    question: str = ""
    response_seconds: float | None = None
    raw_text: str = ""
    line_count: int = 1
    turn: dict[str, str | None] = Field(default_factory=dict)


class _StoredSession(BaseModel):
    status: SessionStatus
    answers: list[_StoredAnswer]
    suspicion: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    pending: dict[str, str | None] = Field(default_factory=dict)
    minijeux: dict = {}


def save_session(session: GameSession, path: Path = STATE_PATH) -> Path:
    stored = _StoredSession(
        status=session.status,
        answers=[
            _StoredAnswer(
                number=answer.number,
                text=answer.text,
                signals=list(answer.signals),
                suspicion=answer.suspicion,
                confidence=answer.confidence,
                question=answer.question,
                response_seconds=answer.response_seconds,
                raw_text=answer.raw_text,
                line_count=answer.line_count,
                turn=answer.turn,
            )
            for answer in session.answers
        ],
        suspicion=session.suspicion,
        confidence=session.confidence,
        pending=session.pending,
        minijeux=session.minijeux,
    )
    temporary_path = path.with_name(f"{path.name}.tmp")
    temporary_path.write_text(
        json.dumps(stored.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary_path.replace(path)
    return path


def load_saved_session(path: Path = STATE_PATH) -> GameSession | None:
    if not path.exists():
        return None
    try:
        stored = _StoredSession.model_validate(
            json.loads(path.read_text(encoding="utf-8"))
        )
    except (json.JSONDecodeError, ValidationError) as error:
        raise SessionStateError(
            f"Le fichier de reprise {path} est invalide."
        ) from error

    if stored.status is not SessionStatus.ACTIVE:
        raise SessionStateError("La partie sauvegardée n'est pas active.")
    if len(stored.answers) >= GameSession.MAX_ANSWERS:
        raise SessionStateError("La partie sauvegardée a déjà atteint huit réponses.")

    answers = [
        AnswerRecord(
            number=answer.number,
            text=answer.text,
            signals=tuple(answer.signals),
            suspicion=answer.suspicion,
            confidence=answer.confidence,
            question=answer.question,
            response_seconds=answer.response_seconds,
            raw_text=answer.raw_text,
            line_count=answer.line_count,
            turn=answer.turn,
        )
        for answer in stored.answers
    ]
    return GameSession(
        answers=answers,
        signals=[signal for answer in answers for signal in answer.signals],
        suspicion=stored.suspicion,
        confidence=stored.confidence,
        status=stored.status,
        pending=stored.pending,
        minijeux=stored.minijeux,
    )


def clear_saved_session(path: Path = STATE_PATH) -> None:
    path.unlink(missing_ok=True)
