"""Le moteur exécuté dans le navigateur, joué ici sans navigateur ni réseau."""

import json
import os
import re

import pytest

os.environ.setdefault("OCULUS_ENABLED", "0")

from backend.navigateur import Navigateur  # noqa: E402
from backend.navigateur_openai import (AuthenticationError, OpenAI,  # noqa: E402
                                       APIConnectionError, APITimeoutError, RateLimitError)
from scripts.construire_web import TARGET, build  # noqa: E402


KEY = "pplx-" + "a" * 40


def ask(moteur, method, path, body=None):
    reply = json.loads(moteur.requete(method, path, json.dumps(body or {})))
    return reply["status"], reply["data"]


def test_package_matches_the_sources():
    current = TARGET.read_text(encoding="utf-8").replace("\r\n", "\n") == build()
    assert current, "moteur-paquet.js n'est plus à jour : lance python scripts/construire_web.py"


def test_package_holds_no_secret():
    package = json.loads(build().split("window.DET_PAQUET = ", 1)[1].strip().removesuffix(";"))
    names = list(package["fichiers"])
    assert not [n for n in names if ".env" in n or "/games/" in n or n.endswith(".log")]
    assert all(n.startswith(("detective/backend/", "detective/config/", "detective/data/", "models/dict/"))
               for n in names)
    shaped = re.compile(r"(?:gsk_|sk-|xai-|pplx-|AIza)[A-Za-z0-9]{20,}")
    assert [n for n in names if shaped.search(package["fichiers"][n])] == []


def test_full_game_in_the_browser_engine(monkeypatch):
    monkeypatch.setattr("backend.partie.save_game", lambda *a, **k: None)
    now = [0.0]
    moteur = Navigateur(clock=lambda: now[0])
    status, state = ask(moteur, "POST", "/api/partie")
    game = state["id"]
    status, state = ask(moteur, "POST", f"/api/partie/{game}/pret")
    for _ in range(20):
        now[0] += 9
        text = "table" if state["etape"] == "rafale" else "bah jsp trop, genre ça"
        status, state = ask(moteur, "POST", f"/api/partie/{game}/envoi",
                            {"numero": state["numero"], "texte": text})
        assert status == 200
        if state["etape"] == "verdict":
            break
    assert state["verdict"]["label"] in ("HUMAIN", "IA")
    assert ask(moteur, "GET", f"/api/partie/{game}")[0] == 200
    assert ask(moteur, "GET", "/api/partie/inconnue")[0] == 404
    assert ask(moteur, "POST", f"/api/partie/{game}/envoi", {"numero": "x"})[0] == 422


@pytest.mark.parametrize("verdict, status", [(False, 401), (None, 503), (["sonar"], 200)])
def test_key_given_in_the_browser(monkeypatch, verdict, status):
    monkeypatch.delenv("PERPLEXITY_API_KEY", raising=False)
    moteur = Navigateur(key_check=lambda provider, key: verdict)
    code, data = ask(moteur, "POST", "/api/cle", {"cle": KEY})
    assert code == status and KEY not in json.dumps(data)
    os.environ.pop("PERPLEXITY_API_KEY", None)


def test_replacement_client_speaks_like_the_sdk(monkeypatch):
    sent = []
    answers = iter([(200, '{"choices":[{"message":{"content":"Bonsoir"}}],"usage":{"prompt_tokens":3}}'),
                    (401, "non"), (429, "trop"), (0, ""), (-1, "")])

    def transport(method, url, headers, body, timeout):
        sent.append((method, url, headers, body))
        return next(answers)

    monkeypatch.setattr(OpenAI, "transport", staticmethod(transport))
    client = OpenAI(api_key=KEY, base_url="https://api.anthropic.com/v1/")
    reply = client.chat.completions.create(model="m", messages=[], max_tokens=5)
    assert reply.choices[0].message.content == "Bonsoir" and reply.usage.prompt_tokens == 3
    method, url, headers, body = sent[0]
    assert url == "https://api.anthropic.com/v1/chat/completions" and KEY not in url + body
    assert headers["anthropic-dangerous-direct-browser-access"] == "true"
    for expected in (AuthenticationError, RateLimitError, APIConnectionError, APITimeoutError):
        with pytest.raises(expected):
            client.chat.completions.create(model="m", messages=[])
