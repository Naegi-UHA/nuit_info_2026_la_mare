"""Rejoue une partie enregistrée avec les règles actuelles (sans réseau, sans LLM).

Rejeu fidèle : les sorties non déterministes de la partie (étiquettes du
classifieur LLM, P(IA) d'Oculus) sont relues dans le fichier au lieu d'être
recalculées. Même entrée → même verdict.
"""

import re
from typing import Any, Sequence

from backend.engine.minijeux import signaux as minigame_signals
from backend.game.content_judge import juge_signal
from backend.game.session import AnswerRecord, GameSession, SessionStatus
from backend.game.verdict import Verdict, create_verdict
from backend.tools.base import Signal
from backend.tools.evasion import evasion_turns
from backend.tools.registry import ToolRegistry
from backend.tools.session_analysis import SESSION_TOOLS

RECORDED = {"oculus"}  # capteurs non déterministes : relus, jamais recalculés


def records_from_game(data: dict[str, Any], registry: ToolRegistry | None = None) -> list[AnswerRecord]:
    registry = registry or ToolRegistry.discover_sensors()
    records = []
    for answer in data["answers"]:
        turn = dict(answer.get("brain") or {})
        turn.setdefault("piege", answer.get("question_type"))
        turn.setdefault("asked_at", answer.get("asked_at"))
        text = answer["text"]
        fresh = [s for s in registry.analyze(text) if s.name not in RECORDED]
        saved = [Signal(**s) for s in answer.get("signals", []) if s.get("name") in RECORDED]
        records.append(AnswerRecord(
            number=answer["number"],
            text=text,
            signals=tuple(fresh + saved),
            suspicion=0.5,
            confidence=0.0,
            question=answer.get("question") or "",
            response_seconds=answer.get("response_seconds"),
            raw_text=answer.get("raw_text") or text,
            line_count=answer.get("line_count") or 1,
            turn=turn,
        ))
    return records


def recorded_labels(data: dict[str, Any], records: Sequence[AnswerRecord]) -> dict[int, str]:
    """Étiquettes LLM de la partie ; pour un ancien fichier, déduites de ses signaux."""
    if "llm_labels" in data:
        return {int(k): v for k, v in (data["llm_labels"] or {}).items()}
    by_rules = evasion_turns(records)
    labels: dict[int, str] = {}
    for signal in data.get("session_signals", []):
        if signal.get("name") in {"troll_repeated", "evasion_humor"}:
            head = signal.get("evidence", "").split(":")[0]
            for number in re.findall(r"\d+", head):
                if int(number) not in by_rules:
                    labels[int(number)] = "humour (classifieur, partie enregistrée)"
    return labels


def session_signals(records: Sequence[AnswerRecord], labels: dict[int, str] | None = None) -> list[Signal]:
    """Signaux de la partie. Les étiquettes LLM (labels) ne pèsent JAMAIS sur le score."""
    return [signal for tool in SESSION_TOOLS for signal in tool(records)]


def replay_signals(data: dict[str, Any], registry: ToolRegistry | None = None) -> list[Signal]:
    """Tous les signaux d'une partie sauvegardée, tels que le juge les voit."""
    from backend.game.verdict import all_signals
    records = records_from_game(data, registry)
    session = GameSession(answers=records, status=SessionStatus.FINISHED)
    signals = session_signals(records) + minigame_signals(data.get("minijeux") or {}, records)
    return all_signals(session, signals + juge_signal(data.get("juge_contenu")))


def rejudge(data: dict[str, Any], registry: ToolRegistry | None = None) -> Verdict:
    records = records_from_game(data, registry)
    session = GameSession(answers=records, status=SessionStatus.FINISHED)
    session.minijeux = data.get("minijeux") or {}
    signals = session_signals(records, recorded_labels(data, records))
    signals += minigame_signals(session.minijeux, records) + juge_signal(data.get("juge_contenu"))
    return create_verdict(session, signals)
