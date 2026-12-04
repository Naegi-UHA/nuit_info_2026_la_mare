from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class Signal(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: str
    abstain: bool = False


@runtime_checkable
class Sensor(Protocol):
    name: str

    def analyze(self, text: str) -> Signal: ...


class AbstainingSensor:
    def __init__(self, name: str, reason: str) -> None:
        self.name = name
        self.reason = reason

    def analyze(self, text: str) -> Signal:
        return Signal(
            name=self.name,
            score=0.5,
            confidence=0.0,
            evidence=self.reason,
            abstain=True,
        )