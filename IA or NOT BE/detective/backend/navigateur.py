"""Le « serveur » du détective quand tout tourne dans le navigateur.

Même moteur et mêmes routes que backend/main.py, appelés par un Web Worker
(Pyodide) : rien à installer. La clé reste en mémoire de l'onglet et n'est
envoyée qu'à son fournisseur ; rien n'est écrit dans un fichier .env.
Dans le navigateur, backend.navigateur_openai doit être installé avant l'import.
"""

import json
import os
import sys
import time
from typing import Callable

from backend.brain.openai_compat import OpenAICompatBrain
from backend.brain.resilient import ResilientBrain
from backend.cle import FORMAT, Fournisseur, check_key, find_provider
from backend.config import Provider, Settings
from backend.game.error_log import log_error
from backend.partie import MAX_TEXT, Parties, Refus


TURN_BUDGET_SECONDS = 25.0


def run_without_threads() -> None:
    """Une page web n'a pas de threads Python : le travail se fait à la suite."""
    import threading
    from concurrent import futures

    class Immediate:
        def __init__(self, max_workers: int | None = None) -> None:
            pass

        def __enter__(self) -> "Immediate":
            return self

        def __exit__(self, *_) -> None:
            pass

        def map(self, function, *iterables):
            return list(map(function, *iterables))

    threading.Thread.start = lambda self: self.run()
    threading.Thread.join = lambda self, timeout=None: None
    futures.ThreadPoolExecutor = Immediate
    registry = sys.modules.get("backend.tools.registry")
    if registry is not None:
        registry.ThreadPoolExecutor = Immediate


class Navigateur:
    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        key_check: Callable[..., list[str] | bool | None] = check_key,
    ) -> None:
        self.key_check = key_check
        self.provider: Fournisseur | None = None
        self.key = ""
        self.models: list[str] = []
        self.parties = Parties(self._brain, clock)

    def _brain(self) -> ResilientBrain:
        if self.provider is None:
            return ResilientBrain(None)
        chain = tuple(
            Provider(self.provider.url, model, self.provider.variable, self.key)
            for model in self.models
        )
        try:
            primary = OpenAICompatBrain(
                Settings(self.provider.url, None, self.models[0], providers=chain),
                total_budget=TURN_BUDGET_SECONDS,
            )
        except Exception as error:
            log_error("démarrage en mode préécrit", error)
            return ResilientBrain(None)
        return ResilientBrain(primary, turn_budget=TURN_BUDGET_SECONDS)

    def give_key(self, body: dict) -> dict:
        key = str(body.get("cle", "")).strip()
        if not FORMAT.fullmatch(key):
            raise Refus(422, "Format inattendu.")
        provider = find_provider(key, body.get("fournisseur") or None)
        if provider is None:
            raise Refus(400, "Fournisseur à préciser.")
        # Modèles déjà vérifiés dans cet onglet : pas de nouvel appel au rechargement.
        known = [m for m in body.get("modeles") or [] if isinstance(m, str) and m]
        models = known or self.key_check(provider, key)
        if models is False:
            raise Refus(401, "Clé refusée.")
        if not models:
            raise Refus(503, "Fournisseur injoignable.")
        self.provider, self.key, self.models = provider, key, list(models)
        os.environ[provider.variable] = key  # pour que les journaux la masquent
        return {"presente": True, "id": provider.id, "fournisseur": provider.nom,
                "modele": self.models[0], "modeles": self.models}

    def route(self, method: str, path: str, body: dict) -> dict:
        parts = path.strip("/").split("/")
        if parts == ["api", "cle"] and method == "POST":
            return self.give_key(body)
        if parts == ["api", "partie"] and method == "POST":
            return self.parties.new()
        if parts[:2] == ["api", "partie"] and len(parts) == 3 and method == "GET":
            return self.parties.resume(parts[2])
        if parts[:2] == ["api", "partie"] and len(parts) == 4 and method == "POST":
            if parts[3] == "pret":
                return self.parties.ready(parts[2])
            if parts[3] == "envoi":
                numero, texte = body.get("numero"), body.get("texte", "")
                colle = body.get("colle", 0)
                colle = colle if isinstance(colle, int) and colle > 0 else 0
                if not isinstance(numero, int) or not isinstance(texte, str) or len(texte) > MAX_TEXT:
                    raise Refus(422, "Envoi invalide.")
                return self.parties.send(parts[2], numero, texte, colle)
        raise Refus(404, "Chemin inconnu.")

    def requete(self, method: str, path: str, body: str = "") -> str:
        """Entrée appelée depuis JavaScript : tout passe en texte JSON."""
        try:
            status, data = 200, self.route(method, path, json.loads(body or "{}"))
        except Refus as refus:
            status, data = refus.status_code, {"detail": refus.detail}
        except Exception as error:
            log_error("moteur du navigateur", error)
            status, data = 500, {"detail": "Erreur du moteur."}
        return json.dumps({"status": status, "data": data}, ensure_ascii=False)
