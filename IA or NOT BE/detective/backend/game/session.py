from dataclasses import dataclass, field
from enum import Enum

from backend.tools.base import Signal


class SessionStatus(str, Enum):
    ACTIVE = "active"
    FINISHED = "finished"
    ABANDONED = "abandoned"


@dataclass(frozen=True)
class AnswerRecord:
    number: int
    text: str
    signals: tuple[Signal, ...]
    suspicion: float
    confidence: float
    question: str = ""
    response_seconds: float | None = None
    raw_text: str = ""
    line_count: int = 1
    # Champs JSON du cerveau et heure locale de la question.
    turn: dict[str, str | None] = field(default_factory=dict)


@dataclass
class GameSession:
    MIN_ANSWERS = 5
    MAX_ANSWERS = 8

    answers: list[AnswerRecord] = field(default_factory=list)
    signals: list[Signal] = field(default_factory=list)
    suspicion: float = 0.5
    confidence: float = 0.0
    status: SessionStatus = SessionStatus.ACTIVE
    # Étalon de recopie et rafale (hors des 8 tours, jamais analysés comme du style).
    minijeux: dict = field(default_factory=dict)
    # Question en attente de réponse.
    pending: dict[str, str | None] = field(default_factory=dict)

    @property
    def answer_count(self) -> int:
        return len(self.answers)

    def record_answer(
        self,
        text: str,
        signals: list[Signal],
        suspicion: float,
        confidence: float,
        response_seconds: float | None = None,
        raw_text: str | None = None,
        line_count: int = 1,
    ) -> None:
        if self.status is not SessionStatus.ACTIVE:
            raise RuntimeError("Cette partie n'est plus active.")
        if self.answer_count >= self.MAX_ANSWERS:
            raise RuntimeError("La partie a déjà atteint huit réponses.")

        self.signals.extend(signals)
        self.suspicion = suspicion
        self.confidence = confidence
        self.answers.append(
            AnswerRecord(
                number=self.answer_count + 1,
                text=text,
                signals=tuple(signals),
                suspicion=suspicion,
                confidence=confidence,
                question=self.pending.get("replique") or "",
                response_seconds=response_seconds,
                raw_text=text if raw_text is None else raw_text,
                line_count=line_count,
                turn=dict(self.pending),
            )
        )

    def finish(self) -> None:
        if self.status is not SessionStatus.ACTIVE:
            raise RuntimeError("Cette partie n'est plus active.")
        self.status = SessionStatus.FINISHED

    def quit(self) -> None:
        if self.status is SessionStatus.ACTIVE:
            self.status = SessionStatus.ABANDONED