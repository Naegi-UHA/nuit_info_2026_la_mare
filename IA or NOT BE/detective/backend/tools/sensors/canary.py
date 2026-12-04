from backend.tools.base import AbstainingSensor


def build_tool() -> AbstainingSensor:
    return AbstainingSensor(
        "canary",
        "Le canari n'est pas utilisé dans cette version terminal.",
    )
