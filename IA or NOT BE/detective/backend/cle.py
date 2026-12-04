"""Clé API saisie dans la fenêtre du détective, quand aucune n'est configurée.

Le fournisseur est reconnu à la forme de la clé (ou choisi par le visiteur) :
elle n'est envoyée qu'à lui, jamais essayée ailleurs. Le modèle est pris dans la
liste que ce fournisseur annonce, puis vérifié par un appel très court. La clé
n'est ni affichée ni journalisée ; elle est écrite dans .env (ignoré par git).
"""

from dataclasses import dataclass
from pathlib import Path
import re
import time

from backend.brain.openai_compat import request_options
from backend.config import load_settings


# Rien qui puisse ajouter une ligne au .env ou casser LLM_PROVIDERS.
FORMAT = re.compile(r"[A-Za-z0-9_.\-]{20,300}")
_SAFE_MODEL = re.compile(r"[A-Za-z0-9_./:\-]+")
_NOT_CHAT = re.compile(
    r"embed|whisper|tts|image|imagine|guard|audio|realtime|moderation|transcri|"
    r"search|dall|veo|live|robotics|computer|safety|rerank|ocr", re.IGNORECASE)
CHECK_BUDGET_SECONDS = 25.0


@dataclass(frozen=True)
class Fournisseur:
    id: str
    nom: str
    url: str
    variable: str
    prefixe: str  # « » : forme non reconnaissable, à choisir à la main
    preferences: tuple[str, ...]  # motifs de modèles, du préféré au dernier recours
    modeles: tuple[str, ...] = ()  # fournisseur qui n'annonce pas ses modèles


# L'ordre compte : « sk-ant- » et « sk-or- » avant « sk- ».
FOURNISSEURS = (
    Fournisseur("groq", "Groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "gsk_",
                (r"^openai/gpt-oss-120b$", r"^openai/gpt-oss-20b$", r"llama.*versatile", r"llama")),
    Fournisseur("xai", "xAI (Grok)", "https://api.x.ai/v1", "XAI_API_KEY", "xai-",
                (r"grok.*(mini|fast)", r"grok")),
    Fournisseur("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/",
                "GEMINI_API_KEY", "AIza",
                (r"^gemini-[\d.]+-flash-lite$", r"^gemini-[\d.]+-flash$", r"flash")),
    Fournisseur("anthropic", "Anthropic", "https://api.anthropic.com/v1/", "ANTHROPIC_API_KEY",
                "sk-ant-", (r"haiku", r"sonnet", r"claude")),
    Fournisseur("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
                "sk-or-", (r"^openai/gpt-oss-120b$", r"^openai/gpt-4o-mini$", r":free$")),
    Fournisseur("openai", "OpenAI", "https://api.openai.com/v1", "OPENAI_API_KEY", "sk-",
                (r"^gpt-4o-mini$", r"^gpt-4\.1-mini$", r"mini", r"^gpt")),
    Fournisseur("perplexity", "Perplexity", "https://api.perplexity.ai", "PERPLEXITY_API_KEY",
                "pplx-", (r"^sonar$", r"sonar"), ("sonar", "sonar-pro")),
    Fournisseur("mistral", "Mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", "",
                (r"^mistral-small-latest$", r"small", r"mistral")),
)


def find_provider(key: str, chosen: str | None = None) -> Fournisseur | None:
    if chosen:
        return next((f for f in FOURNISSEURS if f.id == chosen), None)
    return next((f for f in FOURNISSEURS if f.prefixe and key.startswith(f.prefixe)), None)


def candidates(provider: Fournisseur, models: list[str]) -> list[str]:
    """Modèles de conversation de la liste, par ordre de préférence (récents d'abord)."""
    usable = sorted(
        {m.removeprefix("models/") for m in models
         if not _NOT_CHAT.search(m) and _SAFE_MODEL.fullmatch(m)},
        reverse=True,
    )
    ranked = [m for pattern in provider.preferences for m in usable if re.search(pattern, m)]
    return list(dict.fromkeys(ranked or usable))


def check_key(provider: Fournisseur, key: str) -> list[str] | bool | None:
    """Liste des modèles qui répondent ; False : clé refusée ; None : injoignable."""
    from openai import (APIStatusError, AuthenticationError, OpenAI, OpenAIError,
                        PermissionDeniedError, RateLimitError)

    headers = ({"x-api-key": key, "anthropic-version": "2023-06-01"}
               if provider.id == "anthropic" else None)
    client = OpenAI(api_key=key, base_url=provider.url, timeout=8, max_retries=0,
                    default_headers=headers)
    deadline = time.monotonic() + CHECK_BUDGET_SECONDS
    try:
        listed = list(provider.modeles) or [model.id for model in client.models.list()]
    except (AuthenticationError, PermissionDeniedError):
        return False
    except APIStatusError as error:
        return False if error.status_code == 400 else None  # Gemini : 400 si clé invalide
    except OpenAIError:
        return None
    working: list[str] = []
    for model in candidates(provider, listed)[:5]:
        if len(working) == 2 or time.monotonic() > deadline:
            break
        options = {**request_options(model), "max_tokens": 16}
        try:
            client.chat.completions.create(
                model=model, messages=[{"role": "user", "content": "ok"}], **options)
        except AuthenticationError:
            return False
        except RateLimitError:  # clé bonne, quota momentanément atteint
            working.append(model)
        except OpenAIError:
            continue  # modèle indisponible ou paramètres refusés : le suivant
        else:
            working.append(model)
    return working or None


def has_key(env_file: Path) -> bool:
    try:
        settings = load_settings(env_file)
    except Exception:
        return False
    if settings.providers:
        return any(provider.api_key for provider in settings.providers)
    return bool(settings.api_key)


def _set(lines: list[str], name: str, value: str) -> list[str]:
    entry = f"{name}={value}"
    if any(line.startswith(f"{name}=") for line in lines):
        return [entry if line.startswith(f"{name}=") else line for line in lines]
    return [*lines, entry]


def save_key(provider: Fournisseur, key: str, models: list[str], env_file: Path) -> None:
    """Écrit la clé et son fournisseur dans .env, créé d'après .env.example s'il manque."""
    source = env_file if env_file.exists() else env_file.with_name(".env.example")
    lines = source.read_text(encoding="utf-8").splitlines() if source.exists() else []
    chain = ";".join(f"{provider.url}|{model}|{provider.variable}" for model in models)
    lines = _set(_set(lines, provider.variable, key), "LLM_PROVIDERS", f'"{chain}"')
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
