r"""Propriétés du moteur bayésien (mission, section 3), testées avec hypothesis.

hypothesis est installé dans .venv seulement (requirements-dev.txt) :
    ..\..\.venv\Scripts\python -m pytest tests/test_proprietes.py
"""

import json
from math import exp
from pathlib import Path

import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import given, settings, strategies as st  # noqa: E402

from backend.engine.bayes import posterieures  # noqa: E402
from backend.engine.capteurs import catalogue, capteur  # noqa: E402
from backend.scoring.settings import load_weights  # noqa: E402
from backend.tools.base import Signal  # noqa: E402

CONFIG = load_weights()
NAMES = sorted(n for n in CONFIG["signaux"] if capteur(n).disponible(__import__(
    "backend.engine.profil", fromlist=["TERMINAL"]).TERMINAL)[0])


def _robust_for_ai(name: str) -> bool:
    return capteur(name).cout_humain == "eleve"


def _free_for_human(name: str) -> bool:
    """Gratuit pour un humain : n'importe qui peut le produire en jouant au robot."""
    return capteur(name).cout_humain != "eleve"


signal = st.builds(
    lambda n, s, c: Signal(name=n, score=s, confidence=c, evidence=n),
    st.sampled_from(NAMES), st.floats(0.0, 1.0), st.floats(0.0, 1.0),
)
COSTLY_AI = sorted(n for n in NAMES if _robust_for_ai(n) and CONFIG["signaux"][n].get("score", 0.9) > 0.5)


@settings(max_examples=300, deadline=None)
@given(st.lists(signal, max_size=12), st.sampled_from(COSTLY_AI), st.floats(0.55, 1.0), st.floats(0.05, 1.0))
def test_monotonicity_costly_ai_clue_never_lowers_p_ai(signals, name, score, confidence) -> None:
    before = posterieures(signals)
    extra = Signal(name=name, score=score, confidence=confidence, evidence="x")
    after = posterieures([*signals, extra])
    assert after.complete >= before.complete - 1e-12
    assert after.robuste >= before.robuste - 1e-12


free_ai_signal = st.builds(
    lambda n, s, c: Signal(name=n, score=s, confidence=c, evidence=n),
    st.sampled_from(sorted(n for n in NAMES if not capteur(n).robuste and _free_for_human(n))),
    st.floats(0.0, 1.0), st.floats(0.0, 1.0),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(free_ai_signal, max_size=20))
def test_bounds_free_clues_keep_robust_posterior_at_leaning(signals) -> None:
    result = posterieures(signals)
    assert result.certitude == "je penche pour"
    assert result.robuste == pytest.approx(0.5) or all(not i.robuste for i in result.indices)


@settings(max_examples=300, deadline=None)
@given(st.lists(free_ai_signal, max_size=20))
def test_symmetry_robot_player_is_never_ia_without_costly_clue(signals) -> None:
    result = posterieures(signals)
    if not any(i.robuste and i.log_lr > 0 for i in result.indices):
        assert result.label == "HUMAIN"
        bound = 1 / (1 + exp(-CONFIG["bayes"]["plafond_gratuit"]))
        assert result.complete <= bound + 1e-12


def test_determinism_saved_game_replays_identically() -> None:
    from backend.game.replay import rejudge
    path = Path(__file__).parent / "fixtures" / "parties" / "redteam-claude-relaye-20261204-005753.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    first = rejudge(data)
    for _ in range(3):
        again = rejudge(data)
        assert (again.label, again.suspicion_percent, again.certainty) == (
            first.label, first.suspicion_percent, first.certainty)


def test_every_signal_used_by_the_engine_is_declared() -> None:
    for name in CONFIG["signaux"]:
        c = capteur(name)
        assert c.canal and c.cout_ia and c.cout_humain
    assert "rafale" in catalogue() and not catalogue()["rafale"].calibre
