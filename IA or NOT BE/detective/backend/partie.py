"""Déroulement d'une partie dans la fenêtre du musée.

Partagé par le serveur local (backend/main.py) et le moteur exécuté dans le
navigateur (backend/navigateur.py).
"""

import secrets
from threading import Lock
from typing import Callable

from backend.brain.base import DetectiveBrain
from backend.engine.minijeux import tirer_devise, tirer_rafale
from backend.game.error_log import log_error
from backend.game.game_log import save_game
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus
from backend.game.verdict import Verdict


MAX_TEXT = 4000
PASTE_MIN_CHARS = 4
PASTE_MIN_SHARE = 0.5
MAX_GAMES = 100
GAME_LIFETIME = 30 * 60
RAFALE_INTRO = "Jeu de vitesse ! Trois questions, un seul mot à chaque fois."


class Refus(Exception):
    """Demande impossible à cette étape ; le code suit ceux du web."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class Partie:
    """Une partie en cours : où en est le visiteur, et depuis quand il écrit."""

    def __init__(self, brain: DetectiveBrain, clock: Callable[[], float]) -> None:
        self.clock = clock
        self.game = GameOrchestrator(brain)
        self.session = GameSession()
        self.lock = Lock()
        self.touched = clock()
        self.numero = 0  # numéro d'étape : un double envoi est refusé
        self.etape = "lecture"  # lecture → etalon → question / rafale → verdict
        self.started: float | None = None
        self.devise = tirer_devise()
        self.rafale: list[str] = []
        self.next_line = ""
        self.last: tuple[int, str, dict] | None = None  # dernier envoi et sa réponse
        self.history: list[dict[str, str]] = []  # conversation, pour la reprise
        self.current: dict = {}  # dernière étape envoyée au navigateur
        try:
            self.opening = self.game.start(self.session)
        except Exception as error:
            log_error("ouverture", error)
            self.opening = self.game.emergency_question(self.session)

    def view(self, **extra: object) -> dict:
        return {
            "etape": self.etape,
            "numero": self.numero,
            "reponses": self.session.answer_count,
            "total": GameSession.MAX_ANSWERS,
            **extra,
        }

    def _step(self, etape: str, **extra: object) -> dict:
        self.etape = etape
        self.numero += 1
        self.started = self.clock() if etape != "lecture" else None
        for name in ("intro", "message"):
            if extra.get(name):
                self.history.append({"qui": "detective", "texte": str(extra[name])})
        self.current = self.view(**extra)
        return self.current

    def resume(self) -> dict:
        """État complet après un rechargement ; le chronomètre, lui, a continué."""
        return {**(self.current or self.view()), "devise": self.devise, "historique": self.history}

    def ready(self) -> dict:
        """La devise est lue : le chronomètre de recopie part maintenant."""
        if self.etape == "etalon":  # demande répétée : le chronomètre continue
            return self.view(devise=self.devise)
        if self.etape != "lecture":
            raise Refus(409, "La devise est déjà en cours de saisie.")
        return self._step("etalon", devise=self.devise)

    def send(self, text: str, colle: int = 0) -> dict:
        elapsed = 0.0 if self.started is None else self.clock() - self.started
        answer = text.strip()
        if self.etape in ("lecture", "verdict") or (self.etape == "question" and not answer):
            if self.etape == "question":
                raise Refus(422, "Une réponse vide ne compte pas.")
            raise Refus(409, "Aucune réponse n'est attendue à cette étape.")
        self.history.append({"qui": "visitor", "texte": answer or "(passé)"})
        if self.etape != "etalon" and _pasted(answer, colle):
            lieu = "rafale" if self.etape == "rafale" else f"tour {self.session.answer_count + 1}"
            self.session.minijeux.setdefault("collages", []).append(lieu)
        if self.etape == "etalon":
            self.session.minijeux["etalon"] = {"phrase": self.devise, **_timed(answer, text, elapsed)}
            return self._step("question", message=self.opening)
        if self.etape == "rafale":
            done = self.session.minijeux["rafale"]
            done.append({"question": self.rafale[len(done)], **_timed(answer, text, elapsed)})
            if len(done) < len(self.rafale):
                return self._step("rafale", message=f"{self.rafale[len(done)]} ?")
            return self._step("question", message=self.next_line)
        return self._answer(answer, text, elapsed)

    def _answer(self, answer: str, raw: str, elapsed: float) -> dict:
        count = self.session.answer_count
        try:
            result = self.game.answer(
                self.session, answer, response_seconds=elapsed,
                raw_text=raw, line_count=raw.count("\n") + 1,
            )
            message, verdict = result.message, result.verdict
        except Exception as error:  # le tour continue en mode préécrit
            log_error("tour web", error)
            if self.session.answer_count == count and self.session.status is SessionStatus.ACTIVE:
                message, verdict = self.game.record_offline(self.session, answer, elapsed)
            else:
                message, verdict = None, self.game.conclude(self.session)
        if verdict is not None:
            self._save(verdict)
            return self._step("verdict", verdict=_public_verdict(verdict))
        if self.session.answer_count == 3 and "rafale" not in self.session.minijeux:
            self.session.minijeux["rafale"] = []
            self.rafale, self.next_line = list(tirer_rafale()), message
            return self._step("rafale", intro=RAFALE_INTRO, message=f"{self.rafale[0]} ?")
        return self._step("question", message=message)

    def _save(self, verdict: Verdict) -> None:
        try:
            save_game(self.session, verdict, self.game.last_session_signals,
                      llm_labels=self.game.last_llm_labels,
                      content_judge=self.game.last_content_judge)
        except Exception as error:
            log_error("sauvegarde de la partie web", error)


def _pasted(answer: str, colle: int) -> bool:
    """La réponse vient-elle surtout d'un collage ? (caractères collés annoncés par la page)"""
    return colle >= PASTE_MIN_CHARS and colle >= PASTE_MIN_SHARE * len(answer)


