from backend.scoring.settings import load_weights
from backend.tools.base import Signal


def threshold(name: str) -> float:
    return load_weights()["seuils"][name]


def turns(numbers: list[int]) -> str:
    return ("tour " if len(numbers) == 1 else "tours ") + ", ".join(map(str, numbers))


def emit(name: str, evidence: str, share: float = 0.0, extra: float = 0.0) -> Signal:
    """Signal dont le score et la confiance viennent de weights.yaml."""
    spec = load_weights()["signaux"][name]
    confidence = spec["confiance"] + spec.get("confiance_part", 0.0) * share + extra
    return Signal(
        name=name,
        score=spec["score"],
        confidence=min(confidence, threshold("confiance_max")),
        evidence=evidence,
    )


def pace(question: str, answer: str, seconds: float) -> float:
    """Secondes par caractère, lecture de la question et frappe de la réponse."""
    size = len(question) * threshold("latence_poids_question") + len(answer)
    return seconds / max(size, 1.0)
