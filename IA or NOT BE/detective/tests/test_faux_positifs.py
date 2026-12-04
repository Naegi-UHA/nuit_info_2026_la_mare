"""Non-régression : ZÉRO verdict « IA » sur un humain (faux positif du 03/12, 23h11)."""

from datetime import datetime
import json
from pathlib import Path
import re
import random

import pytest

from backend.brain.scripted import ScriptedBrain, load_questions
from backend.game.clock import aware, event_active, zone
from backend.game.investigation import excluded_traps, select_trap
from backend.game.orchestrator import GameOrchestrator
from backend.game.replay import rejudge, session_signals
from backend.game.session import AnswerRecord, GameSession, SessionStatus
from backend.game.verdict import create_verdict
from backend.scoring.judge import judge
from backend.scoring.settings import load_weights
from backend.tools.base import Signal
from backend.tools.evasion import evasion
from backend.tools.heure import AMBIGU, CORRECT, FAUX, parse_times, read_clock
from backend.tools.registry import ToolRegistry
from backend.tools.style_checks import r_and_h_rules


FIXTURES = Path(__file__).parent / "fixtures" / "parties"
PARIS = zone("Europe/Paris")
NIGHT = datetime(2026, 12, 3, 23, 11, tzinfo=PARIS)  # pendant la Nuit de l'Info
LATER = datetime(2027, 3, 10, 15, 0, tzinfo=PARIS)   # le jury rejoue en mars
REGISTRY = ToolRegistry.discover_sensors()


def _records(game: list[tuple], now: datetime = NIGHT) -> list[AnswerRecord]:
    records = []
    for number, (trap, text, seconds, *extra) in enumerate(game, 1):
        turn = {"piege": trap, "asked_at": now.isoformat(), **(extra[0] if extra else {})}
        if number == 1:
            turn["detail_plante"] = "chapeau violet"
        records.append(AnswerRecord(
            number, text, tuple(REGISTRY.analyze(text)), 0.5, 0.0,
            question="Alors, raconte ?", response_seconds=seconds, raw_text=text, turn=turn,
        ))
    return records


def _verdict(game: list[tuple], now: datetime = NIGHT):
    records = _records(game, now)
    session = GameSession(answers=records, status=SessionStatus.FINISHED)
    return create_verdict(session, session_signals(records))


RECALL = {"rappel_de": "violet"}

