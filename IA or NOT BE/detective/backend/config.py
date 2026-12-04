from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Mapping

from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL = "gemini-3.8-flash"


class MissingAPIKeyError(ValueError):
    """Raised when the API key needed to start a game is missing."""


class ProviderConfigError(MissingAPIKeyError):
    """Raised when LLM_PROVIDERS cannot be parsed."""


@dataclass(frozen=True)
class Provider:
    base_url: str
    model: str
    key_name: str
    api_key: str | None = field(default=None, repr=False)
    key_source: str = "absente"


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str | None = field(repr=False)
    model: str
    providers: tuple[Provider, ...] = ()
    api_key_source: str = "absente"
    requests_per_game: int = 17  # ouverture, 7 questions + reformulations, verdict
    quota_margin: float = 0.2
    turn_budget: float = 25.0
    daily_request_limit: int | None = None


def load_settings(
    env_file: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    values = dotenv_values(env_file or PROJECT_ROOT / ".env")
    current_environment = os.environ if environ is None else environ

    def setting(name: str, default: str | None = None) -> str | None:
        # Le .env du projet est prioritaire ; une ligne vide n'écrase rien.
        return values.get(name) or current_environment.get(name) or default

    def source(name: str) -> str:
        if values.get(name):
            return ".env"
        if current_environment.get(name):
            return "environnement Windows"
        return "absente"

    providers: list[Provider] = []
    # LLM_PROVIDERS : « base_url|modèle|NOM_DE_LA_CLÉ », séparés par « ; ».
    for entry in (setting("LLM_PROVIDERS", "") or "").replace("\n", ";").split(";"):
        if not entry.strip():
            continue
        parts = [part.strip() for part in entry.split("|")]
        if len(parts) != 3 or not all(parts):
            # L'entrée n'est pas recopiée : une clé a pu y être collée par erreur.
            raise ProviderConfigError(
                "LLM_PROVIDERS invalide : chaque entrée doit être "
                "base_url|modèle|NOM_DE_LA_VARIABLE_DE_CLÉ."
            )
        base_url, model, key_name = parts
        providers.append(
            Provider(base_url, model, key_name, setting(key_name), source(key_name))
        )

    def number(name: str, default: float | None) -> float | None:
        try:
            return float(setting(name) or "")
        except ValueError:
            return default

    limit = number("LLM_DAILY_REQUEST_LIMIT", None)
    return Settings(
        requests_per_game=int(number("GAME_REQUESTS", 17) or 17),
        quota_margin=number("QUOTA_MARGIN", 0.2),
        turn_budget=number("TURN_BUDGET_SECONDS", 25.0) or 25.0,
        daily_request_limit=None if limit is None else int(limit),
        providers=tuple(providers),
        base_url=setting("LLM_BASE_URL", DEFAULT_BASE_URL) or DEFAULT_BASE_URL,
        api_key=setting("LLM_API_KEY"),
        api_key_source=source("LLM_API_KEY"),
        model=setting("LLM_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL,
    )