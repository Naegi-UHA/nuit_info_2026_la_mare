from pathlib import Path
from types import SimpleNamespace
from typing import cast

import httpx
import pytest
from openai import APIStatusError, APITimeoutError, OpenAI

from backend import cli
from backend.brain.preflight import Preflight
from backend.brain import openai_compat
from backend.brain.openai_compat import (
    AllModelsFailedError,
    OpenAICompatBrain,
)
from backend.config import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    MissingAPIKeyError,
    Settings,
    load_settings,
)
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus
from backend.game.session_store import load_saved_session, save_session
from backend.scoring.aggregator import SignalAggregator
from backend.tools.base import Signal
from backend.tools.registry import ToolRegistry


def cli_preflight() -> Preflight:
    return Preflight(True, "test")


class StaticBrain:
    def __init__(self) -> None:
        self.contexts: list[dict[str, object]] = []

    def generate_message(self, context: dict[str, object]) -> str:
        self.contexts.append(context)
        return "Le détective prend des notes. Que ferais-tu ensuite ?"


class FixedSensor:
    name = "fixed"

    def __init__(self, signal: Signal) -> None:
        self.signal = signal

    def analyze(self, text: str) -> Signal:
        return self.signal


class NamedSensor(FixedSensor):
    def __init__(self, signal: Signal) -> None:
        super().__init__(signal)
        self.name = signal.name


class FakeCompletions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = iter(outcomes)
        self.models: list[str] = []

    def create(self, *, model: str, messages: object, **options: object) -> object:
        self.models.append(model)
        outcome = next(self.outcomes)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes: list[object]) -> None:
        self.chat = SimpleNamespace(
            completions=FakeCompletions(outcomes)
        )


def _settings() -> Settings:
    return Settings(
        base_url="https://example.invalid/v1",
        api_key="test-key",
        model="gemini-primary",
    )


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _api_error(status: int) -> APIStatusError:
    request = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    response = httpx.Response(status, request=request)
    return APIStatusError(
        f"HTTP {status}",
        response=response,
        body=None,
    )


def test_aggregator_ignores_abstentions_and_uses_weights() -> None:
    aggregator = SignalAggregator({"one": 1.0, "two": 3.0})
    result = aggregator.aggregate(
        [
            Signal(
                name="one",
                score=0.8,
                confidence=0.9,
                evidence="Indice A",
            ),
            Signal(
                name="two",
                score=0.2,
                confidence=0.3,
                evidence="Indice B",
            ),
            Signal(
                name="ignored",
                score=1.0,
                confidence=1.0,
                evidence="Abstention",
                abstain=True,
            ),
        ]
    )
    assert result.suspicion == pytest.approx(0.35)
    assert result.confidence == pytest.approx(0.45)


def test_aggregator_returns_neutral_score_when_every_sensor_abstains() -> None:
    result = SignalAggregator().aggregate(
        [
            Signal(
                name="keyboard",
                score=0.5,
                confidence=0.0,
                evidence="Unavailable",
                abstain=True,
            )
        ]
    )
    assert result.suspicion == 0.5
    assert result.confidence == 0.0


def test_sensor_registry_discovers_terminal_safe_sensors() -> None:
    signals = ToolRegistry.discover_sensors().analyze("Une réponse ordinaire.")

    by_name = {signal.name: signal for signal in signals}
    assert {
        "key_rhythm",
        "key_dwell",
        "paste",
        "canary",
        "screen_question",
        "oculus",
    }.issubset(by_name)
    assert all(signal.abstain for signal in signals)


def test_settings_use_environment_values_and_expected_defaults(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_BASE_URL=https://example.invalid/v1\n"
        "LLM_API_KEY=dotenv-key\n"
        "LLM_MODEL=dotenv-model\n",
        encoding="utf-8",
    )

    settings = load_settings(
        env_file=env_file,
        environ={"LLM_API_KEY": "environment-key"},
    )

    assert settings.base_url == "https://example.invalid/v1"
    assert settings.api_key == "dotenv-key"
    assert settings.model == "dotenv-model"
    defaults = load_settings(env_file=tmp_path / "missing.env", environ={})
    assert defaults.base_url == DEFAULT_BASE_URL
    assert defaults.model == DEFAULT_MODEL


