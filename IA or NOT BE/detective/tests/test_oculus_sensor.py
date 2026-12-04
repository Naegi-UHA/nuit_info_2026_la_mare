"""Capteur Oculus, avec un faux modèle."""

import sys
import threading

import pytest

from backend.scoring.judge import judge
from backend.scoring.settings import load_weights
from backend.tools.base import Signal
from backend.tools.sensors import hf_detector
from backend.tools.sensors.hf_detector import (
    DetectorEngine,
    OculusSensor,
    WeightsMismatch,
    Worker,
    check_loading,
)


LONG = "Il est important de noter que cette question mérite une réponse claire."


@pytest.fixture(autouse=True)
def _enabled(monkeypatch):
    monkeypatch.setenv("OCULUS_ENABLED", "1")
    monkeypatch.setattr(hf_detector, "log_error", lambda *args: None)


def _ready(predict) -> DetectorEngine:
    engine = DetectorEngine(lambda: predict)
    engine.start()
    engine.wait(5)
    return engine


def test_abstains_while_loading_and_loads_only_once() -> None:
    release, calls = threading.Event(), []

    def slow():
        calls.append(1)
        release.wait(5)
        return lambda text: 0.9

    engine = DetectorEngine(slow)
    engine.start()
    engine.start()
    sensor = OculusSensor(engine)
    assert engine.status() == "chargement"
    assert sensor.analyze(LONG).abstain
    release.set()
    engine.wait(5)
    assert engine.status() == "actif"
    assert sensor.analyze(LONG).score == 0.9
    assert calls == [1]


def test_abstains_under_eight_words() -> None:
    sensor = OculusSensor(_ready(lambda text: 0.99))
    assert sensor.analyze("une part de pizza froide").abstain
    assert not sensor.analyze(LONG).abstain


@pytest.mark.parametrize("error", [ImportError("torch"), MemoryError(), OSError("fichier")])
def test_any_loading_error_leaves_the_sensor_inactive(error) -> None:
    def broken():
        raise error

    engine = DetectorEngine(broken)
    engine.start()
    engine.wait(5)
    assert engine.status().startswith("inactif (")
    assert OculusSensor(engine).analyze(LONG).abstain


def test_inference_error_disables_the_sensor() -> None:
    def failing(text):
        raise RuntimeError("not enough memory")

    engine = _ready(failing)
    assert OculusSensor(engine).analyze(LONG).abstain
    assert engine.state == "inactif"


def test_weight_mismatch_is_blocking() -> None:
    check_loading({"missing_keys": [], "unexpected_keys": []}, ["autre message"])
    with pytest.raises(WeightsMismatch):
        check_loading({"missing_keys": ["classifier.weight"]}, [])
    with pytest.raises(WeightsMismatch):
        check_loading({}, ["Some weights of the model checkpoint were not used"])


def test_oculus_stays_weak_however_many_answers() -> None:
    assert load_weights()["signaux"]["oculus"]["force"] == "faible"
    signal = Signal(name="oculus", score=1.0, confidence=0.5, evidence="P(IA)")
    one, eight = judge([signal]), judge([signal] * 8)
    assert len(eight.ai_clues) == 1
    assert eight.suspicion == pytest.approx(one.suspicion)
    assert eight.label == "HUMAIN"


def test_a_crashing_model_process_does_not_stop_the_game() -> None:
    crash = [sys.executable, "-c", "import os; os._exit(139)"]
    engine = DetectorEngine(lambda: Worker(crash))
    engine.start()
    engine.wait(30)
    assert "code 139" in engine.status()
    assert OculusSensor(engine).analyze(LONG).abstain


def test_worker_protocol_and_death_during_the_game() -> None:
    script = (
        "import sys; print('{\\\"ready\\\": true}', flush=True); "
        "sys.stdin.readline(); print('{\\\"p\\\": 0.7}', flush=True); sys.stdin.readline()"
    )
    engine = DetectorEngine(lambda: Worker([sys.executable, "-c", script]))
    engine.start()
    engine.wait(30)
    sensor = OculusSensor(engine)
    assert sensor.analyze(LONG).score == 0.7
    assert sensor.analyze(LONG).abstain
    assert engine.state == "inactif"
