"""Bascule entre le cerveau LLM et le mode préécrit, sans jamais bloquer la partie."""

import sys
from threading import Thread
from typing import Any, Callable

from backend.brain.openai_compat import BrainError
from backend.brain.scripted import ScriptedBrain
from backend.game.error_log import log_error, scrub


FAILURES_BEFORE_BREAKER = 2


class ResilientBrain:
    def __init__(
        self,
        primary: Any | None,
        fallback: ScriptedBrain | None = None,
        turn_budget: float = 25.0,
        online: bool = True,
        quota_exhausted: bool = False,
        debug: bool = False,
        log: Callable[[str, object], None] = log_error,
    ) -> None:
        self.primary = primary
        self._counted = primary  # garde le journal des jetons après disable()
        self.fallback = fallback or ScriptedBrain()
        self.turn_budget = turn_budget
        self.online = online and primary is not None
        self.quota_exhausted = quota_exhausted
        self.failures = 0
        self._debug_enabled = debug
        self._log = log

    def disable(self) -> None:
        """Plus aucun appel réseau (interruption par le visiteur)."""
        self.online = False
        self.primary = None

    def _note(self, where: str, detail: object) -> None:
        self._log(where, detail)
        if self._debug_enabled:
            print(f"[debug] {where} : {scrub(str(detail))}", file=sys.stderr, flush=True)

    def _call(self, function: Callable[[dict], str], context: dict) -> str:
        """Appel borné par le budget du tour, quoi que fasse le SDK."""
        outcome: dict[str, Any] = {}

        def run() -> None:
            try:
                outcome["value"] = function(context)
            except BaseException as error:
                outcome["error"] = error

        worker = Thread(target=run, daemon=True)
        worker.start()
        worker.join(self.turn_budget)
        if "error" in outcome:
            raise outcome["error"]
        if "value" not in outcome:
            raise BrainError(f"budget du tour dépassé ({self.turn_budget:.0f} s)")
        return outcome["value"]

    def generate_message(self, context: dict[str, object]) -> str:
        if self.online:
            try:
                message = self._call(self.primary.generate_message, context)
            except Exception as error:
                self.failures += 1
                self._note("tour en mode préécrit", error)
                quota = getattr(error, "quota", False)
                self.quota_exhausted = self.quota_exhausted or quota
                if quota or self.failures >= FAILURES_BEFORE_BREAKER:
                    self.online = False
                    self._note("coupe-circuit", "fin de partie en mode préécrit")
            else:
                self.failures = 0
                return message
        return self.fallback.generate_message(context)

    def generate_verdict(self, context: dict[str, object]) -> str:
        # Même coupe-circuit ouvert, l'API peut être revenue ; pas si le quota est mort.
        if self.primary is None or self.quota_exhausted:
            raise BrainError("verdict rédigé par gabarit")
        try:
            return self._call(self.primary.generate_verdict, context)
        except Exception as error:
            self._note("verdict par gabarit", error)
            raise BrainError("verdict rédigé par gabarit") from error

    def classify_answers(self, context: dict[str, object]) -> str:
        """Secours de classification : jamais si l'API est coupée ou le quota mort."""
        classify = getattr(self.primary, "classify_answers", None)
        if classify is None or not self.online or self.quota_exhausted:
            raise BrainError("classification par règles seulement")
        return self._call(classify, context)

    @property
    def calls(self) -> list[dict[str, object]]:
        """Journal des appels LLM (jetons d'entrée et de sortie, par appel)."""
        return list(getattr(self._counted, "calls", []) or [])