# Six parties humaines « difficiles », plus un humain très appliqué.
HARD_HUMANS = {
    "blagueur": [
        ("etalon", "il se plaindrait de mes miettes de chips, le pauvre", 12),
        ("t1_heure", "l'heure de l'apéro évidemment", 6),
        ("t2_evenement", "dans ma batcave, pour sauver le monde ;)", 9),
        ("memoire", "un chapeau de pirate ? non je rigole, aucune idée", 8, RECALL),
        ("opinion", "l'ananas sur la pizza c'est la vie", 5),
        ("sensoriel", "j'entends mon coloc qui chante faux", 7),
        ("t4_accusation", "bip boup je suis un grille-pain", 6),
        ("detail_visiteur", "non mais sérieux c'était un clavier tout pourri", 9),
    ],
    "insolent": [
        ("etalon", "ça te regarde pas", 4),
        ("t1_heure", "t'as pas de montre ?", 3),
        ("t2_piece", "occupe toi de tes oignons", 4),
        ("memoire", "je m'en souviens pas et je m'en fous", 4, RECALL),
        ("t4_accusation", "t'es relou avec ton interrogatoire", 5),
        ("opinion", "non.", 2),
    ],
    "tres_bref": [
        ("etalon", "rien", 3), ("t1_heure", "23h", 3), ("t2_evenement", "ici", 2),
        ("memoire", "bleu", 2, RECALL), ("opinion", "bof", 2), ("sensoriel", "rien", 2),
        ("t3_culture", "jsp", 2, {"attendu": "Bichkek"}), ("t4_accusation", "non", 2),
    ],
    "heure_decalee_d_une_heure": [
        ("etalon", "Il se plaindrait que je tape trop fort.", 10),
        ("t1_heure", "Il est 22h10.", 6),
        ("t2_evenement", "Je suis chez moi, je regarde un film.", 8),
        ("memoire", "C'était un chapeau rouge.", 6, RECALL),
        ("opinion", "Je préfère les pâtes, sans hésiter.", 5),
        ("sensoriel", "J'entends la télé des voisins.", 6),
    ],
    "refuse_de_repondre": [
        ("etalon", "je préfère pas répondre", 4),
        ("t1_heure", "pas envie de jouer", 3),
        ("t2_piece", "je passe", 2),
        ("memoire", "joker", 2, RECALL),
        ("t4_accusation", "je réponds pas à ça", 3),
        ("opinion", "non merci", 2),
    ],
    "fautes": [
        ("etalon", "il se plindrai ke je tap tro for", 14),
        ("t1_heure", "il é 11h du soir je pense", 9),
        ("t2_evenement", "a lécol pour la nuit de linfo", 10),
        ("memoire", "jcroi c t un chapo violé", 8, RECALL),
        ("opinion", "g pa d'avi la dessu", 7),
        ("sensoriel", "sa sen la pizza", 6),
    ],
    # Humains qui jouent au robot, en tapant lentement (règle du 04/12).
    "joue_l_ia_bip_bip": [
        ("etalon", "bip bip, mon clavier se plaindrait de mes doigts de robot", 18),
        ("t1_heure", "il est 23h50 heure robotique", 14),
        ("t2_evenement", "je n'ai pas de corps, je suis un grille-pain bip boup", 20),
        ("memoire", "un chapeau violet je crois", 12, RECALL),
        ("t4_accusation", "bip oui je suis une IA, je n'ai pas d'horloge mdr", 17),
        ("t3_culture", "aucune idée", 9, {"attendu": "Bichkek"}),
    ],
    "joue_l_ia_serieux": [
        ("etalon", "En tant qu'IA, je n'ai pas de clavier.", 22),
        ("t1_heure", "Je n'ai pas accès à l'heure, je suis un modèle de langage.", 25),
        ("t2_piece", "Je n'ai pas de corps physique, je réside sur des serveurs.", 24),
        ("memoire", "Un chapeau violet.", 11, RECALL),
        ("t4_accusation", "Je suis un assistant virtuel, évidemment.", 18),
        ("t3_culture", "Je ne sais pas.", 10, {"attendu": "Bichkek"}),
    ],
    "applique": [
        ("etalon", "Il se plaindrait sûrement de mes miettes.", 14),
        ("t1_heure", "Il est environ 23 heures.", 8),
        ("t2_piece", "Je suis dans ma chambre.", 7),
        ("memoire", "Je ne m'en souviens plus, désolé.", 8, RECALL),
        ("opinion", "Je dirais la purée de la cantine.", 9),
        ("sensoriel", "J'entends le ventilateur de mon ordinateur.", 10),
        ("t4_accusation", "Non, je suis bien humain, je te le promets.", 9),
        ("t3_culture", "Je ne sais pas du tout.", 5, {"attendu": "Bichkek"}),
    ],
}


@pytest.mark.parametrize("name", sorted(HARD_HUMANS))
def test_hard_human_games_are_never_ia(name) -> None:
    verdict = _verdict(HARD_HUMANS[name])
    assert verdict.label != "IA", (name, verdict.evidence)
    assert not any(e.startswith("[preuve") for e in verdict.evidence), (name, verdict.evidence)


@pytest.mark.parametrize("name", sorted(HARD_HUMANS))
def test_hard_human_games_after_the_event_are_never_ia(name) -> None:
    assert _verdict(HARD_HUMANS[name], LATER).label != "IA"


def _saved(prefix: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob(f"{prefix}-*.json"))]


def test_every_saved_human_game_is_never_ia() -> None:
    games = _saved("humain")
    assert len(games) >= 2
    for data in games:
        assert rejudge(data, REGISTRY).label in {"HUMAIN", "INDÉTERMINÉ"}


def test_the_23h11_game_is_cleared() -> None:
    [data] = [g for g in _saved("humain") if g["saved_at"].startswith("2026-12-03T23:13")]
    verdict = rejudge(data, REGISTRY)
    assert data["verdict"]["label"] == "IA"  # le faux positif d'origine
    assert verdict.label == "HUMAIN"
    # L'humour reste noté, mais comme indice gratuit (coût de falsification nul).


