from typing import Protocol


class DetectiveBrain(Protocol):
    def generate_message(self, context: dict[str, object]) -> str: ...