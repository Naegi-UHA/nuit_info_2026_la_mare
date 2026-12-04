from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


WEIGHTS_PATH = Path(__file__).with_name("weights.yaml")


@lru_cache(maxsize=1)
def load_costs() -> dict[str, Any]:
    """Canal et coût de falsification de chaque signal (likelihoods.yaml)."""
    path = WEIGHTS_PATH.with_name("likelihoods.yaml")
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("signaux", {})


@lru_cache(maxsize=1)
def load_weights() -> dict[str, Any]:
    return yaml.safe_load(WEIGHTS_PATH.read_text(encoding="utf-8"))
