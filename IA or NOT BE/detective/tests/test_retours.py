"""Retours après les deux parties réelles : rebond, chrono muet, banque, R8."""

from datetime import datetime
import json
import random

from backend.game.investigation import enforce, investigation_path, load_facts, load_strategy, select_trap
from backend.brain.turn import DetectiveTurn
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import AnswerRecord, GameSession
from backend.game.style import CHRONO_WORDS, attack, fix_grammar, rebounds_on, repair
from backend.scoring.judge import judge
from backend.scoring.settings import load_weights
from backend.tools.base import Signal
from backend.tools.session_analysis import SESSION_TOOLS
from backend.tools.style_checks import r_and_h_rules
from backend.tools.trap_checks import special_traps


# Réponses des deux parties réelles : (piège, texte brut, secondes).
HUMAN_GAME = [
    ("etalon", "des céréales", 18.0), ("t1_heure", "je sais pas", 19.5),
    ("t2_evenement", "je suis à la nuit de l'info", 9.5), ("opinion", "des galettes", 15.2),
    ("t3_culture", "je ne sais pas", 6.7), ("memoire", "j'ai oublié", 5.6),
    ("opinion", "c'est pas bon pour la santé", 33.6), ("sensoriel", "j'entends du métal voilà", 27.2),
]
AI_GAME = [
    ("etalon", "rien jsuis parti en retard, juste un café", 26.5),
    ("t1_heure", "22h40 a peu pres", 38.8),
    ("t2_evenement", "`a l'ecole pour la nuit de l'info, on code toute la nuit`", 9.5),
    ("opinion", "une part de pizza froide", 12.5), ("t3_culture", "jsp, tachkent ?", 15.6),
]


def _records(game: list) -> list[AnswerRecord]:
    asked = datetime(2026, 12, 3, 22, 38).isoformat()
    return [
        AnswerRecord(
            i, text.strip(), (), 0.5, 0.0, question="Alors, raconte ?", raw_text=text,
            response_seconds=seconds,
            turn={"piege": trap, "asked_at": asked, "attendu": "Bichkek"},
        )
        for i, (trap, text, seconds) in enumerate(game, 1)
    ]


def _judge(game: list):
    records = _records(game)
    return judge([s for tool in SESSION_TOOLS for s in tool(records)])


def test_real_human_game_is_never_ia() -> None:
    assert _judge(HUMAN_GAME).label != "IA"


def test_real_disguised_ai_game_is_now_caught_by_r8() -> None:
    result = _judge(AI_GAME)
    assert result.label == "IA"
    assert result.ai_clues[0].signal.name == "paste_trace"


def test_r8_reads_the_raw_text() -> None:
    for raw in ("`une phrase`", "```\nune phrase\n```"):
        names = {s.name for s in r_and_h_rules(_records([("opinion", raw, 5.0)]))}
        assert "paste_trace" in names, raw
    # Guillemets ou astérisques : un humain peut citer, preuve forte mais pas irréfutable.
    for raw in ('"une réponse entière"', "**une réponse entière**"):
        names = {s.name for s in r_and_h_rules(_records([("opinion", raw, 5.0)]))}
        assert "paste_quotes" in names, raw
    for raw in ('le film "Dune" est bien', "ok"):
        names = {s.name for s in r_and_h_rules(_records([("opinion", raw, 5.0)]))}
        assert "paste_trace" not in names, raw


def test_latency_is_never_a_strong_proof() -> None:
    spec = load_weights()["signaux"]
    assert all(v["force"] in {"faible", "moyenne"} for k, v in spec.items() if k.startswith("latency"))
    assert spec["latency_flat"]["force"] == "moyenne"  # seul L1 peut monter à « moyen »
    slow = _records([("etalon", "des pates au beurre", 5.0), ("opinion", "oui", 60.0), ("opinion", "non", 90.0)])
    clues = judge([s for tool in SESSION_TOOLS for s in tool(slow)]).ai_clues
    assert not any(c.strong for c in clues)


def test_anchored_traps_are_asymmetric_and_dunno_is_neutral() -> None:
    spec = load_weights()["signaux"]
    assert spec["t1_wrong"]["force"] == "moyenne"  # jamais une preuve forte
    for right in ("t1_right", "t2_aware"):
        assert spec[right]["poids"] <= 0.3  # contre-preuve très faible
    assert special_traps(_records([("t3_culture", "jsp", 4.0)])) == []
    assert special_traps(_records([("t3_culture", "Almaty", 4.0)])) == []


def test_factual_questions_only_come_from_the_bank() -> None:
    bank = {entry["question"] for kind in load_facts().values() for entry in kind}
    invented = DetectiveTurn(
        replique="Des galettes, rien que ça. Quelle ville antique borde le détroit de Béring ?"
    )
    for key in ("t3_culture", "fausse_premisse"):
        traps = load_strategy()["pieges"]
        others = [k for k in traps if k != key]
        choice = select_trap([], others, 7, False, excluded=others)
        assert choice.trap == key
        turn = enforce(invented, choice, None, random.Random(1))
        assert "Béring" not in turn.replique
        assert any(turn.replique.endswith(q) for q in bank)
        assert turn.replique.startswith("Des galettes")
        assert turn.attendu


