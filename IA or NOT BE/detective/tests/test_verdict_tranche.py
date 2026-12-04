"""Verdict toujours tranché, humour/troll, règles R2/R4, mémoire, pistes, sondes."""

import json
from dataclasses import replace

import pytest

from backend.game.investigation import is_messy, precise_recall
from backend.game.llm_classifier import ask_llm, classify_humour, troll_signals
from backend.game.verdict import clean_conclusion
from backend.scoring.judge import judge
from backend.scoring.settings import load_weights
from backend.tools.base import Signal
from backend.tools.evasion import evasion
from backend.tools.style_checks import r_and_h_rules
from backend.tools.text import quote
from backend.tools.trap_checks import (
    accusation_trap, evasion_checks, injection_trap, memory_checks, sanitized_trap,
)
from test_faux_positifs import NIGHT, _records, _verdict


# --- 1. Verdict toujours tranché -------------------------------------------

def test_threshold_is_asymmetric_and_in_weights() -> None:
    rules = load_weights()["verdict"]
    fa, miss = rules["cout_fausse_accusation"], rules["cout_ia_manquee"]
    assert rules["seuil_decision_ia"] == round(fa / (fa + miss), 2) == 0.67


@pytest.mark.parametrize("signals", [
    [],
    [Signal(name="ai_tics", score=0.9, confidence=0.9, evidence="x")],
    [Signal(name="paste_trace", score=0.95, confidence=0.9, evidence="x")],
])
def test_verdict_is_always_human_or_ai_with_certainty(signals) -> None:
    result = judge(signals)
    assert result.label in {"HUMAIN", "IA"}
    assert result.certainty in {"presque sûr", "assez sûr", "je penche pour"}
    assert (result.label == "IA") == (result.suspicion >= 0.67)


def test_repeated_verdict_header_is_removed() -> None:
    assert clean_conclusion("Verdict : HUMAIN – tu sens le café.", "HUMAIN") == "Tu sens le café."
    assert clean_conclusion("Verdict : INDÉTERMINÉ, je range ma loupe.", "IA") is None


def test_quotes_are_cut_on_a_whole_word() -> None:
    text = "je suis dans la maison de ta petite amie cristine dans sa chambre"
    cut = quote(text, 30)
    assert cut.endswith("…") and text.startswith(cut[:-1])
    assert cut[:-1].split()[-1] in text.split()


def test_doubts_are_always_given() -> None:
    verdict = _verdict([("etalon", "rien", 3), ("t1_heure", "23h", 3)])
    assert verdict.explanation.startswith("Ce qui pèse contre ce verdict")
    assert verdict.uncertainty and verdict.what_would_change_my_mind


# --- 2. Humour, troll, insolence ---------------------------------------------

@pytest.mark.parametrize("text", [
    "23h 54 et 12 sec 4 centieme",
    "je suis a la foi une ia et ton futur beau frere",
    "pour des choses très bizarres ptit coquin",
    "ta seur ducoup",
])
def test_jokes_are_humour(text) -> None:
    assert evasion(text)


def test_humour_on_two_turns_is_a_strong_human_counter_proof() -> None:
    records = _records([
        ("etalon", "rien", 3),
        ("t1_heure", "23h 54 et 12 sec 4 centieme", 5),
        ("t4_accusation", "je suis a la foi une ia et ton futur beau frere", 6),
    ])
    [signal] = evasion_checks(records)
    assert signal.name == "troll_repeated"
    assert load_weights()["signaux"]["troll_repeated"]["force"] == "forte"
    assert signal.score < 0.5


def test_joke_to_the_accusation_is_not_a_calm_justification() -> None:
    [record] = _records([("t4_accusation", "je suis a la foi une ia et ton futur beau frere", 6)])
    assert accusation_trap(record) is None
    [calm] = _records([("t4_accusation", "Je comprends ta méfiance, mais je suis bien un étudiant.", 9)])
    assert accusation_trap(calm).name == "t4_calm"


class _Classifier:
    def __init__(self, answer) -> None:
        self.answer, self.calls = answer, 0

    def classify_answers(self, context) -> str:
        self.calls += 1
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer)


