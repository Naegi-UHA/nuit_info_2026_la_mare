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
from backend.game.error_log import log_error
from backend.partie import MAX_TEXT, Parties, Refus
from backend.tools import spelling
from backend.tools.sensors.hf_detector import ENGINE as OCULUS


SITE_ROOT = Path(__file__).resolve().parents[3]
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PUBLIC_FILES = ("index.html", "data.json")
PUBLIC_DIRS = ("css", "js", "pages", "images", "casse-site")
LOCAL_HOSTS = ("127.0.0.1", "localhost")


class Cle(BaseModel):
    cle: str
    fournisseur: str | None = None


class Envoi(BaseModel):
    numero: int
    texte: str = Field(default="", max_length=MAX_TEXT)
    colle: int = Field(default=0, ge=0)  # caractères collés, vus par la page


def create_app(
    brain_factory: Callable[[], DetectiveBrain] = lambda: _build_brain(False),
    clock: Callable[[], float] = time.monotonic,
    start_oculus: bool = True,
    env_file: Path = PROJECT_ROOT / ".env",
    key_check: Callable[..., list[str] | bool | None] = check_key,
    public: bool = False,
) -> FastAPI:
    parties = Parties(brain_factory, clock)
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

    @app.exception_handler(Refus)
    async def refused(_: Request, refus: Refus):
        return JSONResponse({"detail": refus.detail}, status_code=refus.status_code)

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
        return parties.new()

    @app.get("/api/partie/{identifier}")
    def resume(identifier: str) -> dict:
        return parties.resume(identifier)

    @app.post("/api/partie/{identifier}/pret")
    def ready(identifier: str) -> dict:
        return parties.ready(identifier)

    @app.post("/api/partie/{identifier}/envoi")
    def send(identifier: str, envoi: Envoi) -> dict:
        return parties.send(identifier, envoi.numero, envoi.texte, envoi.colle)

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
