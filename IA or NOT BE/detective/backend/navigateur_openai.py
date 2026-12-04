"""Remplaçant du paquet « openai » quand le moteur tourne dans le navigateur.

Le SDK officiel a besoin de sockets, absents d'une page web. Celui-ci offre la
petite surface que le jeu utilise, par requêtes synchrones depuis un Web Worker.
La clé ne part que dans l'en-tête, vers l'adresse du fournisseur choisi.
"""

import json
import sys
from types import ModuleType, SimpleNamespace
from typing import Callable


# (méthode, url, en-têtes, corps, délai en s) -> (statut, texte) ; statut 0 :
# injoignable ou refusé par le navigateur, -1 : délai dépassé.
Transport = Callable[[str, str, dict, str | None, float], tuple[int, str]]


class OpenAIError(Exception):
    pass


class APIConnectionError(OpenAIError):
    pass


class APITimeoutError(APIConnectionError):
    pass


class APIStatusError(OpenAIError):
    def __init__(self, status_code: int, message: str = "") -> None:
        super().__init__(f"Error code: {status_code} - {message[:200]}")
        self.status_code = status_code


class AuthenticationError(APIStatusError):
    pass


class PermissionDeniedError(APIStatusError):
    pass


class RateLimitError(APIStatusError):
    pass


_ERRORS = {401: AuthenticationError, 403: PermissionDeniedError, 429: RateLimitError}


def _xhr(method: str, url: str, headers: dict, body: str | None, timeout: float) -> tuple[int, str]:
    from js import XMLHttpRequest  # fourni par Pyodide

    request = XMLHttpRequest.new()
    request.open(method, url, False)
    request.timeout = int(timeout * 1000)
    for name, value in headers.items():
        request.setRequestHeader(name, value)
    try:
        request.send(body)
    except Exception as error:
        return (-1 if "Timeout" in str(error) else 0), ""
    return int(request.status), str(request.responseText)


def _object(value):
    """JSON -> objets à attributs, comme les réponses du SDK."""
    if isinstance(value, dict):
        return SimpleNamespace(**{key: _object(item) for key, item in value.items()})
    if isinstance(value, list):
        return [_object(item) for item in value]
    return value


class OpenAI:
    transport: Transport = staticmethod(_xhr)

    def __init__(self, api_key: str, base_url: str, timeout: float = 10.0,
                 max_retries: int = 0, default_headers: dict | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {"Authorization": f"Bearer {api_key}", **(default_headers or {})}
        if "api.anthropic.com" in self.base_url:  # exigé pour un appel depuis une page
            self.headers["anthropic-dangerous-direct-browser-access"] = "true"
        self.models = SimpleNamespace(list=self._list)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _call(self, method: str, path: str, body: dict | None, timeout: float) -> dict:
        headers = dict(self.headers)
        if body is not None:
            headers["Content-Type"] = "application/json"
        status, text = type(self).transport(
            method, self.base_url + path, headers,
            None if body is None else json.dumps(body), timeout)
        if status == -1:
            raise APITimeoutError("Request timed out.")
        if status == 0:
            raise APIConnectionError("Connection error.")
        if status >= 300:
            raise _ERRORS.get(status, APIStatusError)(status, text)
        try:
            return json.loads(text)
        except ValueError:
            raise APIConnectionError("Réponse illisible.") from None

    def _list(self) -> list:
        data = self._call("GET", "/models", None, self.timeout).get("data") or []
        return [_object(model) for model in data if isinstance(model, dict) and model.get("id")]

    def _create(self, *, model: str, messages: list, timeout: float | None = None, **options):
        reply = self._call("POST", "/chat/completions",
                           {"model": model, "messages": messages, **options},
                           timeout or self.timeout)
        choices = _object(reply.get("choices") or [])
        for choice in choices:
            if not hasattr(choice, "message"):
                choice.message = SimpleNamespace(content=None)
            elif not hasattr(choice.message, "content"):
                choice.message.content = None
        return SimpleNamespace(choices=choices, usage=_object(reply.get("usage")))


def install() -> None:
    """Se fait passer pour « openai » ; à appeler avant d'importer le moteur."""
    module = ModuleType("openai")
    for name in ("OpenAI", "OpenAIError", "APIConnectionError", "APITimeoutError",
                 "APIStatusError", "AuthenticationError", "PermissionDeniedError",
                 "RateLimitError"):
        setattr(module, name, globals()[name])
    sys.modules["openai"] = module
