"""Étape 3 : étalon de recopie, rafale, latence de relais."""

import pytest

from backend.engine.minijeux import banque, debit_recopie, rafale, signaux, tirer_devise, tirer_rafale
from backend.game.session import AnswerRecord, GameSession
from backend.game.session_store import load_saved_session, save_session
from backend.scoring.judge import judge
from backend.tools.game_checks import independent_latency

PHRASE = "Un bon plan tient sur une serviette en papier un peu tachée."


def _etalon(secondes=15.0, reponse=PHRASE, lignes=1):
    return {"phrase": PHRASE, "reponse": reponse, "secondes": secondes, "lignes": lignes}


def _rafale(t2, t3):
    return [{"question": "x", "reponse": "chou", "secondes": t, "lignes": 1} for t in (9.0, t2, t3)]


def _records(pairs):
    return [AnswerRecord(i, "a" * n, (), 0.5, 0.0, response_seconds=t) for i, (n, t) in enumerate(pairs, 1)]


def test_banks_are_large_and_drawn_secretly() -> None:
    assert len(set(banque()["devises"])) >= 50
    assert tirer_devise() in banque()["devises"]
    assert len(set(tirer_rafale())) == 3
    assert len({tirer_devise() for _ in range(40)}) > 5


@pytest.mark.parametrize("etalon", [None, _etalon(secondes=None), _etalon(reponse="rien à voir"),
                                    _etalon(secondes=1.0), _etalon(lignes=2), _etalon(secondes=150.0)])
def test_failed_skipped_or_pasted_calibration_abstains(etalon) -> None:
    assert debit_recopie(etalon)[0] is None
    assert signaux({"etalon": etalon, "rafale": _rafale(9, 9)}, _records([(80, 5.0)] * 3)) == []


def test_composing_faster_than_own_copying_is_measured_but_does_not_vote() -> None:
    """Mesure seulement tant qu'aucune partie humaine rapide n'a validé le capteur."""
    from backend.engine.capteurs import capteur
    from backend.engine.profil import TERMINAL
    mini = {"etalon": _etalon(15.0)}  # environ 4 car./s
    found = signaux(mini, _records([(90, 9.0), (80, 8.0), (10, 8.0)]))
    assert [s.name for s in found] == ["compose_vite"]
    assert not capteur("compose_vite").disponible(TERMINAL)[0]
    assert judge(found).label == "HUMAIN" and judge(found).suspicion == judge([]).suspicion


@pytest.mark.parametrize("secondes", [100.0, 3.0])  # 0,6 car./s (interrompu) ; 20 car./s (collé)
def test_calibration_outside_1_to_15_chars_per_second_abstains(secondes) -> None:
    debit, raison = debit_recopie(_etalon(secondes))
    assert debit is None and "hors plage" in raison


def test_relay_time_is_independent_of_length_humans_are_not() -> None:
    relayed = [(11, 10.4), (97, 9.3), (40, 8.4), (60, 12.2), (20, 9.8), (75, 10.1), (30, 9.4), (15, 9.9)]
    human = [(11, 6.0), (97, 31.0), (40, 18.0), (60, 17.0), (20, 9.0), (75, 40.0), (30, 12.0), (15, 14.0)]
    constant_short = [(5, 9.0), (6, 9.2), (7, 9.1), (6, 8.9), (5, 9.0), (7, 9.1)]
    assert [s.name for s in independent_latency(_records(relayed))] == ["latency_flat"]
    assert independent_latency(_records(human)) == []
    assert independent_latency(_records(constant_short)) == []


def test_minigames_survive_resume(tmp_path) -> None:
    session = GameSession(minijeux={"etalon": _etalon()})
    path = tmp_path / "etat.json"
    save_session(session, path)
    assert load_saved_session(path).minijeux == session.minijeux


def test_burst_is_measured_but_never_votes_until_calibrated() -> None:
    from backend.engine.capteurs import capteur
    from backend.engine.minijeux import mesures_rafale
    mini = {"etalon": _etalon(15.0), "rafale": _rafale(9.1, 9.8)}
    assert rafale(mini) == []
    mesure = mesures_rafale(mini)
    assert mesure["temps"] == [9.0, 9.1, 9.8] and len(mesure["equivalents"]) == 2
    assert not capteur("rafale").calibre and "non calibré" in capteur("rafale").disponible(__import__("backend.engine.profil", fromlist=["TERMINAL"]).TERMINAL)[1]


def test_production_sensors_declare_both_costs_channel_and_prerequisites() -> None:
    from backend.engine.capteurs import capteur
    for nom in ("latency_flat", "compose_vite", "rafale"):
        c = capteur(nom)
        assert c.canal == "PRODUCTION" and c.cout_ia == "eleve" and c.cout_humain == "eleve"
        assert "duree" in c.prerequis or nom == "latency_flat"
    assert "etalon" in capteur("compose_vite").prerequis
