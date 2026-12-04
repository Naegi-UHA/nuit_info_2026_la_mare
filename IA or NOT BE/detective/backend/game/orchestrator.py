from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Iterable

from backend.brain.base import DetectiveBrain
from backend.brain.openai_compat import BrainError
from backend.brain.turn import DetectiveTurn, extract_json, parse_turn
from backend.engine.minijeux import signaux as minigame_signals
from backend.game.investigation import (
    Choice,
    enforce,
    excluded_traps,
    instruction,
    investigate,
    investigation_path,
    notebook_line,
    opening,
    select_trap,
)
from backend.game.clock import reference_time
from backend.game.error_log import log_error
from backend.game.session import AnswerRecord, GameSession, SessionStatus
from backend.brain.scripted import ScriptedBrain
from backend.game.style import attack, repair
from backend.game.content_judge import juge_contenu, juge_signal
from backend.game.verdict import Verdict, all_signals, clean_conclusion, create_verdict
from backend.scoring.judge import judge
from backend.tools import spelling
from backend.tools.base import Signal
from backend.tools.registry import ToolRegistry
from backend.tools.session_analysis import SESSION_TOOLS, SessionTool


EMERGENCY_LINE = "Bon, on enchaîne : le dernier truc qui t'a fait rire ?"


@dataclass(frozen=True)
class TurnResult:
    message: str | None
    suspicion: float
    confidence: float
    signals: tuple[Signal, ...]
    verdict: Verdict | None
    notebook: str | None = None


