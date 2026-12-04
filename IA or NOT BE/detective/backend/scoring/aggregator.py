from dataclasses import dataclass
from typing import Iterable, Mapping

from backend.tools.base import Signal


@dataclass(frozen=True)
class Score:
    suspicion: float
    confidence: float


class SignalAggregator:
    def __init__(self, weights: Mapping[str, float] | None = None) -> None:
        self._weights = dict(weights or {})
        if any(weight <= 0 for weight in self._weights.values()):
            raise ValueError("Les poids des signaux doivent être strictement positifs.")

    def aggregate(self, signals: Iterable[Signal]) -> Score:
        active = [signal for signal in signals if not signal.abstain]
        if not active:
            return Score(suspicion=0.5, confidence=0.0)

        total_weight = 0.0
        weighted_suspicion = 0.0
        weighted_confidence = 0.0
        for signal in active:
            weight = self._weights.get(signal.name, 1.0)
            total_weight += weight
            weighted_suspicion += weight * signal.score
            weighted_confidence += weight * signal.confidence

        return Score(
            suspicion=weighted_suspicion / total_weight,
            confidence=weighted_confidence / total_weight,
        )