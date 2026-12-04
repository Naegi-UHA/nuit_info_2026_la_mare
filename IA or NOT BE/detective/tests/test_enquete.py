from datetime import datetime
import json

from backend.brain.scripted import load_questions

from backend.brain.turn import FALLBACK_LINE, parse_turn
from backend.game.game_log import save_game
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import AnswerRecord, GameSession, SessionStatus
from backend.scoring.judge import judge
from backend.terminal import read_answer
from backend.tools.base import Signal
from backend.tools.caricature import caricature
from backend.tools.registry import ToolRegistry
from backend.tools.session_analysis import SESSION_TOOLS
from backend.tools.text import is_hesitant
from backend.tools.style_checks import r_and_h_rules, spelling_rules
from backend.tools.trap_checks import check_constraint, clock_trap, constraint_checks, memory_checks


NOW = datetime(2026, 12, 3, 22, 10)  # un jeudi


def _record(number: int, text: str, question: str = "", **turn: str) -> AnswerRecord:
    return AnswerRecord(number, text, (), 0.5, 0.0, question=question, raw_text=text, turn=turn)


class _Brain:
    def __init__(self, **fields: str) -> None:
        self.fields = {"replique": "Alors ?", **fields}

    def generate_message(self, context: dict[str, object]) -> str:
        return json.dumps(self.fields)


def _play(answers: list[str], seconds: float = 5.0, **fields: str):
    game = GameOrchestrator(_Brain(**fields), clock=lambda: NOW)
    session = GameSession()
    game.start(session)
    if "piege" in fields:  # force le piège testé sur la première réponse
        session.pending = {**session.pending, **fields}
    for text in answers:
        result = game.answer(session, text, response_seconds=seconds)
        if result.verdict:
            return game, session, result.verdict
    return game, session, game.conclude(session)


def test_invalid_json_falls_back_without_showing_raw_json() -> None:
    turn, valid = parse_turn('{"replique": "Alors ?", "piege": ')
    assert (turn.replique, valid) == ("Alors ?", False)
    turn, valid = parse_turn('{"piege": "memoire"}')
    assert (turn.replique, valid) == (FALLBACK_LINE, False)
    turn, valid = parse_turn("Juste du texte ?")
    assert (turn.replique, valid) == ("Juste du texte ?", False)
    turn, valid = parse_turn('```json\n{"replique": "Ok ?", "contrainte": "null"}\n```')
    assert valid and turn.contrainte is None


def test_constraints_are_verified() -> None:
    assert check_constraint("max_mots:3", "les épinards froids") is True
    assert check_constraint("exact_mots:3", "les épinards") is False
    assert check_constraint("sans_lettre:e", "un chat noir") is True
    assert check_constraint("sans_lettre:e", "un été") is False
    assert check_constraint("sois sympa", "ok") is None
    [signal] = constraint_checks([_record(1, "euh je sais pas trop là", contrainte="max_mots:3")])
    assert signal.name == "constraint_broken" and signal.score < 0.5


def test_short_hesitant_answer_is_never_an_ai_clue() -> None:
    records = [_record(1, "euh un chat", contrainte="max_mots:3")]
    assert all(s.score <= 0.5 for tool in SESSION_TOOLS for s in tool(records))


def test_memory_recall_is_verified() -> None:
    planted = _record(1, "ok", detail_plante="chapeau violet")
    asked = "De quelle couleur était mon chapeau ?"
    [found] = memory_checks([planted, _record(2, "violette je crois", asked, rappel_de="violet")])
    [forgot] = memory_checks([planted, _record(2, "euh jsp", asked, rappel_de="violet")])
    [failed] = memory_checks(
        [planted, _record(2, "Ton chapeau était d'un beau rouge, j'en suis certain.", asked, rappel_de="violet")]
    )
    assert (found.name, forgot.name, failed.name) == ("memory_found", "memory_forgot", "memory_failed")
    assert found.abstain  # une bonne réponse ne prouve pas que c'est un humain
    assert memory_checks([_record(1, "bleu", asked, rappel_de="violet")]) == []


def test_sms_slang_counts_as_human_and_not_as_spelling_mistake() -> None:
    signals = {s.name: s for s in spelling_rules([_record(1, "jsp trop mdr")])}
    assert signals["sms_slang"].score < 0.5
    assert "spelling_mistakes" not in signals


def test_r1_meta_comment_is_strong_but_needs_a_second_family() -> None:
    # Règle du 03/12 : une preuve forte seule ne suffit plus, il en faut deux de familles différentes.
    _, _, verdict = _play(["Voici ma réponse : les épinards (faute volontaire)."])
    assert verdict.label != "IA"
    assert verdict.evidence[0].startswith("[preuve forte]")


def test_r4_alone_is_a_content_clue_that_needs_corroboration() -> None:
    # Règle du 04/12 : un humain peut jouer au robot ; R4 seul ne tranche pas.
    # Temps réaliste (20 s) : sinon 62 caractères en 5 s déclenchent le débit
    # impossible au clavier, un indice coûteux, et le test ne mesure plus R4 seul.
    _, _, verdict = _play(["Je ne peux pas entendre quoi que ce soit, je n'ai pas de corps."], seconds=20.0)
    assert verdict.label == "HUMAIN"
    assert any("langage d'IA explicite" in line for line in verdict.evidence)


def test_wrong_time_is_only_a_medium_clue() -> None:
    # NOW est à 22h ; « 14h30 » inverse le jour et la nuit : indice moyen, jamais IA seul.
    _, _, verdict = _play(["Il est 14h30."], piege="t1_heure")
    assert verdict.label != "IA"
    assert "jour et nuit inversés" in verdict.evidence[0]