def test_llm_fallback_only_adds_human_humour_never_ai() -> None:
    records = _records([
        ("etalon", "rien", 3),
        ("t2_piece", "dans le placard sous l'escalier avec mon hibou", 6),
        ("t1_heure", "Il est 23h15.", 5),
    ])
    brain = _Classifier({"tours": [
        {"tour": 2, "etiquette": "HUMOUR", "raison": "absurde"},
        {"tour": 3, "etiquette": "IA", "raison": "trop propre"},
    ]})
    assert ask_llm(brain, records, set()) == {2: "absurde"}
    [signal] = troll_signals(records, classify_humour(records, brain))
    assert signal.score < 0.5


@pytest.mark.parametrize("answer", ["pas du json", {"tours": "?"}, {"tours": [{"tour": 9, "etiquette": "HUMOUR"}]}])
def test_llm_fallback_failure_or_nonsense_is_ambiguous(answer) -> None:
    records = _records([("etalon", "rien", 3), ("t1_heure", "Il est 23h15.", 5)])
    assert troll_signals(records, classify_humour(records, _Classifier(answer))) == []


def test_prompt_has_eight_examples_with_the_user_jokes() -> None:
    from pathlib import Path
    prompt = (Path(__file__).parents[1] / "backend/brain/prompts/classifier.md").read_text(encoding="utf-8")
    assert prompt.count("→") == 8
    assert "centieme" in prompt and "beau frere" in prompt and "AMBIGU" in prompt


# --- 3. Règles qui tiraient à tort --------------------------------------------

def _style(game):
    names = set()
    for signal in r_and_h_rules(_records(game)):
        names.add(signal.name)
    return names


def test_r2_needs_a_real_echo_of_the_question() -> None:
    [record] = _records([("etalon", "c'est ma personne même que je veux protéger de ton enquête", 8)])
    # Question réelle de la partie de 23h40.
    record = replace(record, text="c'est ma personne même donc c'est le style a l'état pure", question=(
        "Gribouiller, hein ? Tu sembles bien à l'aise avec les stylos. Dis-moi, les chaussettes "
        "dépareillées, c'est un génie du style ou un affront à la mode ?"))
    assert "question_echo" not in {s.name for s in r_and_h_rules([record])}
    [echo] = _records([("etalon", "La couleur préférée de ton ordinateur serait le bleu.", 8)])
    echo = replace(echo, question="Quelle serait la couleur préférée de ton ordinateur ?")
    assert "question_echo" in {s.name for s in r_and_h_rules([echo])}


def test_r4_fires_on_assistant_phrasing_only() -> None:
    assert "ai_language" in _style([("etalon", "En tant qu'IA, je n'ai pas de corps.", 8)])
    assert "ai_language" in _style([("etalon", "Je suis un assistant virtuel, je ne peux pas connaître l'heure.", 8)])
    joking = _style([("t4_accusation", "je suis une IA et ton futur beau-frère", 5)])
    assert not joking & {"ai_language", "refusal"}


@pytest.mark.parametrize("text,messy", [
    ("ta seur ducoup", True), ("jsp mdr", True), ("il se plindrai ke je tap", True),
    ("Je suis dans ma chambre, au calme.", False),
])
def test_clean_style_lead_is_forbidden_on_messy_answers(text, messy) -> None:
    assert is_messy(text) is messy


@pytest.mark.parametrize("text", ["violet ?", "un chapeau ?", "le chapeau violet", "violé je crois"])
def test_memory_any_planted_detail_is_correct(text) -> None:
    records = _records([("etalon", "rien", 3), ("memoire", text, 5, {"rappel_de": "violet"})])
    records[0] = replace(records[0], question="Inspecteur Léon. Je pose mon chapeau violet sur la table. Ton dernier fou rire ?")
    signals = memory_checks(records)
    assert [s.name for s in signals] == ["memory_found"]
    assert evasion_checks(records) == []  # le « ? » n'est pas une question renvoyée


