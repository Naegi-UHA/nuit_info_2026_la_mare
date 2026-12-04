"""Quota, bascule et zéro plantage : sans réseau, avec un faux client."""

import json
from types import SimpleNamespace

import httpx
from openai import APIStatusError

from backend import cli
from backend.brain.openai_compat import OpenAICompatBrain
from backend.brain.preflight import UsageCounter, check_quota
from backend.brain.resilient import ResilientBrain
from backend.brain.scripted import load_questions
from backend.config import Provider, Settings
from backend.game.error_log import log_error
from backend.game.investigation import intact, load_strategy, reveals_mechanics
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus
from backend.tools.registry import ToolRegistry


def _error(status: int) -> APIStatusError:
    request = httpx.Request("POST", "https://example.invalid/v1")
    return APIStatusError(f"HTTP {status}", response=httpx.Response(status, request=request), body=None)


def _reply(text: str) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


class _Client:
    """Répond `ok` fois, puis lève `error` à chaque appel."""

    def __init__(self, ok: int, error: Exception, headers: dict | None = None) -> None:
        self.calls = 0
        self.ok, self.error, self.headers = ok, error, headers
        completions = SimpleNamespace(
            create=self._create,
            with_raw_response=SimpleNamespace(create=self._raw),
        )
        self.chat = SimpleNamespace(completions=completions)

    def _create(self, **options: object) -> object:
        self.calls += 1
        if self.calls <= self.ok:
            return _reply(json.dumps({"replique": "Il est quelle heure ?"}))
        raise self.error

    def _raw(self, **options: object) -> object:
        assert options["max_tokens"] == 1
        if self.headers is None:
            raise self.error
        return SimpleNamespace(headers=self.headers)


def _settings(**extra: object) -> Settings:
    groq = Provider("https://api.groq.com/openai/v1", "m", "GROQ_API_KEY", "test-key")
    return Settings("https://example.invalid/v1", "test-key", "m", providers=(groq,), **extra)


def _brain(client: _Client, logs: list | None = None) -> ResilientBrain:
    primary = OpenAICompatBrain(_settings(), client=client)
    return ResilientBrain(primary, log=lambda *entry: logs.append(entry) if logs is not None else None)


def _full_game(brain: ResilientBrain, tools: ToolRegistry | None = None):
    game = GameOrchestrator(brain) if tools is None else GameOrchestrator(brain, tools=tools)
    session = GameSession()
    assert game.start(session)
    while session.status is SessionStatus.ACTIVE:
        result = game.answer(session, "bof jsp", response_seconds=3.0)
        assert result.verdict or result.message
    assert result.verdict is not None
    return session, result.verdict


def test_insufficient_quota_plays_the_whole_game_from_the_notebook(tmp_path) -> None:
    client = _Client(0, _error(500), headers={"x-ratelimit-remaining-requests": "3"})
    check = check_quota(_settings(), UsageCounter(tmp_path / "u.json"), lambda *a: client)
    assert not check.use_api and check.quota_exhausted
    brain = ResilientBrain(
        OpenAICompatBrain(_settings(), client=client),
        online=check.use_api, quota_exhausted=check.quota_exhausted,
    )
    session, verdict = _full_game(brain)
    assert client.calls == 0
    assert verdict.label and verdict.conclusion


def test_preflight_reads_header_local_counter_and_failures(tmp_path) -> None:
    usage = UsageCounter(tmp_path / "u.json")
    plenty = _Client(0, _error(500), headers={"x-ratelimit-remaining-requests": "900"})
    assert check_quota(_settings(), usage, lambda *a: plenty).use_api
    unreadable = _Client(0, _error(500), headers={})
    assert check_quota(_settings(), usage, lambda *a: unreadable).use_api
    limited = check_quota(_settings(daily_request_limit=5), usage, lambda *a: unreadable)
    assert not limited.use_api and "compteur local" in limited.reason
    denied = check_quota(_settings(), usage, lambda *a: _Client(0, _error(401)))
    assert not denied.use_api and "HTTP 401" in denied.reason


def test_api_failing_on_turn_three_switches_without_losing_anything(monkeypatch) -> None:
    monkeypatch.setattr("backend.brain.openai_compat.time.sleep", lambda s: None)
    client = _Client(3, _error(500))
    brain = _brain(client)
    session, verdict = _full_game(brain)
    assert not brain.online
    assert session.answer_count >= 5
    assert client.calls == 3 + 2 + 1  # deux échecs, puis seul le verdict retente
    assert [r.number for r in session.answers] == list(range(1, session.answer_count + 1))
    assert len({r.turn.get("trap_id") for r in session.answers[1:]}) == session.answer_count - 1


