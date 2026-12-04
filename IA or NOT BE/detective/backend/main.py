"""Serveur web : le musée et son détective en « captcha » sur pages/musee.html.

    python -m backend.main            # puis http://127.0.0.1:8000/pages/musee.html

Même moteur que le terminal. La clé reste côté serveur. Les temps de réponse
sont chronométrés ici, jamais déclarés par le navigateur. Seuls les fichiers du
site sont servis (jamais .env, .git, games/ ni le code). Par défaut le serveur
n'écoute que ce PC ; --host 0.0.0.0 le publie (hébergeur, voir render.yaml).
"""

import argparse
from contextlib import asynccontextmanager
from pathlib import Path
import secrets
import socket
from threading import Lock, Timer
import time
from typing import Callable
from urllib.parse import urlsplit
from urllib.request import urlopen
import webbrowser

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from backend.brain.base import DetectiveBrain
from backend.cle import FORMAT, FOURNISSEURS, check_key, find_provider, has_key, save_key
from backend.cli import _build_brain
from backend.config import PROJECT_ROOT
from backend.engine.minijeux import tirer_devise, tirer_rafale
from backend.game.error_log import log_error
from backend.game.game_log import save_game
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus
from backend.game.verdict import Verdict
from backend.tools import spelling
from backend.tools.sensors.hf_detector import ENGINE as OCULUS


SITE_ROOT = Path(__file__).resolve().parents[3]
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PUBLIC_FILES = ("index.html", "data.json")
PUBLIC_DIRS = ("css", "js", "pages", "images", "casse-site")
MAX_GAMES = 100
GAME_LIFETIME = 30 * 60
MAX_TEXT = 4000
LOCAL_HOSTS = ("127.0.0.1", "localhost")
RAFALE_INTRO = "Jeu de vitesse ! Trois questions, un seul mot à chaque fois."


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
            raise HTTPException(409, "La devise est déjà en cours de saisie.")
        return self._step("etalon", devise=self.devise)

    def send(self, text: str) -> dict:
        elapsed = 0.0 if self.started is None else self.clock() - self.started
        answer = text.strip()
        if self.etape in ("lecture", "verdict") or (self.etape == "question" and not answer):
            if self.etape == "question":
                raise HTTPException(422, "Une réponse vide ne compte pas.")
            raise HTTPException(409, "Aucune réponse n'est attendue à cette étape.")
        self.history.append({"qui": "visitor", "texte": answer or "(passé)"})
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


class Cle(BaseModel):
    cle: str
    fournisseur: str | None = None


class Envoi(BaseModel):
    numero: int
    texte: str = Field(default="", max_length=MAX_TEXT)