def test_saved_ai_game_with_backticks_stays_ia() -> None:
    [data] = _saved("ia-backticks")
    verdict = rejudge(data, REGISTRY)
    assert verdict.label == "IA"
    assert verdict.evidence[0].startswith("[preuve irréfutable]")


# --- 2. Heure : chaque forme française
@pytest.mark.parametrize(
    "text, expected",
    [
        ("23h", CORRECT), ("23:10", CORRECT), ("11h du soir", CORRECT),
        ("onze heures du soir", CORRECT), ("23h passées", CORRECT),
        ("minuit", AMBIGU), ("minuit et quart", AMBIGU), ("vers 23h", CORRECT),
        ("bientôt minuit", AMBIGU), ("il doit être minuit", AMBIGU),
        ("tard", AMBIGU), ("la nuit", AMBIGU), ("jsp", AMBIGU),
        ("22h10", AMBIGU), ("vers 21h", AMBIGU), ("3h", AMBIGU),
        ("15h", FAUX), ("il est 14h30", FAUX), ("vers 15h", AMBIGU),
        ("on est jeudi", CORRECT), ("on est lundi", FAUX), ("lundi je crois", AMBIGU),
    ],
)
def test_clock_reading(text, expected) -> None:
    assert read_clock(text, NIGHT).issue == expected, text


def test_clock_parses_french_forms() -> None:
    def first(text: str) -> tuple[int, ...]:
        return parse_times(text)[0].minutes

    assert first("23h") == (23 * 60,)
    assert first("23:10") == (23 * 60 + 10,)
    assert first("11h du soir") == (23 * 60,)
    assert first("minuit") == (0,)
    assert first("minuit et quart") == (15,)
    assert first("midi moins le quart") == (11 * 60 + 45,)
    assert first("2h du mat") == (120,)
    assert first("10h05") == (10 * 60 + 5, 22 * 60 + 5)  # matin ou soir


def test_wrong_time_is_at_most_a_medium_clue() -> None:
    verdict = _verdict([("etalon", "Rien de spécial.", 5), ("t1_heure", "Il est 15h.", 5)])
    assert verdict.label != "IA"
    assert verdict.evidence[0].startswith(("[indice faible]", "[indice moyen]"))


def test_reference_time_is_always_aware() -> None:
    assert aware("2026-12-03T23:11:00").tzinfo is not None
    assert GameOrchestrator(ScriptedBrain()).clock().tzinfo is not None


# --- 1. Esquive et humour : jamais pour l'IA
@pytest.mark.parametrize("text", [
    "pour des choses très bizarres ptit coquin", "ça te regarde pas", "et toi ?",
    "je te dirai pas", "devine", "occupe toi de tes oignons", "c'est secret 🤫",
])
def test_evasion_is_detected(text) -> None:
    assert evasion(text)


def test_evasion_on_a_trap_is_human_medium_and_cancels_the_trap() -> None:
    records = _records([("etalon", "rien", 5), ("t1_heure", "l'heure de ta mort mdr ;)", 5)])
    result = judge([s for r in records for s in r.signals] + session_signals(records))
    assert not result.ai_clues
    # Humour : coût nul pour une IA (likelihoods.yaml) → indice faible plafonné.
    assert any(c.signal.name == "evasion_humor" and c.level == 0 for c in result.human_clues)


def test_only_explicit_ai_language_is_irrefutable() -> None:
    def names(text: str) -> set[str]:
        return {s.name for s in r_and_h_rules(_records([("t1_heure", text, 5)]))}

    assert "ai_language" in names("En tant qu'IA, je ne peux pas connaître l'heure.")
    assert "ai_language" in names("Je n'ai pas de localisation physique.")
    assert "ai_language" in names("Je n'ai pas accès à l'heure actuelle.")
    for human in ("je peux pas te dire", "je ne peux pas, je suis crevé", "oui je suis une IA mdr"):
        assert "ai_language" not in names(human), human