def _timed(answer: str, raw: str, elapsed: float) -> dict:
    """Saisie de mini-jeu, au même format que le terminal ; vide = abstention."""
    return {
        "reponse": answer,
        "secondes": round(elapsed, 2) if answer else None,
        "lignes": raw.count("\n") + 1,
    }


def _public_verdict(verdict: Verdict) -> dict:
    doubts = dict.fromkeys(d for d in (verdict.explanation, verdict.uncertainty) if d)
    return {
        "label": verdict.label,
        "pourcentage": verdict.suspicion_percent,
        "certitude": verdict.certainty,
        "conclusion": verdict.conclusion,
        "preuves": list(verdict.evidence),
        "contre_preuves": list(verdict.counter_evidence),
        "doutes": list(doubts),
        "changement": verdict.what_would_change_my_mind,
    }


class Parties:
    """Les parties en cours, et les gestes qu'un visiteur peut y faire."""

    def __init__(self, brain_factory: Callable[[], DetectiveBrain], clock: Callable[[], float]) -> None:
        self.brain_factory = brain_factory
        self.clock = clock
        self.games: dict[str, Partie] = {}
        self.registry = Lock()

    def find(self, identifier: str) -> Partie:
        partie = self.games.get(identifier)
        if partie is None:
            raise Refus(404, "Partie inconnue ou expirée.")
        partie.touched = self.clock()
        return partie

    def new(self) -> dict:
        partie = Partie(self.brain_factory(), self.clock)
        identifier = secrets.token_urlsafe(18)
        with self.registry:
            for key, other in list(self.games.items()):
                if self.clock() - other.touched > GAME_LIFETIME:
                    del self.games[key]
            while len(self.games) >= MAX_GAMES:
                del self.games[min(self.games, key=lambda k: self.games[k].touched)]
            self.games[identifier] = partie
        return partie.view(id=identifier, devise=partie.devise)

    def resume(self, identifier: str) -> dict:
        partie = self.find(identifier)
        with partie.lock:
            return partie.resume()

    def ready(self, identifier: str) -> dict:
        partie = self.find(identifier)
        with partie.lock:
            return partie.ready()

    def send(self, identifier: str, numero: int, texte: str, colle: int = 0) -> dict:
        partie = self.find(identifier)
        with partie.lock:
            if numero != partie.numero:
                # Réponse perdue en route : le même envoi rend le même résultat.
                if partie.last and partie.last[:2] == (numero, texte):
                    return partie.last[2]
                raise Refus(409, "Cette réponse est déjà enregistrée.")
            reply = partie.send(texte, colle)
            partie.last = (numero, texte, reply)
            return reply
