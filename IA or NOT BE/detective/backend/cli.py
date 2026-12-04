import argparse
import sys
import time

from backend.engine.minijeux import tirer_devise, tirer_rafale
from backend.brain.openai_compat import OpenAICompatBrain
from backend.brain.preflight import UsageCounter, check_quota
from backend.brain.resilient import ResilientBrain
from backend.config import load_settings
from backend.game.error_log import log_error
from backend.game.game_log import save_game
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus
from backend.game.session_store import clear_saved_session, load_saved_session
from backend.game.verdict import Verdict
from backend.scoring.judge import FAMILIES
from backend.terminal import read_answer
from backend.tools.sensors.hf_detector import ENGINE as OCULUS


def _print_verdict(verdict: Verdict) -> None:
    print("\n--- VERDICT ---")
    print(f"{verdict.label} — P(IA) : {verdict.suspicion_percent} % — {verdict.certainty}")
    print(f"(indices observés dans {verdict.families} familles sur {len(FAMILIES)})")
    if verdict.conclusion:
        print(verdict.conclusion)
    if verdict.path:
        print("Cheminement de l'enquête :")
        for step in verdict.path:
            print(f"- {step}")
    print("Preuves côté IA :")
    for item in verdict.evidence or ("aucune.",):
        print(f"- {item}")
    print("Contre-preuves humaines :")
    for item in verdict.counter_evidence or ("aucune.",):
        print(f"- {item}")
    print("Mes doutes :")
    doubts = [d for d in (verdict.explanation, verdict.uncertainty) if d]
    for doubt in dict.fromkeys(doubts):  # jamais deux fois la même ligne
        print(f"- {doubt}")
    print(f"- Ce qui m'aurait fait changer d'avis : {verdict.what_would_change_my_mind}")


def _close_game(game: GameOrchestrator, session: GameSession, verdict: Verdict) -> None:
    _print_verdict(verdict)
    try:
        clear_saved_session()
        path = save_game(session, verdict, game.last_session_signals,
                         llm_labels=game.last_llm_labels, content_judge=game.last_content_judge)
    except Exception as error:
        log_error("sauvegarde de la partie", error)
    else:
        print(f"\nPartie sauvegardée : {path}")


def _build_brain(debug: bool) -> ResilientBrain:
    """Cerveau LLM si l'API et le quota le permettent, sinon carnet de questions."""
    try:
        settings = load_settings()
        usage = UsageCounter()
        options: dict[str, object] = {
            "total_budget": settings.turn_budget,
            "on_request": usage.add,
            "on_tokens": usage.add_tokens,
        }
        if debug:
            options["debug"] = True
        primary = OpenAICompatBrain(settings, **options)
        check = check_quota(settings, usage)
    except Exception as error:
        log_error("démarrage en mode préécrit", error)
        if debug:
            print(f"[debug] mode préécrit : {type(error).__name__}: {error}", file=sys.stderr)
        return ResilientBrain(None, debug=debug)
    if not check.use_api:
        log_error("démarrage en mode préécrit", check.reason)
    if debug:
        print(f"[debug] quota : {check.reason}", file=sys.stderr, flush=True)
    return ResilientBrain(
        primary,
        turn_budget=settings.turn_budget,
        online=check.use_api,
        quota_exhausted=check.quota_exhausted,
        debug=debug,
    )


_shown_status: list[str] = []


def _timed(prompt: str) -> dict:
    """Une saisie chronométrée de mini-jeu ; vide, /quit ou entrée fermée = abstention."""
    started = time.monotonic()
    try:
        raw, lines = read_answer(prompt)
    except EOFError:
        raw, lines = "", 1
    text = raw.strip()
    if text == "/quit":
        text = ""
    return {"reponse": text, "secondes": round(time.monotonic() - started, 2) if text else None, "lignes": lines}


def _play_etalon(session: GameSession) -> None:
    if session.answer_count or "etalon" in session.minijeux:
        return
    devise = tirer_devise()
    print(f"\nDétective : Pour ouvrir ton dossier, voici ta devise d'agent :\n  « {devise} »")
    try:
        read_answer("\nEntrée quand tu l'as lue. ")
    except EOFError:
        return
    # Le chronomètre part ici : la lecture est exclue, la devise reste visible au-dessus.
    session.minijeux["etalon"] = {"phrase": devise, **_timed("Tape-la : ")}


def _maybe_rafale(session: GameSession) -> None:
    """La rafale se joue une fois, après la troisième réponse, avant la question suivante."""
    if session.answer_count == 3 and "rafale" not in session.minijeux:
        _play_rafale(session)


def _play_rafale(session: GameSession) -> None:
    print("\nDétective : Jeu de vitesse ! Trois questions, un seul mot à chaque fois. Prêt ? Go.")
    session.minijeux["rafale"] = [
        {"question": q, **_timed(f"\n{q} ? ")} for q in tirer_rafale()
    ]
_seen_calls: list[int] = [0]