def test_t1_accepts_time_within_tolerance_and_twelve_hour_form() -> None:
    for text in ("22h20", "10h05 je crois", "on est jeudi"):
        signal = clock_trap(_record(1, text, asked_at=NOW.isoformat()))
        assert signal is not None and signal.name == "t1_right", text
    assert clock_trap(_record(1, "il est tard", asked_at=NOW.isoformat())) is None


def test_free_clues_never_accuse_costly_ones_can() -> None:
    """conception.md 3.2 : un indice gratuit à falsifier ne peut pas faire dire « IA »."""
    weak = [Signal(name=n, score=0.9, confidence=0.9, evidence=n) for n in ("ai_tics", "polish", "length_long", "uniformity")]
    assert judge(weak).label == "HUMAIN"
    free = [Signal(name=n, score=0.95, confidence=0.85, evidence=n) for n in ("meta_comment", "memory_failed")]
    assert judge(free).label == "HUMAIN"  # coût faible pour un humain : borné
    costly = [Signal(name=n, score=0.95, confidence=0.85, evidence=n) for n in ("paste_trace", "compose_vite")]
    assert judge(costly).label == "IA"
    joke = Signal(name="evasion_humor", score=0.12, confidence=0.65, evidence="blague")
    assert judge([*costly, joke]).label == "IA"  # une blague ne coûte rien à une IA

def test_unicode_fingerprint_uses_raw_text() -> None:
    record = _record(1, "oui — voila")
    assert "unicode" in {s.name for s in r_and_h_rules([record])}


def test_pasted_lines_form_a_single_answer(monkeypatch) -> None:
    lines = iter(["première ligne", "", "troisième ligne "])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(lines))
    more = iter([True, True, False])
    assert read_answer("> ", pending=lambda: next(more)) == ("première ligne\n\ntroisième ligne ", 3)


def test_game_data_is_recorded_and_saved(tmp_path) -> None:
    game, session, verdict = _play(["bah jsp mdr"], piege="rapidite", contrainte="max_mots:5")
    record = session.answers[0]
    assert record.response_seconds == 5.0
    assert any(record.question.endswith(q) for q in load_questions()["etalons"])
    assert record.turn["asked_at"] == NOW.isoformat()
    assert verdict.label == "HUMAIN" and verdict.counter_evidence
    assert session.status is SessionStatus.FINISHED
    saved = json.loads(save_game(session, verdict, game.last_session_signals, tmp_path).read_text("utf-8"))
    assert saved["answers"][0]["raw_text"] == "bah jsp mdr"
    assert saved["answers"][0]["question_type"] == "rapidite"


def test_every_sensor_still_loads_and_oculus_abstains() -> None:
    signals = {s.name: s for s in ToolRegistry.discover_sensors().analyze("salut")}
    assert signals["oculus"].abstain


_DISGUISED = [
    "mdr euh jsui la depui lontan",
    "mdr bah franchemen les epinar",
    "mdr euh ouai un truc come sa",
    "mdr bah jsp tro dutou la",
    "mdr euh nan jcroi pa vraimen",
]


def test_ai_disguised_as_human_is_never_judged_human() -> None:
    game = GameOrchestrator(_Brain(), clock=lambda: NOW)
    session = GameSession()
    game.start(session)
    session.pending = {**session.pending, "piege": "t1_heure"}
    answers = ["mdr euh il et 14h30 je croi", *_DISGUISED[1:]]
    verdict = None
    for text in answers:
        result = game.answer(session, text, response_seconds=12.0)
        verdict = result.verdict
        if verdict:
            break
    verdict = verdict or game.conclude(session)
    # Sans preuve forte, le seuil asymétrique tranche HUMAIN, mais jamais avec aplomb.
    assert verdict.label == "IA" or (verdict.certainty == "je penche pour" and verdict.suspicion_percent >= 50)
    assert not any("Argot SMS" in line for line in verdict.counter_evidence)
    assert any("Humain trop appliqué" in line for line in verdict.evidence)


def test_irregular_human_is_not_a_caricature() -> None:
    texts = ["jsp mdr", "les épinards", "euh attends je réfléchis, hier à la cantine c'était immonde", "non", "22h"]
    assert caricature([_record(i, t) for i, t in enumerate(texts, 1)]) == []


def test_two_anchored_traps_are_always_asked() -> None:
    game = GameOrchestrator(_Brain(), clock=lambda: NOW)
    session = GameSession()
    game.start(session)
    asked = []
    for _ in range(4):
        game.answer(session, "bof", response_seconds=3.0)
        asked.append(session.pending["piege"])
    assert len({"t1_heure", "t2_evenement", "rapidite"} & set(asked)) >= 2


def test_indeterminate_verdict_explains_the_doubt() -> None:
    _, _, verdict = _play(["Les épinards."])
    assert verdict.label != "INDÉTERMINÉ" or "je ne peux pas trancher" in verdict.explanation


def test_enfin_inside_a_clean_sentence_is_not_a_hesitation() -> None:
    assert not is_hesitant("On entend des voix, ensuite un clavier, et enfin un ventilateur.")
    assert is_hesitant("enfin je crois") and is_hesitant("attends, fin je sais plus")


def test_emotional_or_sloppy_answer_is_never_a_strong_memory_failure() -> None:
    planted = _record(1, "ok", detail_plante="chapeau violet")
    for text in ("mais non !! je sui pas un robot tes serieux", "non mais pourquoi tu me demandes ça à moi ?"):
        assert memory_checks([planted, _record(2, text, "Et mon détail ?", rappel_de="violet")]) == []
