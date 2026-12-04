import re

from backend.tools.base import Signal


_EXPLICIT_AI_PHRASES = (
    "en tant que modèle de langage",
    "en tant qu'ia",
    "en tant qu’intelligence artificielle",
    "as an ai language model",
    "as an ai",
)


class ExplicitAIWordingSensor:
    name = "explicit_ai_wording"

    def analyze(self, text: str) -> Signal:
        for phrase in _EXPLICIT_AI_PHRASES:
            match = re.search(re.escape(phrase), text, flags=re.IGNORECASE)
            if match is not None:
                evidence = text[match.start() : match.end()]
                return Signal(
                    name=self.name,
                    score=0.9,
                    confidence=0.8,
                    evidence=f"Formulation explicite repérée : « {evidence} ».",
                )
        return Signal(
            name=self.name,
            score=0.5,
            confidence=0.0,
            evidence="Aucune formulation explicite de ce type.",
            abstain=True,
        )


def build_tool() -> ExplicitAIWordingSensor:
    return ExplicitAIWordingSensor()