class GameOrchestrator:
    def __init__(
        self,
        brain: DetectiveBrain,
        tools: ToolRegistry | None = None,
        session_tools: Iterable[SessionTool] | None = None,
        clock: Callable[[], datetime] = reference_time,
    ) -> None:
        self.brain = brain
        # Un registre injecté (tests) reste seul, sauf outils de partie explicites.
        if session_tools is None:
            session_tools = SESSION_TOOLS if tools is None else ()
        self.session_tools = tuple(session_tools)
        self.tools = tools if tools is not None else ToolRegistry.discover_sensors()
        self.clock = clock
        self.last_session_signals: tuple[Signal, ...] = ()
        self.last_llm_labels: dict[int, str] = {}  # ancien classifieur d'humour (retiré)
        self.last_content_judge: dict | None = None  # sortie non déterministe, pour le rejeu
        self.last_live_signals: tuple[Signal, ...] = ()
        if self.session_tools:
            spelling.load_dictionary()  # chargé avant la partie, pas pendant

    def start(self, session: GameSession) -> str:
        if session.status.value != "active":
            raise RuntimeError("Cette partie n'est plus active.")
        phase = "resume" if session.answer_count else "opening"
        context = self._context(session, phase)
        if phase == "opening":
            # Sans appel LLM : présentation tirée de la banque (quota de la démo).
            turn = opening(parse_turn(ScriptedBrain().generate_message({"phase": "opening"}))[0])
            session.pending = self._pending(turn)
        else:
            choice = self._choose(session.answers, session.signals)
            context["enquete"] = instruction(choice)
            turn = enforce(self._ask(context), choice, self._planted(session.answers))
            session.pending = self._pending(turn, choice)
        return turn.replique

    def answer(
        self,
        session: GameSession,
        text: str,
        response_seconds: float | None = None,
        raw_text: str | None = None,
        line_count: int | None = None,
    ) -> TurnResult:
        if session.status.value != "active":
            raise RuntimeError("Cette partie n'est plus active.")
        if not text.strip():
            raise ValueError("La réponse ne peut pas être vide.")

        raw = text if raw_text is None else raw_text
        lines = line_count if line_count is not None else raw.count("\n") + 1
        try:
            new_signals = self.tools.analyze(text)
        except Exception as error:  # un capteur en panne ne coûte pas le tour
            log_error("capteurs", error)
            new_signals = []
        record = AnswerRecord(
            number=session.answer_count + 1,
            text=text,
            signals=tuple(new_signals),
            suspicion=0.5,
            confidence=0.0,
            question=session.pending.get("replique") or "",
            response_seconds=response_seconds,
            raw_text=raw,
            line_count=lines,
            turn=dict(session.pending),
        )
        records = [*session.answers, record]
        # Calcul silencieux : il pilote les pièges et la fin anticipée.
        session_signals = self._analyze_session(records) + minigame_signals(session.minijeux, records)
        candidates = [*session.signals, *new_signals, *session_signals]
        score = judge(candidates)
        self.last_live_signals = tuple(candidates)
        # Arrêt anticipé seulement si la règle de preuve donne déjà « IA ».
        should_finish = record.number >= session.MAX_ANSWERS or (
            record.number >= session.MIN_ANSWERS and score.label == "IA"
        )

        next_turn: DetectiveTurn | None = None
        choice: Choice | None = None
        if not should_finish:
            choice = self._choose(records, candidates)
            context = self._context(session, "turn")
            context["answers_received"] = record.number
            context["humor_level"] = min(4, 1 + record.number // 2)
            context["suspicion_percent"] = round(score.suspicion * 100)
            context["answers"] = [self._answer_context(records[-1])]  # la dernière seulement
            context["enquete"] = self._compact_instruction(choice)
            context["debuts_utilises"] = [attack(r.question) for r in records if r.question][-4:]
            planted = self._planted(records)
            next_turn = self._compose(context, choice, planted, records)

        # Rien n'est enregistré tant que le cerveau n'a pas répondu.
        session.record_answer(
            text=text,
            signals=new_signals,
            suspicion=score.suspicion,
            confidence=score.confidence,
            response_seconds=response_seconds,
            raw_text=raw,
            line_count=lines,
        )
        session.pending = self._pending(next_turn, choice) if next_turn else {}
        return TurnResult(
            message=next_turn.replique if next_turn else None,
            suspicion=score.suspicion,
            confidence=score.confidence,
            signals=tuple(new_signals),
            verdict=self.conclude(session) if should_finish else None,
            notebook=notebook_line(choice) if choice else None,
        )

    def conclude(self, session: GameSession) -> Verdict:
        """Lance tous les outils sur la partie, puis fait rédiger le verdict."""
        if session.status is SessionStatus.ACTIVE:
            session.finish()
        try:
            signals = self._analyze_session(session.answers)
            signals = list(signals) + minigame_signals(session.minijeux, session.answers)
            # Juge de contenu LLM : enregistré pour le rejeu ; ne vote que si
            # weights.yaml l'autorise (capteur « juge_llm », prérequis llm_vote).
            self.last_content_judge = juge_contenu(session.answers, self.brain)
            signals = list(signals) + juge_signal(self.last_content_judge)
            self.last_session_signals = tuple(signals)
            score = judge(all_signals(session, self.last_session_signals))
            session.suspicion = score.suspicion
            session.confidence = score.confidence
            verdict = create_verdict(session, self.last_session_signals)
            verdict = replace(
                verdict,
                path=investigation_path(session.answers, self.last_session_signals),
            )
        except Exception as error:
            log_error("verdict", error)
            # Accuser à tort coûte plus cher : en cas de panne, HUMAIN, sans aplomb.
            return Verdict(
                "HUMAIN", 50, 0, (),
                "Mon analyse a déraillé : je tranche au bénéfice du doute.",
                "Une nouvelle partie me permettrait de trancher pour de bon.",
                conclusion="Dossier classé faute de preuves.",
                explanation="Ce qui pèse contre ce verdict : je n'ai pas pu examiner tes réponses.",
            )
        try:
            return self._write_verdict(session, verdict)
        except Exception as error:
            log_error("rédaction du verdict", error)
            return verdict

    def record_offline(
        self,
        session: GameSession,
        text: str,
        response_seconds: float | None = None,
        ask: bool = True,
    ) -> tuple[str | None, Verdict | None]:
        """Enregistre la réponse après un incident et enchaîne sans le cerveau."""
        session.record_answer(
            text=text, signals=[], suspicion=session.suspicion,
            confidence=session.confidence, response_seconds=response_seconds,
        )
        session.pending = {}
        if session.answer_count >= session.MAX_ANSWERS:
            return None, self.conclude(session) if ask else None
        return (self.emergency_question(session) if ask else None), None

    def emergency_question(self, session: GameSession) -> str:
        line = EMERGENCY_LINE
        session.pending = self._pending(DetectiveTurn(replique=line))
        return line

    def quit(self, session: GameSession) -> None:
        session.quit()

    def _pending(
        self, turn: DetectiveTurn, choice: Choice | None = None
    ) -> dict[str, str | None]:
        pending = {**turn.model_dump(), "asked_at": self.clock().isoformat(timespec="seconds")}
        if choice:
            pending.update(
                trap_id=choice.trap,
                trap_name=choice.name,
                lead=choice.lead.name,
                trigger=choice.lead.trigger,
            )
        return pending

    def _compose(
        self,
        context: dict[str, object],
        choice: Choice,
        planted: str | None,
        records: list[AnswerRecord],
    ) -> DetectiveTurn:
        """Réplique = rebond sur la réponse + question, avec une attaque neuve."""
        previous = [r.question for r in records if r.question]
        answer = records[-1].text
        # Un seul appel LLM par tour : les défauts de style sont réparés par le code.
        turn = enforce(self._ask(context), choice, planted)
        return turn.model_copy(update={"replique": repair(turn.replique, previous, answer)})

    @staticmethod
    def _planted(records: list[AnswerRecord]) -> str | None:
        return next((r.turn["detail_plante"] for r in records if r.turn.get("detail_plante")), None)

    def _choose(self, records: list[AnswerRecord], signals: list[Signal]) -> Choice:
        state = investigate(records, signals)
        return select_trap(
            state.leads, state.used, len(records), self._planted(records) is not None,
            excluded=excluded_traps(self.clock()),
            last_words=len(records[-1].text.split()) if records else 0,
        )

    def _ask(self, context: dict[str, object]) -> DetectiveTurn:
        turn, _ = parse_turn(self.brain.generate_message(context))
        return turn

    def _analyze_session(self, records: list[AnswerRecord]) -> list[Signal]:
        signals: list[Signal] = []
        for tool in self.session_tools:
            try:
                signals.extend(tool(records))
            except Exception as error:  # un outil en panne s'abstient
                log_error(f"outil {getattr(tool, '__name__', tool)}", error)
        return signals

    def _write_verdict(self, session: GameSession, verdict: Verdict) -> Verdict:
        write = getattr(self.brain, "generate_verdict", None)
        if write is None:
            return verdict
        try:
            raw = write(
                {
                    "verdict": verdict.label,
                    "suspicion_percent": verdict.suspicion_percent,
                    "preuves": list(verdict.evidence),
                    "contre_preuves": list(verdict.counter_evidence),
                    "certitude": verdict.certainty,
                    "contre_le_verdict": verdict.explanation,
                    "cheminement": list(verdict.path)[-3:],
                }
            )
        except BrainError:  # le verdict du programme suffit
            return verdict
        data = extract_json(raw) or {}

        def text(name: str, default: str) -> str:
            value = data.get(name)
            return value.strip() if isinstance(value, str) and value.strip() else default

        written = clean_conclusion(text("conclusion", ""), verdict.label)
        return replace(
            verdict,
            conclusion=written or verdict.conclusion,
            uncertainty=text("doute", verdict.uncertainty),
        )

    @classmethod
    def _context(cls, session: GameSession, phase: str) -> dict[str, object]:
        """Contexte compact : la partie fixe est dans le prompt système."""
        last = session.answers[-1:] if session.answers else []
        return {
            "phase": phase,
            "humor_level": min(4, 1 + session.answer_count // 2),
            "answers": [cls._answer_context(record) for record in last],
        }

    @staticmethod
    def _compact_instruction(choice: Choice) -> dict[str, str]:
        full = instruction(choice)
        return {k: full[k] for k in ("trap_id", "consigne", "indice_declencheur")}

    @staticmethod
    def _signal_context(signals: list[Signal]) -> list[dict[str, object]]:
        return [
            {"name": s.name, "score": s.score, "evidence": s.evidence}
            for s in signals
            if not s.abstain and s.name != "oculus"
        ][-4:]

    @staticmethod
    def _answer_context(record: AnswerRecord) -> dict[str, object]:
        seconds = record.response_seconds
        return {  # compact : la réplique rebondit sur la dernière réponse
            "turn": record.number,
            "text": record.text[:300],
            "response_seconds": None if seconds is None else round(seconds, 1),
        }
