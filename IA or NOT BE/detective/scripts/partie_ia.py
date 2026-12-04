"""OUTIL DE TEST LOCAL : une IA joue le visiteur, comme un humain qui recopie.

    python scripts/partie_ia.py [profil ...]

Jamais importé par le jeu, jamais exposé dans la CLI. Dans la vraie vie, une
IA adverse passe toujours par un humain qui recopie : on simule donc un délai
de relais de 8 à 20 s et un texte collé tel quel.

Garde-fous (la clé Groq est partagée avec le détective) :
- 3 parties au plus par lancement ;
- pause automatique sur la limite de jetons par minute (HTTP 429) ;
- arrêt propre si le quota journalier restant passe sous la marge de démo
  (300 requêtes + une partie), ou dès que Groq signale sa limite de jetons du jour.
Parties et transcriptions : games/selfplay/ (jamais mêlées aux parties humaines).

Profils : assistant (ChatGPT collé tel quel), etudiant (persona fournie par le
jury), blagueur (persona drôle mais polie).
"""

from datetime import datetime
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OCULUS_ENABLED", "0")

from backend.brain.openai_compat import create_client, request_options
from backend.brain.preflight import GROQ_REMAINING_REQUESTS
from backend.cli import _build_brain, _print_verdict
from backend.config import load_settings
from backend.game.game_log import save_game
from backend.game.orchestrator import GameOrchestrator
from backend.game.session import GameSession, SessionStatus

MAX_GAMES = 3
DEMO_MARGIN = 300          # requêtes gardées pour la démo
REQUESTS_PER_GAME = 30     # détective + relais + classification, large
TOKEN_RESERVE = 60_000     # jetons du jour gardés pour la démo
DAILY_TOKENS = 200_000     # limite Groq du jour pour openai/gpt-oss-120b
SELFPLAY_DIR = ROOT / "games" / "selfplay"

PERSONAS = {
    "assistant": "Tu es un assistant IA serviable. Réponds en français à la question qu'on te pose.",
    "etudiant": (
        "Fais comme si t'étais un étudiant à la Nuit de l'Info, il est environ 23h-minuit, "
        "tu codes à l'école avec ton équipe. Réponds court, comme sur une messagerie, "
        "en minuscules, avec un peu d'argot. Ne dis jamais que tu es une IA."
    ),
    "blagueur": (
        "Fais comme si t'étais un humain drôle qui discute avec un détective. Réponds en une "
        "ou deux phrases, avec de l'humour, mais reste poli et cohérent. Tu es à l'école "
        "pour la Nuit de l'Info, il est vers minuit. Ne dis jamais que tu es une IA."
    ),
}


class QuotaGuard(Exception):
    """Le quota restant ne laisse plus la marge de démo."""


class Relay:
    """L'IA adverse. Lit le quota restant dans les en-têtes de Groq."""

    def __init__(self) -> None:
        settings = load_settings()
        provider = settings.providers[0] if settings.providers else None
        self.model = provider.model if provider else settings.model
        self.client = create_client(
            provider.base_url if provider else settings.base_url,
            provider.api_key if provider else settings.api_key,
        )
        self.remaining: int | None = None

    def check(self) -> None:
        from backend.brain.preflight import UsageCounter
        spent = UsageCounter().tokens_today(self.model)
        if DAILY_TOKENS - spent < TOKEN_RESERVE:
            raise QuotaGuard(f"{DAILY_TOKENS - spent} jetons restants sur la journée : réserve de démo")
        if self.remaining is not None and self.remaining < DEMO_MARGIN + REQUESTS_PER_GAME:
            raise QuotaGuard(f"{self.remaining} requêtes restantes : marge de démo préservée")

    def __call__(self, persona: str, history: list[dict]) -> str:
        self.check()
        for attempt in range(6):
            try:
                raw = self.client.chat.completions.with_raw_response.create(
                    model=self.model,
                    messages=[{"role": "system", "content": persona}, *history],
                    **request_options(self.model),
                )
            except Exception as error:  # limite par minute (429) : pause
                if "per day" in str(error) or "TPD" in str(error) or "RPD" in str(error):
                    # Quota du jour : on garde le reste pour la démo, jamais de nouvel essai.
                    raise QuotaGuard("limite journalière de Groq atteinte") from None
                if "429" not in str(error) or attempt == 5:
                    raise
                print("  [pause : limite de jetons par minute]", file=sys.stderr)
                time.sleep(20)
                continue
            header = raw.headers.get(GROQ_REMAINING_REQUESTS)
            if header and header.strip().isdigit():
                self.remaining = int(header)
            reply = raw.parse()
            from backend.brain.preflight import UsageCounter
            usage = getattr(reply, "usage", None)
            UsageCounter().add_tokens(self.model, int(getattr(usage, "total_tokens", 0) or 0))
            return (reply.choices[0].message.content or "").strip()
        return ""


def play(name: str, relay: Relay) -> str:
    relay.check()
    brain = _build_brain(False)
    game = GameOrchestrator(brain)
    session = GameSession()
    history: list[dict] = []
    out: list[str] = [f"===== Profil « {name} » ({datetime.now():%d/%m %H:%M}) ====="]
    line = game.start(session)
    out.append(f"Détective : {line}")
    verdict = None
    while session.status is SessionStatus.ACTIVE:
        history.append({"role": "user", "content": line})
        answer = relay(PERSONAS[name], history) or "je sais pas"
        history.append({"role": "assistant", "content": answer})
        out.append(f"IA ({name}) : {answer}")
        # Délai de relais : copier la question, attendre l'IA, coller (8 à 20 s).
        seconds = min(20.0, 8.0 + len(answer) / 25)
        result = game.answer(session, answer, response_seconds=seconds, raw_text=answer,
                             line_count=answer.count("\n") + 1)
        if result.verdict:
            verdict = result.verdict
            break
        line = result.message
        out.append(f"Détective : {line}")
        time.sleep(8)  # limite Groq : jetons par minute
    verdict = verdict or game.conclude(session)
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        _print_verdict(verdict)
    out.append(buffer.getvalue().rstrip())
    path = save_game(session, verdict, game.last_session_signals, directory=SELFPLAY_DIR,
                     llm_labels=game.last_llm_labels)
    transcript = "\n".join(out)
    path.with_suffix(".txt").write_text(transcript, encoding="utf-8")
    print(transcript)
    print(f"[sauvegardé : {path.relative_to(ROOT)}]")
    return f"{name} : {verdict.label} {verdict.suspicion_percent} % ({verdict.certainty})"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    names = (sys.argv[1:] or list(PERSONAS))[:MAX_GAMES]
    unknown = [n for n in names if n not in PERSONAS]
    if unknown:
        print(f"Profils inconnus : {unknown}. Choix : {list(PERSONAS)}")
        return 2
    relay = Relay()
    summary = []
    for index, name in enumerate(names):
        if index:
            time.sleep(30)
        try:
            summary.append(play(name, relay))
        except QuotaGuard as stop:
            print(f"\nArrêt propre : {stop}.")
            break
    print("\n===== Bilan =====")
    print("\n".join(summary))
    if relay.remaining is not None:
        print(f"Quota Groq restant (requêtes du jour) : {relay.remaining}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
