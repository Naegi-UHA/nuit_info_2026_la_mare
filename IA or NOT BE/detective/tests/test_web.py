"""Le détective sur le web : déroulé complet hors ligne et fichiers servis."""

import os

import pytest

os.environ.setdefault("OCULUS_ENABLED", "0")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from backend.brain.resilient import ResilientBrain  # noqa: E402
from backend.cle import candidates, find_provider  # noqa: E402
from backend.config import load_settings  # noqa: E402
from backend.main import SITE_ROOT, create_app, public_path  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def web(monkeypatch):
    saved = []
    monkeypatch.setattr("backend.partie.save_game", lambda session, *a, **k: saved.append(session))
    clock = Clock()
    app = create_app(lambda: ResilientBrain(None), clock=clock, start_oculus=False)
    return TestClient(app), clock, saved


def _send(client, clock, game, state, text, seconds=12.0):
    clock.now += seconds
    reply = client.post(f"/api/partie/{game}/envoi", json={"numero": state["numero"], "texte": text})
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_full_game_offline(web):
    client, clock, saved = web
    state = client.post("/api/partie").json()
    game, motto = state["id"], state["devise"]
    clock.now += 30  # la lecture ne compte pas
    state = client.post(f"/api/partie/{game}/pret").json()
    state = _send(client, clock, game, state, motto, 20)
    rushes, answers = 0, 0
    while state["etape"] != "verdict":
        if state["etape"] == "rafale":
            rushes += 1
            state = _send(client, clock, game, state, "table", 2)
        else:
            answers += 1
            state = _send(client, clock, game, state, f"bah jsp trop, genre la {answers}e fois", 15)
    assert rushes == 3 and 5 <= answers <= 8
    assert state["verdict"]["label"] == "HUMAIN"
    [session] = saved
    assert session.minijeux["etalon"]["secondes"] == 20
    assert [c["secondes"] for c in session.minijeux["rafale"]] == [2, 2, 2]
    assert [r.response_seconds for r in session.answers] == [15] * answers


def test_double_send_and_empty_answer_are_refused(web):
    client, clock, _ = web
    state = client.post("/api/partie").json()
    game = state["id"]
    state = client.post(f"/api/partie/{game}/pret").json()
    old = dict(state)
    state = _send(client, clock, game, state, "")  # devise passée
    again = client.post(f"/api/partie/{game}/envoi", json={"numero": old["numero"], "texte": "x"})
    assert again.status_code == 409
    empty = client.post(f"/api/partie/{game}/envoi", json={"numero": state["numero"], "texte": "  "})
    assert empty.status_code == 422
    assert client.post("/api/partie/inconnue/pret").status_code == 404


def test_retry_after_a_lost_reply(web):
    """La réponse du serveur se perd : « Réessayer » ne bloque ni ne compte deux fois."""
    client, clock, _ = web
    state = client.post("/api/partie").json()
    game = state["id"]
    first = client.post(f"/api/partie/{game}/pret").json()
    clock.now += 5
    assert client.post(f"/api/partie/{game}/pret").json()["numero"] == first["numero"]
    clock.now += 5
    body = {"numero": first["numero"], "texte": "une devise"}
    sent = client.post(f"/api/partie/{game}/envoi", json=body).json()
    again = client.post(f"/api/partie/{game}/envoi", json=body)
    assert again.status_code == 200 and again.json() == sent


def test_other_origin_is_refused(web):
    client, _, _ = web
    reply = client.post("/api/partie", headers={"origin": "https://exemple.invalid"})
    assert reply.status_code == 403


@pytest.mark.parametrize("path", [
    "IA or NOT BE/detective/.env",
    "IA or NOT BE/detective/.env.example",
    "IA or NOT BE/detective/backend/main.py",
    "IA or NOT BE/detective/games/usage.json",
    "IA or NOT BE/detective/frontend/../.env",
    "pages/../IA or NOT BE/detective/.env",
    ".git/config",
    "../README.md",
])
def test_private_files_are_never_served(path):
    assert public_path(path) is None


def test_museum_loads_the_detective(web):
    client, _, _ = web
    page = client.get("/pages/musee.html")
    assert page.status_code == 200 and "detective/frontend/chat.js" in page.text
    for asset in ("chat.js", "style.css"):
        assert client.get(f"/IA%20or%20NOT%20BE/detective/frontend/{asset}").status_code == 200
    assert (SITE_ROOT / "images" / "pinguin.png").is_file()


FAKE_KEY = "gsk_" + "x" * 24


@pytest.fixture
def keyless(tmp_path, monkeypatch):
    for name in ("GROQ_API_KEY", "LLM_API_KEY", "LLM_PROVIDERS"):
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / ".env"
    verdicts = {"value": True}
    app = create_app(lambda: ResilientBrain(None), start_oculus=False, env_file=env,
                     key_check=lambda provider, key: verdicts["value"])
    return TestClient(app, base_url="http://127.0.0.1"), env, verdicts


