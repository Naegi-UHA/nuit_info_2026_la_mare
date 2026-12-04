"""Clé Groq saisie dans la fenêtre du détective, quand aucune n'est configurée.

Elle n'est jamais affichée ni journalisée. Après vérification auprès de Groq,
elle est écrite dans .env (ignoré par git).
"""

from pathlib import Path
import re

from backend.config import load_settings


GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_PROVIDERS = f'"{GROQ_URL}|openai/gpt-oss-120b|GROQ_API_KEY"'
# Lettres et chiffres seulement : rien qui puisse ajouter une ligne au .env.
FORMAT = re.compile(r"gsk_[A-Za-z0-9]{20,200}")


def has_key(env_file: Path) -> bool:
    try:
        settings = load_settings(env_file)
    except Exception:
        return False
    if settings.providers:
        return any(provider.api_key for provider in settings.providers)
    return bool(settings.api_key)


def check_with_groq(key: str) -> bool | None:
    """True : acceptée ; False : refusée ; None : Groq injoignable. Sans coût de quota."""
    from openai import AuthenticationError, OpenAI, PermissionDeniedError

    try:
        OpenAI(api_key=key, base_url=GROQ_URL, timeout=10, max_retries=0).models.list()
    except (AuthenticationError, PermissionDeniedError):
        return False
    except Exception:
        return None
    return True


def _set(lines: list[str], name: str, value: str) -> list[str]:
    entry = f"{name}={value}"
    if any(line.startswith(f"{name}=") for line in lines):
        return [entry if line.startswith(f"{name}=") else line for line in lines]
    return [*lines, entry]


def save_key(key: str, env_file: Path) -> None:
    """Écrit la clé dans .env, créé d'après .env.example s'il manque."""
    source = env_file if env_file.exists() else env_file.with_name(".env.example")
    lines = source.read_text(encoding="utf-8").splitlines() if source.exists() else []
    lines = _set(lines, "GROQ_API_KEY", key)
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not has_key(env_file):  # aucun fournisseur ne lisait cette clé
        env_file.write_text(
            "\n".join(_set(lines, "LLM_PROVIDERS", GROQ_PROVIDERS)) + "\n", encoding="utf-8"
        )
