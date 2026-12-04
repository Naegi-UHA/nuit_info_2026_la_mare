from backend.tools.base import AbstainingSensor


def build_tool() -> AbstainingSensor:
    return AbstainingSensor(
        "key_rhythm",
        "Le rythme de frappe n'est pas disponible dans cette version terminal.",
    )