def test_key_is_asked_checked_saved_and_never_replaced(keyless):
    client, env, verdicts = keyless
    assert client.get("/api/cle").json()["presente"] is False
    assert client.post("/api/cle", json={"cle": "nimporte\nLLM_MODEL=x"}).status_code == 422
    verdicts["value"] = False
    assert client.post("/api/cle", json={"cle": FAKE_KEY}).status_code == 401
    verdicts["value"] = None
    assert client.post("/api/cle", json={"cle": FAKE_KEY}).status_code == 503
    assert not env.exists()
    verdicts["value"] = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert client.post("/api/cle", json={"cle": "z" * 32}).status_code == 400  # à préciser
    reply = client.post("/api/cle", json={"cle": FAKE_KEY})
    assert reply.json()["fournisseur"] == "Groq" and FAKE_KEY not in reply.text
    assert f"GROQ_API_KEY={FAKE_KEY}" in env.read_text(encoding="utf-8")
    assert client.get("/api/cle").json()["presente"] is True
    other = client.post("/api/cle", json={"cle": "gsk_" + "y" * 24})
    assert other.status_code == 409 and FAKE_KEY in env.read_text(encoding="utf-8")


def test_key_only_from_this_computer(keyless):
    client, env, _ = keyless
    reply = client.post("/api/cle", json={"cle": FAKE_KEY}, headers={"host": "exemple.invalid"})
    assert reply.status_code == 403 and not env.exists()


def test_public_server_never_takes_a_key(tmp_path):
    env = tmp_path / ".env"
    app = create_app(lambda: ResilientBrain(None), start_oculus=False, env_file=env,
                     key_check=lambda provider, key: ["un-modele"], public=True)
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/api/cle").json()["presente"] is True
    assert client.post("/api/cle", json={"cle": FAKE_KEY}).status_code == 403
    assert not env.exists()


@pytest.mark.parametrize("key, chosen, variable, url", [
    ("gsk_" + "a" * 30, None, "GROQ_API_KEY", "api.groq.com"),
    ("xai-" + "a" * 30, None, "XAI_API_KEY", "api.x.ai"),
    ("AIza" + "a" * 30, None, "GEMINI_API_KEY", "googleapis.com"),
    ("sk-ant-" + "a" * 30, None, "ANTHROPIC_API_KEY", "api.anthropic.com"),
    ("sk-or-v1-" + "a" * 30, None, "OPENROUTER_API_KEY", "openrouter.ai"),
    ("sk-proj-" + "a" * 30, None, "OPENAI_API_KEY", "api.openai.com"),
    ("pplx-" + "a" * 30, None, "PERPLEXITY_API_KEY", "api.perplexity.ai"),
    ("a" * 32, "mistral", "MISTRAL_API_KEY", "api.mistral.ai"),
])
def test_any_provider_key_is_configured(tmp_path, monkeypatch, key, chosen, variable, url):
    for name in ("GROQ_API_KEY", "LLM_API_KEY", "LLM_PROVIDERS", variable):
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / ".env"
    asked = []
    app = create_app(lambda: ResilientBrain(None), start_oculus=False, env_file=env,
                     key_check=lambda provider, k: asked.append(provider.url) or ["modele-1"])
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.post("/api/cle", json={"cle": key, "fournisseur": chosen}).status_code == 200
    [provider] = load_settings(env).providers
    assert (provider.key_name, provider.api_key, provider.model) == (variable, key, "modele-1")
    assert url in provider.base_url and len(asked) == 1 and url in asked[0]


def test_models_are_picked_from_the_provider_list():
    gemini = find_provider("AIza" + "a" * 30)
    listed = ["models/gemini-2.0-flash", "models/gemini-3.8-flash", "models/text-embedding-004",
              "models/gemini-3.5-flash-lite", "models/imagen-4.0"]
    assert candidates(gemini, listed)[:2] == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    groq = find_provider("gsk_" + "a" * 30)
    assert candidates(groq, ["whisper-large-v3", "llama-3.3-70b-versatile", "openai/gpt-oss-120b"]) == [
        "openai/gpt-oss-120b", "llama-3.3-70b-versatile"]


def test_game_resumes_after_a_page_reload(web):
    client, clock, _ = web
    state = client.post("/api/partie").json()
    game = state["id"]
    assert client.get(f"/api/partie/{game}").json()["devise"] == state["devise"]
    state = client.post(f"/api/partie/{game}/pret").json()
    state = _send(client, clock, game, state, "")
    state = _send(client, clock, game, state, "bah mes clés")
    again = client.get(f"/api/partie/{game}").json()
    assert again["numero"] == state["numero"] and again["etape"] == "question"
    assert [h["qui"] for h in again["historique"]] == ["visitor", "detective", "visitor", "detective"]
    assert client.get("/api/partie/inconnue").status_code == 404
