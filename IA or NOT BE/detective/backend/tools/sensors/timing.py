from backend.tools.base import AbstainingSensor


def build_tool() -> AbstainingSensor:
    return AbstainingSensor(
        "key_dwell",
        "La durée des frappes n'est pas disponible dans cette version terminal.",
    )