def _print_tokens(brain: ResilientBrain, final: bool = False) -> None:
    """Carnet : jetons consommés par chaque appel LLM, puis le total de la partie."""
    calls = brain.calls
    for call in calls[_seen_calls[0]:]:
        print(f"[carnet] LLM {call['type']} ({call['modele']}) : "
              f"{call['entree']} jetons en entrée, {call['sortie']} en sortie")
    _seen_calls[0] = len(calls)
    if final and calls:
        entree = sum(int(c["entree"]) for c in calls)
        sortie = sum(int(c["sortie"]) for c in calls)
        print(f"[carnet] Jetons de la partie : {entree + sortie} "
              f"({entree} en entrée, {sortie} en sortie, {len(calls)} appels)")


def _print_oculus(signals=()) -> None:
    """État d'Oculus : une fois au lancement, puis une seule fois s'il change."""
    if not _shown_status:  # une seule fois, au lancement
        status = OCULUS.planned()
        print(f"\n[carnet] Oculus : {status}")
        _shown_status.append(status)
    for signal in signals:
        if signal.name == "oculus" and not signal.abstain:
            print(f"[carnet] Oculus, ce tour : P(IA) = {signal.score:.0%}")


def _interrupted(game: GameOrchestrator, session: GameSession, brain: ResilientBrain, unsent) -> int:
    print("\nInterrogatoire interrompu.")
    try:
        brain.disable()  # le verdict partiel ne doit pas attendre le réseau
        if unsent and session.status is SessionStatus.ACTIVE:
            game.record_offline(session, *unsent, ask=False)
        if session.answer_count:
            _close_game(game, session, game.conclude(session))
    except KeyboardInterrupt:
        pass
    except Exception as error:
        log_error("interruption", error)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.cli")
    parser.add_argument("--debug", action="store_true", help="journalise le détail sur stderr")
    parser.add_argument("--carnet", action="store_true", help="affiche la piste et le piège choisi")
    arguments = parser.parse_args(argv or [])
    debug = arguments.debug
    try:
        brain = _build_brain(debug)
        try:
            session = load_saved_session() or GameSession()
        except Exception as error:
            log_error("reprise impossible, nouvelle partie", error)
            session = GameSession()
        game = GameOrchestrator(brain)
        OCULUS.start()  # en arrière-plan : la première question n'attend pas
    except KeyboardInterrupt:
        print("\nInterrogatoire interrompu.")
        return 0

    unsent: tuple[str, float] | None = None
    try:
        print("TO IA OR NOT TO BE — interrogatoire terminal")
        print(f"Mode enquêteur : {'IA' if brain.online else 'carnet de questions'}")
        print("/quit pour quitter.")
        if arguments.carnet:
            _print_oculus()
        if session.answer_count:
            print(f"Reprise de l'interrogatoire après {session.answer_count} réponse(s).")
        try:
            line = game.start(session)
        except Exception as error:
            log_error("ouverture", error)
            line = game.emergency_question(session)
        print("(Ta saisie et tes temps de réponse sont analysés pendant la partie.)")
        _play_etalon(session)
        _maybe_rafale(session)  # partie reprise au tour 4
        print(f"\nDétective : {line}")
        while session.status is SessionStatus.ACTIVE:
            asked_at = time.monotonic()
            try:
                raw_answer, line_count = read_answer(
                    f"\nRéponse {session.answer_count + 1}/{session.MAX_ANSWERS} "
                    "(/quit pour quitter) : "
                )
            except EOFError:
                print("\nEntrée fermée.")
                raw_answer, line_count = "/quit", 1
            elapsed = time.monotonic() - asked_at
            answer = raw_answer.strip()

            if answer == "/quit":
                if session.answer_count:
                    _close_game(game, session, game.conclude(session))
                else:
                    game.quit(session)
                    clear_saved_session()
                    print("Interrogatoire abandonné. Le détective range son carnet.")
                return 0
            if not answer:
                print("Une réponse vide ne compte pas. Le détective attend.")
                continue

            unsent = (answer, elapsed)
            count = session.answer_count
            sensed = ()
            try:
                result = game.answer(
                    session, answer, response_seconds=elapsed,
                    raw_text=raw_answer, line_count=line_count,
                )
                message, verdict, notebook = result.message, result.verdict, result.notebook
                sensed = result.signals
                if debug:
                    print(
                        f"[debug] {line_count} ligne(s), réponse en {elapsed:.1f} s, "
                        f"soupçon : {round(result.suspicion * 100)}%, "
                        f"question suivante : {session.pending}",
                        file=sys.stderr, flush=True,
                    )
            except Exception as error:
                # Le tour continue en mode préécrit, sans rien perdre.
                log_error("tour", error)
                notebook = None
                if session.answer_count == count and session.status is SessionStatus.ACTIVE:
                    message, verdict = game.record_offline(session, answer, elapsed)
                else:
                    message, verdict = None, game.conclude(session)
            unsent = None
            if arguments.carnet:
                _print_oculus(sensed)
                _print_tokens(brain, final=verdict is not None)
            if verdict is not None:
                _close_game(game, session, verdict)
                return 0
            if arguments.carnet and notebook:
                print(f"\n[carnet] {notebook}")
            _maybe_rafale(session)  # jamais entre la question et sa réponse
            print(f"\nDétective : {message}")
        return 0
    except KeyboardInterrupt:
        if session.answer_count and unsent and session.answers[-1].text == unsent[0]:
            unsent = None
        return _interrupted(game, session, brain, unsent)
    except Exception as error:
        log_error("partie", error)
        return _interrupted(game, session, brain, unsent)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    raise SystemExit(main(sys.argv[1:]))
