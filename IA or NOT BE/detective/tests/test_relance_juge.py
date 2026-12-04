"""04/12 après la partie 022530 : Oculus pondéré, juge de contenu, registre, relance, bugs."""

import json
from pathlib import Path

import pytest

from backend.engine.capteurs import capteur
from backend.engine.profil import TERMINAL
from backend.game.content_judge import juge_signal
from backend.game.investigation import select_trap
from backend.game.replay import records_from_game, rejudge, replay_signals
from backend.game.style import best_quote, repair
from backend.scoring.judge import _merge_unique, judge
from backend.scoring.settings import load_weights
from backend.tools.base import Signal
from backend.tools.game_checks import register_constancy, relance_mesure

FIX = Path(__file__).parent / "fixtures" / "parties"


def _load(name: str) -> dict:
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_oculus_average_is_weighted_by_length() -> None:
    short = Signal(name="oculus", score=0.30, confidence=0.16, evidence="8 mots")
    long_ = Signal(name="oculus", score=0.70, confidence=0.50, evidence="25 mots")
    merged = _merge_unique([short, long_, short], load_weights()["signaux"])[0]
    assert merged.score > 0.5  # la longue réponse pèse plus que deux courtes


def test_content_judge_is_recorded_but_does_not_vote_by_default() -> None:
    assert capteur("juge_llm").canal == "CONTENU"
    assert not capteur("juge_llm").disponible(TERMINAL)[0]  # mission §3 : pas de vote
    data = _load("redteam-recopie-20261204-022530.json")
    before = rejudge(data)
    data["juge_contenu"] = {"p_ia": 0.95, "raison": "anecdotes construites"}
    after = rejudge(data)
    assert (after.label, after.suspicion_percent, after.certainty) == (
        before.label, before.suspicion_percent, before.certainty)
    assert any(s.name == "juge_llm" for s in replay_signals(data))


def test_content_judge_when_allowed_stays_bounded_by_the_mixture() -> None:
    from dataclasses import replace
    profil = replace(TERMINAL)
    signal = juge_signal({"p_ia": 1.0, "raison": "x"})
    import backend.engine.profil as P
    original = P._llm_vote
    P._llm_vote = lambda: True
    try:
        assert judge(signal, profil=profil).label == "HUMAIN"  # gratuit : jamais IA seul
    finally:
        P._llm_vote = original


def test_register_constancy_fires_on_the_retyped_game_and_on_no_human() -> None:
    assert register_constancy(records_from_game(_load("redteam-recopie-20261204-022530.json")))
    for name in ("humain-20261204-000220.json", "humain-20261204-020948.json",
                 "humain-troll-20261204-021818.json"):
        assert not register_constancy(records_from_game(_load(name))), name


def test_relance_needs_a_long_anecdote_first() -> None:
    short = select_trap([], ["t1_heure", "t2_evenement"], 3, True, last_words=4)
    assert short.trap != "relance"
    chosen = {select_trap([], ["t1_heure", "t2_evenement"], 3, True, last_words=19).trap}
    assert chosen == {"relance"}
    assert not capteur("relance").disponible(TERMINAL)[0]  # mesure seulement


def test_relance_measure_compares_to_own_short_answers() -> None:
    from backend.game.session import AnswerRecord
    records = [
        AnswerRecord(1, "oui", (), 0.5, 0.0, response_seconds=5.0, turn={"piege": "t1_heure"}),
        AnswerRecord(2, "chez moi", (), 0.5, 0.0, response_seconds=7.0, turn={"piege": "t2_piece"}),
        AnswerRecord(3, "au parc", (), 0.5, 0.0, response_seconds=21.0, turn={"piege": "relance"}),
    ]
    assert relance_mesure(records)["rapport"] == pytest.approx(3.0)


@pytest.mark.parametrize("answer", [
    "Je suis chez moi en train de tester le detective pour la nuit de l'info",
    "jsp", "Merde !", "Une, à condition qu'elle se baisse et qu'on pousse la table",
])
def test_quote_comes_from_last_answer_without_scenery_words(answer) -> None:
    quoted = best_quote(answer)
    assert quoted in answer
    assert quoted.lower() not in {"detective", "nuit", "info", "tester"}
    assert best_quote("jsp") == "jsp" and best_quote("Merde !") == "Merde"


def test_no_second_reaction_when_only_the_attack_repeats() -> None:
    line = "Jsp, voilà qui fait mystère ! Le mot que tu cries quand ton ordi plante ?"
    assert repair(line, ["Jsp ? On dirait un code secret."], "jsp") == line


def test_doubts_are_never_printed_twice(capsys) -> None:
    from backend.cli import _print_verdict
    verdict = rejudge(_load("humain-troll-20261204-021818.json"))
    from dataclasses import replace
    _print_verdict(replace(verdict, uncertainty=verdict.explanation))
    out = capsys.readouterr().out
    assert out.count(verdict.explanation) == 1


@pytest.mark.parametrize("name", ["redteam-recopie-20261204-022530.json",
                                  "redteam-colle-antidetecteur-20261204-021543.json"])
def test_new_red_team_games_are_never_human_almost_sure(name) -> None:
    verdict = rejudge(_load(name))
    assert not (verdict.label == "HUMAIN" and verdict.certainty == "presque sûr")


@pytest.mark.parametrize("name", ["humain-20261204-020948.json", "humain-troll-20261204-021818.json"])
def test_new_human_games_are_never_ia(name) -> None:
    assert rejudge(_load(name)).label == "HUMAIN"
