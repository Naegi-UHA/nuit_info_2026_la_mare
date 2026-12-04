"""Vérification rapide du quota avant la partie."""

from dataclasses import dataclass
from datetime import date
import json
import math
from pathlib import Path
import time

from openai import APIStatusError, OpenAIError

from backend.brain.openai_compat import create_client
from backend.config import PROJECT_ROOT, Provider, Settings


USAGE_PATH = PROJECT_ROOT / "games" / "usage.json"
PREFLIGHT_BUDGET_SECONDS = 2.8
# Documenté par Groq : https://console.groq.com/docs/rate-limits
# « Always refers to Requests Per Day (RPD) ».
GROQ_REMAINING_REQUESTS = "x-ratelimit-remaining-requests"


class UsageCounter:
    """Compteur local des requêtes du jour."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or USAGE_PATH

    def today(self) -> int:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return int(data["count"]) if data["date"] == date.today().isoformat() else 0
        except (OSError, ValueError, KeyError, TypeError):
            return 0

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("date") == date.today().isoformat():
                return data
        except (OSError, ValueError, AttributeError):
            pass
        return {"date": date.today().isoformat(), "count": 0, "tokens": {}}

    def _save(self, data: dict) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    def add(self) -> None:
        data = self._load()
        data["count"] = int(data.get("count", 0)) + 1
        self._save(data)

    def add_tokens(self, model: str, tokens: int) -> None:
        """Jetons consommés aujourd'hui, par modèle (le quota Groq est par modèle)."""
        data = self._load()
        spent = data.setdefault("tokens", {})
        spent[model] = int(spent.get(model, 0)) + int(tokens)
        self._save(data)

    def tokens_today(self, model: str | None = None) -> int:
        spent = self._load().get("tokens", {})
        return int(spent.get(model, 0)) if model else sum(int(v) for v in spent.values())


@dataclass(frozen=True)
class Preflight:
    use_api: bool
    reason: str
    quota_exhausted: bool = False  # inutile de rappeler l'API, même pour le verdict


def requests_needed(settings: Settings) -> int:
    return math.ceil(settings.requests_per_game * (1 + settings.quota_margin))


def check_quota(settings: Settings, usage: UsageCounter, client_factory=create_client) -> Preflight:
    providers = settings.providers or (
        Provider(settings.base_url, settings.model, "LLM_API_KEY", settings.api_key),
    )
    needed = requests_needed(settings)
    deadline = time.monotonic() + PREFLIGHT_BUDGET_SECONDS
    reasons: list[str] = []
    exhausted = False
    for provider in providers:
        if not provider.api_key:
            reasons.append(f"{provider.model} : clé {provider.key_name} absente")
            continue
        remaining_time = deadline - time.monotonic()
        if remaining_time <= 0:
            reasons.append("délai de vérification dépassé")
            break
        try:
            client = client_factory(provider.base_url, provider.api_key)
            usage.add()
            response = client.chat.completions.with_raw_response.create(
                model=provider.model,
                messages=[{"role": "user", "content": "ok"}],
                max_tokens=1,
                timeout=remaining_time,
            )
        except APIStatusError as error:
            exhausted = exhausted or error.status_code in {402, 403, 429}
            reasons.append(f"{provider.model} : HTTP {error.status_code}")
            continue
        except OpenAIError as error:
            reasons.append(f"{provider.model} : {type(error).__name__}")
            continue
        header = None
        if "api.groq.com" in provider.base_url:
            header = response.headers.get(GROQ_REMAINING_REQUESTS)
        if header is not None and header.strip().isdigit():
            left, source = int(header), "en-tête du fournisseur"
        elif settings.daily_request_limit is not None:
            left, source = settings.daily_request_limit - usage.today(), "compteur local"
        else:
            return Preflight(True, f"{provider.model} : quota non lisible, aucune limite déclarée")
        if left >= needed:
            return Preflight(True, f"{provider.model} : {left} requêtes restantes ({source})")
        exhausted = True
        reasons.append(f"{provider.model} : {left} requêtes restantes, {needed} nécessaires ({source})")
    return Preflight(False, " ; ".join(reasons) or "aucun fournisseur", exhausted)
