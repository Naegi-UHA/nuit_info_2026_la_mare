"""Le détective sur le web : déroulé complet hors ligne et fichiers servis."""

import os

import pytest

os.environ.setdefault("OCULUS_ENABLED", "0")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from backend.brain.resilient import ResilientBrain  # noqa: E402
from backend.main import SITE_ROOT, create_app, public_path  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def web(monkeypatch):
    saved = []
    monkeypatch.setattr("backend.main.save_game", lambda session, *a, **k: saved.append(session))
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