def test_game_finishes_after_five_answers_when_proven() -> None:
    # Preuve de PRODUCTION (trace de collage) : R4 seul ne prouve plus rien.
    signal = Signal(
        name="paste_trace",
        score=0.9,
        confidence=0.9,
        evidence="Indice déterminant",
    )
    game = GameOrchestrator(
        StaticBrain(),
        tools=ToolRegistry([NamedSensor(signal)]),
    )
    session = GameSession()
    game.start(session)
    assert session.answer_count == 0

    for turn in range(5):
        result = game.answer(session, f"Réponse {turn + 1}")

    assert session.answer_count == 5
    assert session.status is SessionStatus.FINISHED
    assert result.verdict is not None
    assert result.verdict.label == "IA"
    assert result.verdict.suspicion_percent >= 65


def test_game_runs_to_eight_answers_when_signals_abstain() -> None:
    sensor = FixedSensor(
        Signal(
            name="fixed",
            score=0.5,
            confidence=0.0,
            evidence="Indisponible",
            abstain=True,
        )
    )
    game = GameOrchestrator(StaticBrain(), tools=ToolRegistry([sensor]))
    session = GameSession()
    game.start(session)

    for turn in range(8):
        result = game.answer(session, f"Réponse {turn + 1}")
        if turn < 7:
            assert result.verdict is None

    assert session.answer_count == 8
    assert result.verdict is not None
    assert result.verdict.label == "HUMAIN"
    assert result.verdict.suspicion_percent == 50


def test_quit_abandons_session_without_counting_an_answer() -> None:
    game = GameOrchestrator(StaticBrain(), tools=ToolRegistry([]))
    session = GameSession()

    game.quit(session)

    assert session.status is SessionStatus.ABANDONED
    assert session.answer_count == 0


def test_missing_api_key_is_reported_before_client_creation() -> None:
    with pytest.raises(MissingAPIKeyError, match="LLM_API_KEY"):
        OpenAICompatBrain(
            Settings(
                base_url="https://api.groq.com/openai/v1",
                api_key=None,
                model="openai/gpt-oss-120b",
            )
        )


