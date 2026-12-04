from backend.tools.base import AbstainingSensor


def build_tool() -> AbstainingSensor:
    return AbstainingSensor(
        "paste",
        "Le collage n'est ni mesuré ni pénalisé dans cette version terminal.",
    )