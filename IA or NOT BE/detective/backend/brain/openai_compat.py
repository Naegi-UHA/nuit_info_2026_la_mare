import json
import os
from pathlib import Path
import sys
import time
from typing import Callable, Any

from dotenv import dotenv_values
from openai import APITimeoutError, APIStatusError, OpenAI, OpenAIError

from backend.config import MissingAPIKeyError, PROJECT_ROOT, Provider, Settings


DEFAULT_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
)
MAX_ATTEMPTS_PER_MODEL = 2
REQUEST_TIMEOUT_SECONDS = 10.0
TOTAL_BUDGET_SECONDS = 43.0
# Temps gardé pour chaque fournisseur suivant, et durée minimale d'un nouvel essai.
RESERVE_PER_PROVIDER_SECONDS = 7.0
MIN_ATTEMPT_SECONDS = 3.0
# Large pour 1 à 3 phrases : les tokens de réflexion peuvent aussi y être comptés.
MAX_TOKENS = 400  # réplique ~100 jetons + raisonnement bas
WAITING_MESSAGE = "Le détective rallume sa pipe…"


class BrainError(RuntimeError):
    """A clear, user-facing failure from the remote language model."""


class AllModelsFailedError(BrainError):
    """Raised when every configured model failed to answer."""

    def __init__(self, message: str, quota: bool = False) -> None:
        super().__init__(message)
        self.quota = quota  # 429 ou crédit épuisé : inutile d'insister


def _read_fallback_models() -> tuple[str, ...]:
    configured = dotenv_values(PROJECT_ROOT / ".env").get("LLM_FALLBACK_MODELS")
    if not configured:
        configured = os.environ.get("LLM_FALLBACK_MODELS")
    if configured is None:
        return DEFAULT_FALLBACK_MODELS
    return tuple(
        dict.fromkeys(model.strip() for model in configured.split(",") if model.strip())
    )


def create_client(base_url: str, api_key: str) -> OpenAI:
    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )


def request_options(model: str) -> dict[str, object]:
    """Output limit, plus the lowest documented reasoning level for known models."""
    options: dict[str, object] = {"max_tokens": MAX_TOKENS}
    if model.startswith("gemini-3") and "flash-lite" in model:
        options["reasoning_effort"] = "minimal"
    elif model.startswith(("gemini-3", "openai/gpt-oss")):
        options["reasoning_effort"] = "low"
    return options