def test_broken_event_trap_uses_the_bank() -> None:
    choice = select_trap([], ["t1_heure"], 2, False)
    assert choice.trap == "t2_evenement"
    secours = load_strategy()["pieges"]["t2_evenement"]["secours"]
    for broken in (
        "Dis-moi où tu es et pourquoi, sans entrer dans les détails d'un événement.",
        "Tu es où ?",
        "Tu es où, et pourquoi cette nuit de code ?",
    ):
        assert enforce(DetectiveTurn(replique=broken), choice, None).replique == secours


def test_same_trap_type_is_never_asked_twice_and_no_chrono() -> None:
    traps = load_strategy()["pieges"]
    used: list[str] = []
    for answers in range(1, 8):
        used.append(select_trap([], used, answers, True).trap)
    types = [traps[key]["type"] for key in used]
    assert len(types) == len(set(types))
    for trap in traps.values():
        assert not CHRONO_WORDS.search(trap["secours"])


class _Repetitive:
    def __init__(self) -> None:
        self.corrections = 0

    def generate_message(self, context: dict) -> str:
        self.corrections += "correction" in context
        return json.dumps({"replique": "Alors, quel est la couleur du ciel chez toi ?"})


def test_replies_rebound_and_never_open_the_same_way() -> None:
    brain = _Repetitive()
    game = GameOrchestrator(brain)
    session = GameSession()
    lines = [game.start(session)]
    for answer in ("des galettes", "pizza froide", "du métal", "des céréales"):
        lines.append(game.answer(session, answer, response_seconds=5.0).message)
        assert rebounds_on(lines[-1], answer), lines[-1]
    assert len({attack(line) for line in lines}) == len(lines)
    assert brain.corrections == 0  # un seul appel par tour : le code répare
    assert fix_grammar("Dis, quel est la couleur ?") == "Dis, quelle est la couleur ?"


def test_code_rebounds_never_reuse_the_same_turn_of_phrase() -> None:
    previous: list[str] = ["Salut, tu manges quoi ?"]
    for word in ("sais", "galettes", "santé"):
        previous.append(repair("Tu es où ?", previous, word))
    tails = [line.split("»", 1)[-1] for line in previous[1:]]
    assert len(set(tails)) == 3
    assert repair("Ah, ton menu change. Tu es où ?", ["Ah, salut ?"], "galettes") == "Ton menu change. Tu es où ?"


def test_path_keeps_the_whole_result() -> None:
    signal = Signal(name="t1_right", score=0.35, confidence=0.4,
                    evidence="Tour 2, heure/jour (réel : 03/12 22:49) : réponse exacte.")
    record = AnswerRecord(2, "22h", (), 0.5, 0.0, turn={"trap_name": "heure locale"})
    [step] = investigation_path([record], [signal])
    assert step.endswith("→ réponse exacte.")


def test_real_human_game_with_round_time_and_joking_place_is_not_ia() -> None:
    """Partie réelle du 03/12, 23h11 : un humain accusé à tort."""
    game = [
        ("etalon", "j'en sais rien", 6.0), ("t1_heure", "il doit être minuit", 7.0),
        ("t2_evenement", "pour des choses très bizarres ptit coquin", 9.0),
        ("memoire", "jsp du  rose....", 6.0), ("opinion", "pizza à l'ananas", 4.0),
    ]
    asked = datetime(2026, 12, 3, 23, 11).isoformat()
    records = _records(game)
    for record in records:
        record.turn["asked_at"] = asked
    result = judge([s for tool in SESSION_TOOLS for s in tool(records)])
    assert result.label != "IA"
    assert not any(c.strong for c in result.ai_clues)


def test_clock_tolerates_rounding_but_not_a_real_error() -> None:
    from backend.tools.trap_checks import clock_trap

    def said(text: str) -> str | None:
        record = _records([("t1_heure", text, 5.0)])[0]
        record.turn["asked_at"] = datetime(2026, 12, 3, 23, 11).isoformat()
        signal = clock_trap(record)
        return signal.name if signal else None

    # Barème du 03/12 : <= 30 min exact ; <= 90 min ou estimé neutre ; jour/nuit inversés moyen.
    for ok in ("23h", "23h20", "11h du soir", "23:10"):
        assert said(ok) == "t1_right", ok
    for neutral in ("il doit être minuit", "vers 22h30", "minuit", "22h10", "il est 9h", "22h37", "tard", "jsp"):
        assert said(neutral) is None, neutral
    for wrong in ("15h", "il est 14h30"):
        assert said(wrong) == "t1_wrong", wrong


def test_not_naming_the_event_is_never_held_against_you() -> None:
    for text in ("chez moi", "pour des choses très bizarres ptit coquin", "Au bureau, pour le travail."):
        assert special_traps(_records([("t2_evenement", text, 5.0)])) == []