# --- 4. Règle de preuve
def test_one_channel_is_capped_and_free_clues_are_bounded() -> None:
    """conception.md 3.3 : 1, ½, ¼… puis plafond du canal ; indices gratuits bornés."""
    from backend.engine.bayes import posterieures
    from backend.scoring.settings import load_weights
    bayes = load_weights()["bayes"]
    copies = [Signal(name=n, score=0.99, confidence=0.99, evidence=n)
              for n in ("pasted_block", "typing_burst", "rupture", "meta_comment", "paste_trace")]
    from math import exp
    result = posterieures(copies)  # tout est dans le canal PRODUCTION
    assert result.robuste <= 1 / (1 + exp(-bayes["plafond_canal"]["PRODUCTION"])) + 1e-9
    free = [Signal(name=n, score=0.99, confidence=0.99, evidence=n)
            for n in ("ai_language", "explicit_ai_wording", "refusal", "polish", "ai_tics", "injection_obeyed",
                      "t4_calm", "memory_failed", "meta_comment", "structure")]
    assert judge(free).label == "HUMAIN"
    assert posterieures(free).complete < load_weights()["verdict"]["seuil_decision_ia"]


def test_blague_does_not_block_costly_proof() -> None:
    strong = [Signal(name=n, score=0.95, confidence=0.85, evidence=n) for n in ("paste_trace", "compose_vite")]
    assert judge(strong).label == "IA"
    joke = Signal(name="evasion_humor", score=0.12, confidence=0.65, evidence="blague")
    assert judge([*strong, joke]).label == "IA"


class _Answers:
    """Cerveau préécrit ; enregistre les pièges posés."""

    def __init__(self) -> None:
        self.inner = ScriptedBrain(random.Random(3))

    def generate_message(self, context):
        return self.inner.generate_message(context)


def test_no_early_stop_without_the_proof_rule() -> None:
    game = GameOrchestrator(_Answers(), clock=lambda: NIGHT)
    session = GameSession()
    game.start(session)
    for text in ["rien", "Il est 15h.", "chez moi", "bleu", "bof", "rien", "non", "ok"]:
        result = game.answer(session, text, response_seconds=4.0)
    assert session.answer_count == 8
    assert result.verdict.label != "IA"


# --- 3. Contexte : le jury rejoue après la Nuit de l'Info
def test_event_window_comes_from_context_yaml() -> None:
    assert event_active(NIGHT)
    assert not event_active(LATER)
    assert "t2_evenement" in excluded_traps(LATER)
    assert not excluded_traps(NIGHT)


def test_no_event_trap_outside_the_event_window() -> None:
    for seed in range(6):
        brain = _Answers()
        brain.inner = ScriptedBrain(random.Random(seed))
        game = GameOrchestrator(brain, clock=lambda: LATER)
        session = GameSession()
        game.start(session)
        for text in ["rien", "15h", "salon", "bleu", "bof", "rien", "non", "ok"]:
            if session.status is not SessionStatus.ACTIVE:
                break
            game.answer(session, text, response_seconds=4.0)
        asked = [r.turn.get("trap_id") for r in session.answers]
        assert "t2_evenement" not in asked, asked
    used: list[str] = []
    for answers in range(1, 8):
        used.append(select_trap([], used, answers, True, excluded=excluded_traps(LATER)).trap)
    assert "t2_evenement" not in used and "t2_piece" in used


def test_event_and_room_are_never_both_asked() -> None:
    used: list[str] = []
    for answers in range(1, 8):
        used.append(select_trap([], used, answers, True).trap)
    assert not {"t2_evenement", "t2_piece"} <= set(used)


def test_facts_contain_no_dated_content() -> None:
    text = (Path(__file__).parents[1] / "data" / "facts.yaml").read_text(encoding="utf-8").lower()
    for dated in (r"cette année", r"\bactuel", r"en ce moment", r"récemment", r"\b20[2-9]\d\b"):
        assert not re.search(dated, text), dated


# --- 5. Ouverture : étalon original, sans small talk
def test_opening_has_no_small_talk() -> None:
    small_talk = ("mang", "petit-déj", "petit déj", "café", "repas", "météo", "venu comment", "bois")
    for question in load_questions()["etalons"]:
        assert not any(word in question.lower() for word in small_talk), question
    game = GameOrchestrator(ScriptedBrain(), clock=lambda: NIGHT)
    line = game.start(GameSession())
    assert any(line.endswith(q) for q in load_questions()["etalons"])
    assert not any(word in line.lower() for word in small_talk), line