class OpenAICompatBrain:
    def __init__(
        self,
        settings: Settings,
        client: OpenAI | None = None,
        fallback_models: tuple[str, ...] | None = None,
        debug: bool = False,
        total_budget: float = TOTAL_BUDGET_SECONDS,
        on_request: Callable[[], None] | None = None,
        on_tokens: Callable[[str, int], None] | None = None,
    ) -> None:
        self._on_tokens = on_tokens
        # Journal des appels : type, modèle, jetons d'entrée et de sortie, durée.
        self.calls: list[dict[str, object]] = []
        self._total_budget = total_budget
        self._on_request = on_request
        self._debug_enabled = debug
        providers = settings.providers
        if not providers:
            if not settings.api_key:
                raise MissingAPIKeyError(
                    "LLM_API_KEY est absent. Ajoutez votre clé API dans detective/.env."
                )
            configured_fallbacks = (
                fallback_models
                if fallback_models is not None
                else _read_fallback_models()
            )
            providers = tuple(
                Provider(settings.base_url, model, "LLM_API_KEY", settings.api_key)
                for model in dict.fromkeys(
                    name.strip()
                    for name in (settings.model, *configured_fallbacks)
                    if name.strip()
                )
            )
        for provider in providers:
            if not provider.api_key:
                self._debug(
                    f"{provider.base_url} {provider.model} : ignoré "
                    f"({provider.key_name} absente)"
                )
        self._providers = tuple(p for p in providers if p.api_key)
        if not self._providers:
            names = ", ".join(dict.fromkeys(p.key_name for p in providers))
            raise MissingAPIKeyError(
                f"Aucun fournisseur n'a de clé. Renseignez l'une de : {names}."
            )
        self._models = tuple(p.model for p in self._providers)
        clients: dict[tuple[str, str], OpenAI] = {}
        for provider in self._providers:
            key = (provider.base_url, provider.api_key or "")
            if key not in clients:
                clients[key] = client if client is not None else create_client(*key)
        self._clients = clients
        self._system_prompt = (
            Path(__file__).parent / "prompts" / "detective.md"
        ).read_text(encoding="utf-8")
        self._verdict_prompt = (
            Path(__file__).parent / "prompts" / "verdict.md"
        ).read_text(encoding="utf-8")
        self._classifier_prompt = (
            Path(__file__).parent / "prompts" / "juge.md"
        ).read_text(encoding="utf-8")

    def generate_message(self, context: dict[str, object]) -> str:
        return self._complete(self._system_prompt, context, "réplique")

    def generate_verdict(self, context: dict[str, object]) -> str:
        return self._complete(self._verdict_prompt, context, "verdict")

    def classify_answers(self, context: dict[str, object]) -> str:
        return self._complete(self._classifier_prompt, context, "juge de contenu")

    def _count(self, kind: str, model: str, response: Any, started: float) -> None:
        usage = getattr(response, "usage", None)
        entree = int(getattr(usage, "prompt_tokens", 0) or 0)
        sortie = int(getattr(usage, "completion_tokens", 0) or 0)
        details = getattr(usage, "completion_tokens_details", None)
        raisonnement = getattr(details, "reasoning_tokens", None)
        if raisonnement is None:  # estimation : ~4 caractères par jeton
            message = response.choices[0].message if response.choices else None
            thought = getattr(message, "reasoning", None) or ""
            raisonnement = min(sortie, round(len(thought) / 4))
        self.calls.append({
            "type": kind, "modele": model, "entree": entree, "sortie": sortie,
            "raisonnement": int(raisonnement or 0), "visible": sortie - int(raisonnement or 0),
            "secondes": round(time.monotonic() - started, 2),
        })
        if self._on_tokens:
            self._on_tokens(model, entree + sortie)

    def _complete(self, system_prompt: str, context: dict[str, object], kind: str = "réplique") -> str:
        payload = json.dumps(context, ensure_ascii=False)
        errors: list[str] = []
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Contexte de la partie (JSON) :\n{payload}",
            },
        ]

        deadline = time.monotonic() + self._total_budget
        quota = False
        for index, provider in enumerate(self._providers):
            reserve = RESERVE_PER_PROVIDER_SECONDS * (len(self._providers) - index - 1)
            model = provider.model
            client = self._clients[(provider.base_url, provider.api_key or "")]
            for attempt in range(MAX_ATTEMPTS_PER_MODEL):
                remaining = deadline - time.monotonic()
                timeout = min(REQUEST_TIMEOUT_SECONDS, remaining - reserve)
                if timeout < MIN_ATTEMPT_SECONDS:
                    if attempt:
                        break
                    # Chaque fournisseur a droit à un essai s'il reste du temps.
                    timeout = min(MIN_ATTEMPT_SECONDS, remaining)
                if timeout <= 0:
                    break
                self._debug(WAITING_MESSAGE)
                started = time.monotonic()
                if self._on_request:
                    self._on_request()
                try:
                    response = client.chat.completions.create(
                        model=model,
                        messages=messages,
                        timeout=timeout,
                        **request_options(model),
                    )
                except OpenAIError as error:
                    detail = f"{type(error).__name__}: {error}".replace(
                        provider.api_key or "", "***"
                    )
                    self._debug_attempt(provider, attempt, started, detail)
                    errors.append(f"{model}: {detail}")
                    if isinstance(error, APIStatusError) and error.status_code in {402, 403, 429}:
                        quota = True
                        break  # fournisseur suivant, sans attendre
                    if isinstance(error, APIStatusError) and error.status_code == 404:
                        break
                    retryable = isinstance(error, APITimeoutError) or (
                        isinstance(error, APIStatusError)
                        and error.status_code == 503
                    )
                    if retryable and attempt < MAX_ATTEMPTS_PER_MODEL - 1:
                        delay = 2**attempt
                        self._debug(f"Nouvel essai dans {delay} s.")
                        time.sleep(delay)
                        continue
                    break

                self._count(kind, model, response, started)
                usable = bool(
                    response.choices
                    and isinstance(response.choices[0].message.content, str)
                    and response.choices[0].message.content.strip()
                )
                self._debug_attempt(
                    provider, attempt, started, "aucune" if usable else "réponse vide"
                )
                if not response.choices:
                    errors.append(f"{model}: réponse sans choix")
                    break
                message = response.choices[0].message.content
                if isinstance(message, str) and message.strip():
                    return message.strip()
                errors.append(f"{model}: réponse vide ou non textuelle")
                break

        details = "; ".join(errors)
        raise AllModelsFailedError(
            f"Tous les modèles du détective ont échoué. {details}",
            quota=quota,
        )

    def _debug(self, line: str) -> None:
        if self._debug_enabled:
            print(f"[debug] {line}", file=sys.stderr, flush=True)

    def _debug_attempt(
        self, provider: Provider, attempt: int, started: float, error: str
    ) -> None:
        self._debug(
            f"{provider.base_url} {provider.model} essai {attempt + 1} : "
            f"{time.monotonic() - started:.1f} s, erreur : {error}"
        )