def create_app(
    brain_factory: Callable[[], DetectiveBrain] = lambda: _build_brain(False),
    clock: Callable[[], float] = time.monotonic,
    start_oculus: bool = True,
    env_file: Path = PROJECT_ROOT / ".env",
    key_check: Callable[..., list[str] | bool | None] = check_key,
    public: bool = False,
) -> FastAPI:
    games: dict[str, Partie] = {}
    registry = Lock()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        spelling.load_dictionary()  # la première partie n'attend pas
        if start_oculus:
            OCULUS.start()
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method == "POST" and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Origine refusée."}, status_code=403)
        return await call_next(request)

    def find(identifier: str) -> Partie:
        partie = games.get(identifier)
        if partie is None:
            raise HTTPException(404, "Partie inconnue ou expirée.")
        partie.touched = clock()
        return partie

    @app.get("/api/cle")
    def key_present() -> dict:
        # En ligne, la clé vient de l'hébergeur : aucun visiteur n'en saisit.
        return {
            "presente": public or has_key(env_file),
            "fournisseurs": [{"id": f.id, "nom": f.nom, "prefixe": f.prefixe} for f in FOURNISSEURS],
        }

    @app.post("/api/cle")
    def give_key(body: Cle, request: Request) -> dict:
        if public or request.url.hostname not in LOCAL_HOSTS:
            raise HTTPException(403, "La clé ne se saisit que sur ce PC.")
        with registry:
            if has_key(env_file):  # un visiteur ne remplace jamais la clé en place
                raise HTTPException(409, "Une clé est déjà configurée.")
            key = body.cle.strip()
            if not FORMAT.fullmatch(key):
                raise HTTPException(422, "Format inattendu.")
            provider = find_provider(key, body.fournisseur)
            if provider is None:
                raise HTTPException(400, "Fournisseur à préciser.")
            models = key_check(provider, key)
            if models is False:
                raise HTTPException(401, "Clé refusée.")
            if not models:
                raise HTTPException(503, "Fournisseur injoignable.")
            try:
                save_key(provider, key, models, env_file)
            except OSError as error:
                log_error("écriture de la clé", type(error).__name__)
                raise HTTPException(500, "Impossible d'écrire le fichier .env.") from None
        return {"presente": True, "fournisseur": provider.nom, "modele": models[0]}

    @app.post("/api/partie")
    def new_game() -> dict:
        partie = Partie(brain_factory(), clock)
        identifier = secrets.token_urlsafe(18)
        with registry:
            for key, other in list(games.items()):
                if clock() - other.touched > GAME_LIFETIME:
                    del games[key]
            while len(games) >= MAX_GAMES:
                del games[min(games, key=lambda k: games[k].touched)]
            games[identifier] = partie
        return partie.view(id=identifier, devise=partie.devise)

    @app.get("/api/partie/{identifier}")
    def resume(identifier: str) -> dict:
        partie = find(identifier)
        with partie.lock:
            return partie.resume()

    @app.post("/api/partie/{identifier}/pret")
    def ready(identifier: str) -> dict:
        partie = find(identifier)
        with partie.lock:
            return partie.ready()

    @app.post("/api/partie/{identifier}/envoi")
    def send(identifier: str, envoi: Envoi) -> dict:
        partie = find(identifier)
        with partie.lock:
            if envoi.numero != partie.numero:
                # Réponse perdue en route : le même envoi rend le même résultat.
                if partie.last and partie.last[:2] == (envoi.numero, envoi.texte):
                    return partie.last[2]
                raise HTTPException(409, "Cette réponse est déjà enregistrée.")
            reply = partie.send(envoi.texte)
            partie.last = (envoi.numero, envoi.texte, reply)
            return reply

    @app.get("/{path:path}")
    def site(path: str) -> FileResponse:
        target = public_path(path or "index.html")
        if target is None:
            raise HTTPException(404, "Page introuvable.")
        return FileResponse(target, headers={"Cache-Control": "no-cache"})

    return app


def public_path(path: str) -> Path | None:
    """Le fichier demandé, seulement s'il fait partie du site public."""
    target = (SITE_ROOT / path).resolve()
    if not target.is_file() or target.name.startswith("."):
        return None
    if any(target == SITE_ROOT / name for name in PUBLIC_FILES):
        return target
    allowed = (*(SITE_ROOT / name for name in PUBLIC_DIRS), FRONTEND)
    return target if any(target.is_relative_to(folder) for folder in allowed) else None


def key_status() -> str:
    """Dit où mettre la clé, sans jamais l'afficher."""
    where = PROJECT_ROOT / ".env"
    if has_key(where):
        return "Clé API détectée : questions rédigées par l'IA."
    return f"Aucune clé : le détective la demandera dans le musée (ou GROQ_API_KEY dans {where})."


def port_busy(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def already_serving(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/api/cle", timeout=3) as reply:
            return b"presente" in reply.read()
    except OSError:
        return False


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="python -m backend.main")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 chez un hébergeur")
    parser.add_argument("--open", action="store_true", help="ouvre le musée dans le navigateur")
    options = parser.parse_args()
    url = f"http://127.0.0.1:{options.port}/pages/musee.html"
    if port_busy(options.port):
        if already_serving(options.port):  # second double-clic : rien à relancer
            print(f"Le détective tourne déjà : {url}")
            if options.open:
                webbrowser.open(url)
            return
        raise SystemExit(f"Le port {options.port} est pris par un autre programme : "
                         "ferme-le ou lance avec --port 8010.")
    print(key_status())
    print(f"Musée : {url}")
    if options.open:
        Timer(3, webbrowser.open, [url]).start()
    app = create_app(public=options.host not in LOCAL_HOSTS)
    uvicorn.run(app, host=options.host, port=options.port, log_level="warning")


if __name__ == "__main__":
    main()
