from backend.tools.base import AbstainingSensor


def build_tool() -> AbstainingSensor:
    return AbstainingSensor(
        "screen_question",
        "Les questions sur l'écran ne sont pas disponibles dans cette version terminal.",
    )