def test_openai_compatible_brain_retries_503_then_returns_success(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient([_api_error(503), _response("Question suivante ?")])
    delays: list[float] = []
    monkeypatch.setattr(openai_compat.time, "sleep", delays.append)

    brain = OpenAICompatBrain(
        _settings(),
        client=cast(OpenAI, client),
        fallback_models=(),
    )

    assert brain.generate_message({"phase": "opening"}) == "Question suivante ?"
    assert client.chat.completions.models == ["gemini-primary", "gemini-primary"]
    assert delays == [1]
    assert capsys.readouterr().out == ""


def test_openai_compatible_brain_retries_timeout_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    request = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    client = FakeClient(
        [APITimeoutError(request=request), _response("Question suivante ?")]
    )
    delays: list[float] = []
    monkeypatch.setattr(openai_compat.time, "sleep", delays.append)
    brain = OpenAICompatBrain(
        _settings(),
        client=cast(OpenAI, client),
        fallback_models=(),
        debug=True,
    )

    assert brain.generate_message({"phase": "opening"}) == "Question suivante ?"
    assert client.chat.completions.models == ["gemini-primary"] * 2
    assert delays == [1]
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.count(openai_compat.WAITING_MESSAGE) == 2
    assert "APITimeoutError" in output.err
    assert "test-key" not in output.out + output.err


def test_providers_are_ordered_and_those_without_key_are_ignored(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'LLM_PROVIDERS="https://a.invalid/v1|first|MISSING_KEY;'
        'https://b.invalid/v1|second|PRESENT_KEY"\n',
        encoding="utf-8",
    )
    settings = load_settings(env_file=env_file, environ={"PRESENT_KEY": "secret"})

    assert [p.model for p in settings.providers] == ["first", "second"]
    assert "secret" not in repr(settings)
    brain = OpenAICompatBrain(settings, client=cast(OpenAI, FakeClient([])))
    assert brain._models == ("second",)


def test_worst_case_wait_stays_under_45_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [0.0]
    calls: list[str] = []

    def create(*, model: str, timeout: float, **options: object) -> object:
        calls.append(model)
        now[0] += timeout
        raise APITimeoutError(request=httpx.Request("POST", "https://example.invalid"))

    def sleep(seconds: float) -> None:
        now[0] += seconds

    monkeypatch.setattr(openai_compat.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(openai_compat.time, "sleep", sleep)
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    brain = OpenAICompatBrain(
        _settings(), client=cast(OpenAI, client), fallback_models=("b", "c")
    )

    with pytest.raises(AllModelsFailedError):
        brain.generate_message({"phase": "opening"})
    assert now[0] < 45
    assert {"gemini-primary", "b", "c"} == set(calls)
    assert all(calls.count(model) <= 2 for model in calls)


def test_openai_compatible_brain_skips_404_model() -> None:
    client = FakeClient([_api_error(404), _response("Question de secours ?")])
    brain = OpenAICompatBrain(
        _settings(),
        client=cast(OpenAI, client),
        fallback_models=("gemini-backup",),
    )

    assert brain.generate_message({"phase": "opening"}) == "Question de secours ?"
    assert client.chat.completions.models == ["gemini-primary", "gemini-backup"]


def test_fallback_models_are_loaded_from_environment_or_dotenv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LLM_FALLBACK_MODELS", raising=False)
    monkeypatch.setattr(
        openai_compat,
        "dotenv_values",
        lambda path: {
            "LLM_FALLBACK_MODELS": "gemini-backup-a, gemini-backup-b"
        },
    )
    brain = OpenAICompatBrain(
        _settings(),
        client=cast(OpenAI, FakeClient([_response("Réponse ?")])),
    )

    assert brain._models == (
        "gemini-primary",
        "gemini-backup-a",
        "gemini-backup-b",
    )


def test_openai_compatible_brain_reports_all_models_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeClient([_api_error(503), _api_error(503)])
    delays: list[float] = []
    monkeypatch.setattr(openai_compat.time, "sleep", delays.append)
    brain = OpenAICompatBrain(
        _settings(),
        client=cast(OpenAI, client),
        fallback_models=(),
    )

    with pytest.raises(AllModelsFailedError, match="gemini-primary"):
        brain.generate_message({"phase": "opening"})
    assert client.chat.completions.models == ["gemini-primary"] * 2
    assert delays == [1]


def test_api_failure_does_not_count_answer_or_alter_saved_state() -> None:
    class FailingBrain:
        def generate_message(self, context: dict[str, object]) -> str:
            raise AllModelsFailedError("Tous les modèles ont échoué.")

    session = GameSession()
    game = GameOrchestrator(FailingBrain(), tools=ToolRegistry([]))

    with pytest.raises(AllModelsFailedError):
        game.answer(session, "Cette réponse ne doit pas compter.")

    assert session.answer_count == 0
    assert session.signals == []


def test_saved_session_can_be_loaded_for_resume(tmp_path: Path) -> None:
    session = GameSession()
    session.record_answer("Réponse conservée", [], suspicion=0.6, confidence=0.5)
    state_path = tmp_path / "session.json"

    save_session(session, state_path)
    resumed = load_saved_session(state_path)

    assert resumed is not None
    assert resumed.answer_count == 1
    assert resumed.answers[0].text == "Réponse conservée"
    assert resumed.suspicion == pytest.approx(0.6)


def test_cli_opens_with_detective_before_prompting_the_visitor(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    brain = StaticBrain()
    game = GameOrchestrator(brain, tools=ToolRegistry([]))
    monkeypatch.setattr(cli, "load_settings", lambda: _settings())
    monkeypatch.setattr(cli, "OpenAICompatBrain", lambda settings, **options: brain)
    monkeypatch.setattr(cli, "check_quota", lambda *args: cli_preflight())
    monkeypatch.setattr(cli, "GameOrchestrator", lambda configured_brain: game)
    monkeypatch.setattr(cli, "load_saved_session", lambda: None)
    monkeypatch.setattr(cli, "clear_saved_session", lambda: None)

    def quit_after_opening(prompt: str) -> str:
        assert "Détective :" in capsys.readouterr().out
        assert "Entrée pour commencer" not in prompt
        return "/quit"

    monkeypatch.setattr("builtins.input", quit_after_opening)

    assert cli.main() == 0
    # Ouverture tirée de la banque : aucun appel LLM (quota de la démo).
    assert brain.contexts == []
