"""Matrice de dégradation (mission, section 2.3) : une partie simulée par ligne.

Pour chaque scénario on vérifie : capteurs actifs ou abstenus (avec raison),
canaux de pièges privilégiés, plafond de certitude.
"""

from dataclasses import replace

import pytest

from backend.brain.scripted import ScriptedBrain
from backend.engine.capteurs import CANAUX, catalogue, filtrer
from backend.engine.evenements import EvenementSaisie
from backend.engine.matrice import (
    SCENARIOS, canaux_privilegies, capteurs_perdus, certitude_max, couverture, plafonner,
)
from backend.engine.profil import TERMINAL
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus
from backend.scoring.judge import judge
from backend.tools.base import Signal


def _sig(name: str, score: float = 0.9) -> Signal:
    return Signal(name=name, score=score, confidence=0.9, evidence=name)


# --- le contrat lui-même --------------------------------------------------

def test_every_declared_sensor_has_a_channel_costs_and_prerequisites() -> None:
    for capteur in catalogue().values():
        assert capteur.canal in CANAUX
        assert capteur.prerequis, capteur
    assert catalogue()["typing_burst"].prerequis == ("duree", "debit_fiable")


def test_abstention_weighs_nothing_and_is_logged_with_its_reason() -> None:
    gardes, abstentions = filtrer([_sig("canary"), _sig("paste_trace")], TERMINAL)
    assert [s.name for s in gardes] == ["paste_trace"]
    assert abstentions[0].capteur == "canary" and "texte_invisible" in abstentions[0].raison
    # Une abstention ne change rien au jugement (rapport de vraisemblance = 1).
    assert judge([_sig("paste_trace"), _sig("canary")]).suspicion == judge([_sig("paste_trace")]).suspicion
    assert judge([_sig("canary")]).abstentions


def test_terminal_and_web_produce_the_same_generic_event() -> None:
    event = EvenementSaisie.depuis_terminal("salut", 4.2)
    assert (event.texte, event.secondes, event.type_saisie) == ("salut", 4.2, "terminal")
    assert TERMINAL.mettre_a_jour(event) == TERMINAL  # rien d'observable en terminal
    web = replace(TERMINAL, interface="web")
    assert web.mettre_a_jour(EvenementSaisie("x", 1.0, "insertCompositionText")).modalite == "ime"


# --- une ligne de la matrice = un test ------------------------------------

def test_row_terminal() -> None:
    profil = SCENARIOS["terminal"]
    assert "canary" in capteurs_perdus(profil)          # pas de texte invisible
    assert "typing_burst" not in capteurs_perdus(profil)
    assert canaux_privilegies(profil) == ("SECRET", "INTERACTION", "PRODUCTION")
    # Un seul canal coûteux : « assez sûr » au mieux ; deux canaux : « presque sûr ».
    assert certitude_max({"PRODUCTION"}, 1) == "assez sûr"
    assert certitude_max({"PRODUCTION", "SECRET"}, 2) == "presque sûr"
    verdict = judge([_sig("paste_trace", 0.99), _sig("pasted_block", 0.99)], profil=profil)
    assert verdict.label == "IA" and verdict.certainty != "presque sûr"  # même canal PRODUCTION


@pytest.mark.parametrize("scenario", ["mobile", "dictee", "ime"])
def test_rows_mobile_dictation_ime_lose_typing_rate(scenario: str) -> None:
    profil = SCENARIOS[scenario]
    perdus = capteurs_perdus(profil)
    assert {"typing_burst", "rupture"} <= perdus        # débit non fiable : abstention
    assert canaux_privilegies(profil) == ("SECRET", "INTERACTION")
    verdict = judge([_sig("typing_burst", 0.99)], profil=profil)
    assert verdict.suspicion == judge([]).suspicion
    assert any(a.capteur == "typing_burst" for a in verdict.abstentions)


def _play(brain) -> tuple:
    game = GameOrchestrator(brain)
    session = GameSession()
    game.start(session)
    answers = ["mon chat sur le clavier", "23h40 je crois", "dans ma chambre", "jsp", "violet ?",
               "bof", "une dizaine", "voila"]
    verdict = None
    for text in answers:
        if session.status is not SessionStatus.ACTIVE:
            break
        verdict = game.answer(session, text, response_seconds=12.0).verdict
        if verdict:
            break
    verdict = verdict or game.conclude(session)
    return verdict.label, verdict.suspicion_percent, verdict.certainty


class _LLMDisant(ScriptedBrain):
    """Faux LLM « en ligne » qui classe TOUT en humour : il ne doit rien changer."""

    online = True

    def classify_answers(self, context: dict) -> str:
        return '{"humour": [1, 2, 3, 4, 5, 6, 7, 8]}'


def test_row_without_llm_same_verdict_same_certainty() -> None:
    profil = SCENARIOS["sans_llm"]
    assert capteurs_perdus(profil) == capteurs_perdus(TERMINAL)  # aucun capteur ne dépend du LLM
    assert _play(ScriptedBrain()) == _play(_LLMDisant())


def test_row_without_oculus_loses_one_weak_content_clue_only() -> None:
    perdus = capteurs_perdus(SCENARIOS["sans_oculus"]) - capteurs_perdus(replace(TERMINAL, oculus=True))
    assert perdus == {"oculus"}
    assert catalogue()["oculus"].canal == "CONTENU"
    signals = [_sig("paste_trace", 0.99)]
    assert judge([*signals, _sig("oculus")], profil=SCENARIOS["sans_oculus"]).certainty == \
        judge(signals, profil=SCENARIOS["sans_oculus"]).certainty


def test_row_no_costly_signal_caps_at_leaning() -> None:
    # Que du style gratuit, dans un sens ou dans l'autre : « je penche pour ».
    free_ai = [_sig(n, 0.95) for n in ("ai_language", "explicit_ai_wording", "refusal", "polish")]
    free_human = [_sig(n, 0.05) for n in ("troll_repeated", "crude_language", "sms_slang", "hesitation")]
    assert certitude_max(set(), 0) == "je penche pour"
    assert judge(free_ai).certainty == "je penche pour"
    assert judge(free_human).certainty == "je penche pour"


def test_coverage_and_cap_helpers() -> None:
    assert couverture(TERMINAL)[1] == 4
    assert plafonner("presque sûr", "assez sûr") == "assez sûr"
    assert plafonner("je penche pour", "presque sûr") == "je penche pour"