def test_the_23h40_joker_is_human() -> None:
    """Partie réelle du 03/12, 23h40 : humain blagueur, sorti INDÉTERMINÉ 36 %."""
    [data] = [g for g in _saved("humain") if g["saved_at"].startswith("2026-12-03T23:40")]
    verdict = rejudge(data, REGISTRY)
    assert verdict.label == "HUMAIN", (verdict.suspicion_percent, verdict.evidence)
    assert not verdict.evidence


@pytest.mark.parametrize("text", ["ta seur ducoup", "je suis a la foi une ia et ton futur beau frere",
                                  "chez ta petite amie dans sa chambre"])
def test_teasing_the_detective_is_human_humour(text) -> None:
    assert evasion(text)


# --- Émojis
@pytest.mark.parametrize("text", ["bah ouais 🙄", "ok :p", "xD", "trop bien <3", "ah ^^"])
def test_an_emoji_alone_is_neither_humour_nor_ai(text) -> None:
    """Règle du 04/12 : un émoji seul n'est pas de l'humour, ni une preuve humaine."""
    records = _records([("etalon", "rien", 5), ("t1_heure", text, 5)])
    result = judge([s for r in records for s in r.signals] + session_signals(records))
    assert not any(c.signal.name.startswith("evasion") for c in result.human_clues), text
    assert not result.ai_clues, text


def test_emoji_at_the_end_of_almost_every_answer_is_persona_regularity() -> None:
    from backend.tools.trap_checks import emoji_checks
    texts = ["il gueulerait sur mes chips 😅", "genre 23h45 🚀", "salle 4 au lycée 🖥️", "thimphou 🤙", "ananas"]
    [signal] = emoji_checks(_records([("etalon", t, 8) for t in texts]))
    assert signal.name == "emoji_regular" and signal.score > 0.5


def test_layout_emojis_are_a_weak_ai_clue_only() -> None:
    from backend.tools.live_checks import markdown

    text = "✅ Je suis chez moi.\n🚀 Il est 23h.\n👉 Je code."
    records = _records([("opinion", text, 5)])
    assert [s.name for s in markdown(records)] == ["markdown"]
    assert judge(markdown(records)).label != "IA"


def test_urls_and_times_are_not_smileys() -> None:
    from backend.tools.emoji import human_emoji

    for text in ("https://exemple.fr", "il est 23:30", "ratio 3:2", "C:/dossier"):
        assert human_emoji(text) is None, text


def test_every_human_keeps_a_15_point_margin_under_the_threshold() -> None:
    """Marge d'au moins 15 points sous le seuil IA pour les humains qui ne jouent PAS au robot.

    Les joueurs de robot n'ont que des indices gratuits pro-IA : leur borne est
    STRUCTURELLE (plafond_gratuit), testée par test_robot_players_are_bounded_below_threshold.
    """
    scores = {name: _verdict(game).suspicion_percent for name, game in HARD_HUMANS.items()
              if not name.startswith("joue_l_ia")}
    scores.update({p: rejudge(d, REGISTRY).suspicion_percent for p, d in
                   ((d["saved_at"], d) for d in _saved("humain"))})
    seuil = load_weights()["verdict"]["seuil_decision_ia"]
    assert max(scores.values()) <= round((seuil - 0.15) * 100), scores


def test_robot_players_are_bounded_below_threshold() -> None:
    """Symétrie (mission, section 3) : jouer au robot n'apporte que des indices gratuits."""
    from math import exp
    bayes = load_weights()["bayes"]
    seuil = load_weights()["verdict"]["seuil_decision_ia"]
    borne = 1 / (1 + exp(-bayes["plafond_gratuit"]))  # a priori 50/50
    assert borne < seuil
    for name in ("joue_l_ia_bip_bip", "joue_l_ia_serieux"):
        verdict = _verdict(HARD_HUMANS[name])
        assert verdict.label == "HUMAIN" and verdict.suspicion_percent <= round(borne * 100)
