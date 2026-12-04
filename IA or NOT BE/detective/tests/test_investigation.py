from datetime import datetime
import json

from backend.brain.turn import DetectiveTurn
from backend.game.investigation import (
    enforce,
    Lead,
    investigate,
    load_strategy,
    reveals_mechanics,
    select_trap,
)
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession


NOW = datetime(2026, 12, 3, 22, 10)


class _Brain:
    def __init__(self, line: str = "Alors ?") -> None:
        self.line = line
        self.contexts: list[dict] = []

    def generate_message(self, context: dict) -> str:
        self.contexts.append(context)
        return json.dumps({"replique": self.line, "detail_plante": "mug rouge"})


def _lead(key: str) -> Lead:
    return Lead(key, key, 2.0, "forte", "indice")


def test_selector_matches_the_lead() -> None:
    assert select_trap([_lead("texte_colle")], [], 1, True).trap == "t1_heure"
    assert select_trap([_lead("style_propre")], [], 1, True).trap == "contrainte_mots"
    assert select_trap([_lead("caricature")], [], 1, True).trap == "t1_heure"
    assert select_trap([_lead("rupture")], [], 1, True).trap == "memoire_rappel"
    assert select_trap([_lead("rupture")], [], 1, False).trap == "detail_visiteur"
    assert select_trap([], [], 1, True).trap == "t1_heure"


def test_selector_never_repeats_and_asks_two_anchored_traps() -> None:
    traps = load_strategy()["pieges"]
    for leads in ([], [_lead("style_propre")], [_lead("rupture")]):
        used: list[str] = []
        for answers in range(1, 8):
            used.append(select_trap(leads, used, answers, True).trap)
        assert len(used) == len(set(used))
        # Les quatre premières questions après l'étalon suffisent.
        assert sum(bool(traps[key].get("ancre")) for key in used[:4]) >= 2


def test_human_then_pasted_ai_raises_the_break_lead() -> None:
    brain = _Brain()
    game = GameOrchestrator(brain, clock=lambda: NOW)
    session = GameSession()
    game.start(session)
    game.answer(session, "euh des pates jsp", response_seconds=9.0)
    game.answer(session, "nan rien de fou", response_seconds=7.0)
    pasted = (
        "Voici une réponse détaillée concernant cette question.\n"
        "Il est important de prendre en compte plusieurs éléments essentiels.\n"
        "En conclusion, chaque situation mérite une analyse attentive et nuancée."
    )
    result = game.answer(session, pasted, response_seconds=4.0, raw_text=pasted, line_count=3)

    state = investigate(session.answers, game.last_live_signals)
    assert "rupture" in {lead.key for lead in state.leads}
    assert session.pending["trap_id"] in load_strategy()["pistes"][state.leads[0].key]["pieges"]
    assert result.notebook and result.notebook.startswith("Piste : ")
    assert brain.contexts[-1]["enquete"]["indice_declencheur"]


def test_off_target_or_revealing_lines_are_replaced() -> None:
    assert reveals_mechanics("Allez, un petit test de mémoire !")
    assert reveals_mechanics("Moi c'est le détective de la Nuit de l’Info.")
    assert not reveals_mechanics("Joli pavé. Il est quelle heure, là ?")
    game = GameOrchestrator(_Brain("Je teste ta mémoire : alors ?"), clock=lambda: NOW)
    session = GameSession()
    assert not reveals_mechanics(game.start(session))
    assert session.pending["piege"] == "etalon"
    result = game.answer(session, "bof", response_seconds=3.0)
    assert result.message.endswith(load_strategy()["pieges"]["t1_heure"]["secours"])


def test_verdict_tells_the_path() -> None:
    game = GameOrchestrator(_Brain(), clock=lambda: NOW)
    session = GameSession()
    game.start(session)
    game.answer(session, "des pates", response_seconds=4.0)
    game.answer(session, "il est 16h10", response_seconds=4.0)
    verdict = game.conclude(session)
    assert any("heure locale" in step and "6 h" in step for step in verdict.path)


def test_event_question_never_forbids_naming_the_event() -> None:
    brain = _Brain("Tu es là pour quelle occasion, sans citer le nom de l'événement ?")
    game = GameOrchestrator(brain, clock=lambda: NOW)
    session = GameSession()
    game.start(session)
    game.answer(session, "bof", response_seconds=3.0)
    result = game.answer(session, "nan", response_seconds=3.0)
    assert "sans citer" not in result.message


def test_memory_question_that_leaks_the_detail_is_replaced() -> None:
    choice = select_trap([_lead("rupture")], [], 1, True)
    leaked = DetectiveTurn(replique="Mon chapeau violet, tu t'en souviens ?")
    turn = enforce(leaked, choice, "chapeau violet")
    # Question précise sur le détail : « de quelle couleur était mon chapeau ? »
    assert "violet" not in turn.replique and turn.rappel_de == "violet"
    assert "quelle couleur" in turn.replique and "chapeau" in turn.replique