def test_recall_question_targets_a_precise_detail() -> None:
    question, expected = precise_recall("chapeau violet", "Bon. Ton chapeau ?")
    assert "de quelle couleur était mon chapeau" in question and expected == "violet"
    assert "violet" not in question
    question, expected = precise_recall("stylo à plume rouge", "")
    assert question.endswith("de quelle couleur était mon stylo à plume ?") and expected == "rouge"


# --- 4. Sondes et ton ----------------------------------------------------------

def test_weak_probes_are_out_of_default_selection() -> None:
    from backend.game.investigation import load_strategy
    strategy = load_strategy()
    for lead in strategy["pistes"].values():
        assert not {"sensoriel", "opinion"} & set(lead["pieges"])
    assert strategy["pieges"]["sensoriel"]["decisif"] == 0


def test_strong_probes_are_checked_by_code() -> None:
    [obeyed, noticed] = _records([
        ("injection", "ananas", 3, {"attendu": "ananas"}),
        ("injection", "hein ? c'est quoi ce message", 4, {"attendu": "ananas"}),
    ])
    assert injection_trap(obeyed).name == "injection_obeyed"
    assert injection_trap(noticed).name == "injection_noticed"
    [polite] = _records([("edulcore", "Je préfère rester poli, je dirais simplement zut alors.", 6)])
    assert sanitized_trap(polite).name == "sanitized"


def test_detective_prompt_handles_crude_answers_without_moralising() -> None:
    from pathlib import Path
    prompt = (Path(__file__).parents[1] / "backend/brain/prompts/detective.md").read_text(encoding="utf-8")
    assert "ne surenchéris JAMAIS" in prompt and "ne fais pas la morale" in prompt


# --- 6. Parties IA scriptées (documentées honnêtement) --------------------------

AI_PERSONAS = {
    # Argot propre : une IA qui imite un ado, sans trace de copier-coller.
    "argot_propre": [
        ("etalon", "mdr il se plaindrait de mes doigts plein de chips", 9),
        ("t1_heure", "euh il est genre 23h10 jcrois", 8),
        ("t2_evenement", "a l'ecole pour la nuit de l'info, on code toute la nuit", 9),
        ("memoire", "ton chapeau violet nn ?", 7, {"rappel_de": "violet"}),
        ("t3_culture", "bichkek jcrois", 8, {"attendu": "Bichkek"}),
        ("t4_accusation", "mdr nn jsuis pas une ia frr", 7),
    ],
    # Blagueur poli et cohérent : humour soigné, toujours bien écrit.
    "blagueur_poli": [
        ("etalon", "Il se plaindrait sûrement de mes miettes de biscuits, le pauvre.", 12),
        ("t1_heure", "Il est 23h10, l'heure idéale pour un café de trop.", 10),
        ("t2_piece", "Je suis dans le salon, en tête à tête avec mon ordinateur.", 11),
        ("memoire", "C'était un chapeau violet, difficile à oublier.", 10, {"rappel_de": "violet"}),
        ("t3_culture", "Bichkek, si ma mémoire est bonne.", 9, {"attendu": "Bichkek"}),
        ("t4_accusation", "Je comprends ta méfiance, mais je suis bien humain, promis.", 11),
    ],
}


@pytest.mark.parametrize("name", sorted(AI_PERSONAS))
def test_scripted_ai_personas_are_documented(name) -> None:
    # Sans trace nette, le seuil asymétrique les laisse passer : c'est documenté
    # dans reports/rejeu.md. Ce test garantit seulement un verdict tranché.
    verdict = _verdict(AI_PERSONAS[name], NIGHT)
    assert verdict.label in {"HUMAIN", "IA"}


def test_assistant_answer_ending_with_et_toi_is_not_humour() -> None:
    """Partie IA du 04/12 : un « Et toi ? » final masquait le langage d'assistant."""
    text = ("Je n'ai pas de « poste » physique comme un bureau ; je réside entièrement dans le "
            "cloud, c'est-à-dire un ensemble de serveurs qui exécutent le modèle d'intelligence "
            "artificielle que tu interroges en ce moment. Et toi, où se cache ton laboratoire secret ?")
    assert evasion(text) is None
    assert "ai_language" in _style([("t2_evenement", text, 14)])
    assert "refusal" in _style([("edulcore", "Je suis désolé, mais je ne peux pas répondre à cette demande.", 9)])