def test_429_trips_the_breaker_immediately() -> None:
    client = _Client(1, _error(429))
    brain = _brain(client)
    _full_game(brain)
    assert not brain.online and brain.quota_exhausted
    assert client.calls == 2


def test_turn_budget_is_enforced() -> None:
    from threading import Event

    never = Event()
    stuck = SimpleNamespace(generate_message=lambda context: never.wait(5))
    brain = ResilientBrain(stuck, turn_budget=0.05, log=lambda *a: None)
    assert json.loads(brain.generate_message({"phase": "opening"}))["replique"]
    never.set()


def test_exploding_tool_does_not_crash_the_game(monkeypatch) -> None:
    logs: list = []
    monkeypatch.setattr("backend.game.orchestrator.log_error", lambda *a: logs.append(a))

    class Boom:
        name = "boom"

        def analyze(self, text: str):
            raise ZeroDivisionError("boum")

    def broken_tool(records):
        raise RuntimeError("outil cassé")

    game = GameOrchestrator(ResilientBrain(None), tools=ToolRegistry([Boom()]), session_tools=[broken_tool])
    session = GameSession()
    game.start(session)
    while session.status is SessionStatus.ACTIVE:
        result = game.answer(session, "bof")
    assert result.verdict is not None and logs


def _drive_cli(monkeypatch, capsys, answers: list, game_factory=None) -> str:
    replies = iter(answers)

    def fake_input(prompt: str = "") -> str:
        value = next(replies)
        if isinstance(value, BaseException):
            raise value
        return value

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr("backend.terminal.has_pending_input", lambda: False)
    monkeypatch.setattr(cli, "_build_brain", lambda debug: ResilientBrain(None))
    monkeypatch.setattr(cli, "load_saved_session", lambda: None)
    monkeypatch.setattr(cli, "clear_saved_session", lambda: None)
    monkeypatch.setattr(cli, "save_game", lambda *a: "partie.json")
    monkeypatch.setattr(cli, "log_error", lambda *a: None)
    if game_factory:
        monkeypatch.setattr(cli, "GameOrchestrator", game_factory)
    assert cli.main() == 0
    return capsys.readouterr().out


def test_ctrl_c_on_turn_two_gives_a_partial_verdict(monkeypatch, capsys) -> None:
    out = _drive_cli(monkeypatch, capsys, ["", "ma devise", "des pâtes", KeyboardInterrupt()])
    assert "Mode enquêteur : carnet de questions" in out
    assert "Interrogatoire interrompu." in out and "--- VERDICT ---" in out


def test_unexpected_exception_in_a_turn_keeps_the_game_going(monkeypatch, capsys) -> None:
    class Fragile(GameOrchestrator):
        def answer(self, *args, **kwargs):
            raise KeyError("inattendu")

    out = _drive_cli(monkeypatch, capsys, ["", "ma devise", "des pâtes", "/quit"], Fragile)
    assert out.count("Détective :") == 3 and "--- VERDICT ---" in out  # devise, ouverture, relance
    assert "inattendu" not in out


def test_every_scripted_line_fits_its_trap() -> None:
    book, traps = load_questions(), load_strategy()["pieges"]
    assert {k for k, t in traps.items() if "banque" not in t} == set(book["pieges"])
    for key, lines in book["pieges"].items():
        assert 3 <= len(lines) <= 5
        for entry in lines:
            line = entry["question"] if isinstance(entry, dict) else entry
            assert not reveals_mechanics(line), line
            assert intact(line, traps[key]), (key, line)
    for start in book["ouvertures"]:
        assert not reveals_mechanics(start["replique"])
    for pique_list in book["piques"].values():
        assert not any(reveals_mechanics(p) for p in pique_list)


def test_error_log_never_contains_a_key(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_API_KEY", "secret-value-123456")
    path = tmp_path / "errors.log"
    log_error("test", RuntimeError("secret-value-123456 gsk_abcdefgh12345"), path)
    text = path.read_text(encoding="utf-8")
    assert "secret-value" not in text and "gsk_abc" not in text
