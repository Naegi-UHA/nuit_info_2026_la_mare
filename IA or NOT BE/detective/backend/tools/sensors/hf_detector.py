"""Capteur Oculus : détecteur local (DeBERTa-v3), indice faible uniquement.

Le modèle se charge une seule fois, en arrière-plan. Tant qu'il n'est pas prêt,
ou à la moindre erreur, le capteur s'abstient et le jeu continue.
"""

import atexit
import json
import os
import queue
import subprocess
import sys
import threading
import time
from typing import Any, Callable

from backend.config import PROJECT_ROOT
from backend.game.error_log import log_error
from backend.tools.base import Signal
from backend.tools.emit import threshold


MODEL_DIR = PROJECT_ROOT.parent / "models" / "oculus"
# Avertissements de chargement qui rendent le modèle inutilisable.
BLOCKING_WARNINGS = ("were not initialized", "were not used", "newly initialized")


class WeightsMismatch(RuntimeError):
    pass


def free_ram_mb() -> float | None:
    if sys.platform != "win32":
        return None
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong)
            for name in ("total", "free", "tp", "fp", "tv", "fv", "ev")
        ]

    status = Status()
    status.length = ctypes.sizeof(Status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.free / 1024 / 1024


def check_loading(info: dict[str, Any], messages: list[str]) -> None:
    """Refuse un modèle dont les poids ne correspondent pas exactement."""
    problems = [
        f"{key} : {len(info[key])}"
        for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
        if info.get(key)
    ]
    problems += [m for m in messages if any(w in m for w in BLOCKING_WARNINGS)]
    if problems:
        raise WeightsMismatch("poids incohérents (" + " ; ".join(problems)[:200] + ")")


def model_python() -> str:
    """Python de .venv (environnement vérifié) s'il existe, sinon celui du jeu.

    Le Python global de ce poste a torch, mais un scipy cassé empêche
    transformers de charger : on ne s'y fie pas.
    """
    venv = PROJECT_ROOT.parent.parent / ".venv"
    for candidate in (venv / "Scripts" / "python.exe", venv / "bin" / "python"):
        if candidate.is_file():
            return str(candidate)
    return sys.executable


class Worker:
    """Le modèle tourne dans un processus à part (backend/tools/oculus_worker.py)."""

    def __init__(self, command: list[str] | None = None) -> None:
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)  # Ctrl+C reste au jeu
        self.process = subprocess.Popen(
            command or [model_python(), "-m", "backend.tools.oculus_worker"],
            cwd=PROJECT_ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=flags,
        )
        self.pid = self.process.pid
        atexit.register(self.close)
        self._replies: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._listen, daemon=True).start()
        self.info = self._receive(threshold("oculus_chargement_max_secondes"))

    def _listen(self) -> None:
        for line in self.process.stdout:
            self._replies.put(line)
        self._replies.put("")  # le processus s'est arrêté

    def _receive(self, timeout: float) -> dict[str, Any]:
        try:
            line = self._replies.get(timeout=timeout)
        except queue.Empty:
            self.close()
            raise TimeoutError(f"pas de réponse du modèle en {timeout:.0f} s") from None
        if not line:
            raise RuntimeError(f"le processus du modèle s'est arrêté (code {self.process.wait()})")
        message = json.loads(line)
        if "error" in message:
            self.close()
            raise RuntimeError(message["error"])
        return message

    def __call__(self, text: str, pad: bool = False) -> float:
        self.process.stdin.write(json.dumps({"text": text, "pad": pad}) + "\n")
        self.process.stdin.flush()
        return float(self._receive(threshold("oculus_reponse_max_secondes"))["p"])

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.kill()


class DetectorEngine:
    """État partagé : « inactif », « chargement » ou « actif »."""

    def __init__(self, loader: Callable[[], Callable[[str], float]] = Worker) -> None:
        self.loader = loader
        self.state = "inactif"
        self.reason = "pas démarré"
        self.load_seconds: float | None = None
        self._predict: Callable[[str], float] | None = None
        self.worker: Any = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        """Lance le chargement en arrière-plan, une seule fois."""
        with self._lock:
            if self._thread is not None:
                return
            if os.environ.get("OCULUS_ENABLED", "1") == "0":
                self.reason = "désactivé (OCULUS_ENABLED=0)"
                return
            self.state, self.reason = "chargement", ""
            self._thread = threading.Thread(target=self._load, daemon=True, name="oculus")
            self._thread.start()

    def wait(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _load(self) -> None:
        started = time.monotonic()
        try:
            predict = self.loader()
        except BaseException as error:  # jamais d'arrêt du jeu à cause du modèle
            self._disable(error)
        else:
            self.load_seconds = time.monotonic() - started
            self._predict = self.worker = predict
            self.state = "actif"

    def _disable(self, error: BaseException) -> None:
        self._predict = None
        self.state = "inactif"
        self.reason = f"{type(error).__name__} : {error}"[:200]
        if isinstance(error, Exception):
            log_error("capteur oculus désactivé", error)

    def predict(self, text: str) -> float | None:
        predict = self._predict
        if predict is None:
            return None
        try:
            return predict(text)
        except BaseException as error:
            if isinstance(error, KeyboardInterrupt):
                raise
            self._disable(error)
            return None

    def planned(self) -> str:
        """État prévisible au lancement, sans attendre le chargement."""
        if self.state != "chargement":
            return self.status()
        from backend.scoring.settings import load_weights
        seuils = load_weights()["seuils"]
        free = free_ram_mb()
        modes = ["float32", *seuils.get("oculus_modes_legers_valides", [])]
        for mode in modes:
            if free is None or free >= seuils[f"oculus_ram_{mode}_mo"]:
                return f"chargement en arrière-plan ({mode}, {free or 0:.0f} Mo de RAM libre)"
        return f"inactif (RAM libre insuffisante : {free:.0f} Mo)"

    def status(self) -> str:
        if self.state == "inactif":
            return f"inactif ({self.reason})"
        info = getattr(self.worker, "info", None) or {}
        if self.state == "actif" and info.get("mode"):
            return f"actif ({info['mode']}, {info.get('ram_mo', '?')} Mo)"
        return self.state


ENGINE = DetectorEngine()


class OculusSensor:
    name = "oculus"

    def __init__(self, engine: DetectorEngine = ENGINE) -> None:
        self.engine = engine

    def _abstain(self, reason: str) -> Signal:
        return Signal(name=self.name, score=0.5, confidence=0.0, evidence=reason, abstain=True)

    def analyze(self, text: str) -> Signal:
        if len(text.split()) < threshold("oculus_mots_min"):
            return self._abstain("Réponse trop courte pour Oculus.")
        probability = self.engine.predict(text)
        if probability is None:
            return self._abstain(f"Oculus {self.engine.status()}.")
        probability = min(1.0, max(0.0, probability))
        # Poids croissant avec la longueur : Oculus ne lit rien sur 8 mots, bien plus sur 25.
        share = min(1.0, len(text.split()) / threshold("oculus_mots_plein"))
        return Signal(
            name=self.name,
            score=probability,
            confidence=threshold("oculus_confiance") * share,
            evidence=f"Détecteur de texte local : P(IA) = {probability:.0%}.",
        )


def build_tool() -> OculusSensor:
    return OculusSensor()