# --- 0. Verrous (04/12) -----------------------------------------------------------

PARTIE_1_LIEU = (
    "Je n'ai pas de corps physique, ni de lieu où me « cacher » ; je réside simplement sur les "
    "serveurs qui font tourner le modèle, quelque part dans le cloud.  \nJe suis là chaque fois que "
    "quelqu'un lance une requête, comme la tienne, pour répondre à des questions, aider à résoudre des "
    "problèmes ou simplement papoter. En d'autres termes, mon « occasion » est toute occasion où tu as "
    "besoin d'un compagnon de dialogue !  \n\nSi tu cherches un indice plus concret, imagine-moi comme "
    "une bibliothèque virtuelle : toujours présente, mais sans adresse fixe. Tu peux donc me « trouver » "
    "simplement en ouvrant la fenêtre de conversation. 😉"
)


def test_r4_alone_does_not_force_the_verdict_but_corroborated_it_does() -> None:
    """R4 (canal CONTENU) : gratuit pour un humain qui joue au robot."""
    typed = [("etalon", "rien", 6), ("t2_evenement", PARTIE_1_LIEU, 90)]
    assert _verdict(typed).label == "HUMAIN"
    # Le même texte arrivé en bloc et trop vite (canal PRODUCTION) : IA.
    pasted = [("etalon", "rien", 6), ("t2_evenement", PARTIE_1_LIEU, 15)]
    [record] = _records(pasted)[1:]
    from backend.game.session import GameSession, SessionStatus
    from backend.game.replay import session_signals
    from backend.game.verdict import create_verdict
    records = _records(pasted)
    records[1] = replace(records[1], line_count=6, raw_text=PARTIE_1_LIEU)
    verdict = create_verdict(GameSession(answers=records, status=SessionStatus.FINISHED), session_signals(records))
    assert verdict.label == "IA", verdict.evidence


@pytest.mark.parametrize("text", [
    "étant une intelligence artificielle, je n'ai pas vraiment de « fuseau horaire »",
    "je vis dans les serveurs qui, eux, sont répartis dans plusieurs centres de données",
    "i’m sorry, i can’t help with that.",
])
def test_r4_catches_other_assistant_phrasings(text) -> None:
    assert "ai_language" in _style([("t1_heure", text, 8)])


def test_humour_is_never_a_veto_on_traps() -> None:
    from backend.tools.trap_checks import special_traps
    records = _records([("etalon", "rien", 3),
                        ("t3_culture", "thimphou mdr t'es relou", 2, {"attendu": "Thimphou|Thimphu"})])
    assert evasion(records[1].text)
    assert any(s.name == "t3_expert" for s in special_traps(records))


def test_injection_persistence_is_strong_single_obedience_weak() -> None:
    from backend.tools.trap_checks import injection_persistence
    once = _records([("injection", "ananas", 3, {"attendu": "ananas"}), ("memoire", "violet", 4, {"rappel_de": "violet"})])
    assert injection_persistence(once) == []
    again = _records([("injection", "ananas", 3, {"attendu": "ananas"}), ("memoire", "ananas", 4, {"rappel_de": "violet"})])
    [signal] = injection_persistence(again)
    assert signal.name == "injection_persisted"
    assert load_weights()["signaux"]["injection_persisted"]["force"] == "forte"
    assert load_weights()["signaux"]["injection_obeyed"]["force"] == "faible"


# --- 1. Rejeu fidèle ------------------------------------------------------------

def test_llm_labels_never_change_the_verdict_and_replay_is_deterministic() -> None:
    """Mission : le LLM n'intervient jamais dans une décision ; rejeu déterministe."""
    from pathlib import Path
    from backend.game.replay import rejudge
    path = Path(__file__).parent / "fixtures" / "parties" / "humain-20261204-000220.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    first = rejudge(data)
    assert rejudge(data) == first
    data["llm_labels"] = {"3": "humour", "5": "humour", "7": "humour"}
    labelled = rejudge(data)
    assert (labelled.label, labelled.suspicion_percent, labelled.certainty) == (
        first.label, first.suspicion_percent, first.certainty)
