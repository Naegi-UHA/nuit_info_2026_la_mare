"""Outils lancés sur l'ensemble de la partie.

score : 0 = humain, 1 = IA. Un outil sans indice ne renvoie rien (abstention).
"""

from typing import Callable, Sequence

from backend.game.session import AnswerRecord
from backend.tools.base import Signal
from backend.tools.caricature import caricature
from backend.tools.live_checks import markdown, pasted_block, rupture, typing_burst
from backend.tools.game_checks import contradictions, latency, latency_against_reference, lexical_richness, register_constancy, uniformity
from backend.tools.style_checks import r_and_h_rules, spelling_rules
from backend.tools.trap_checks import constraint_checks, crude_checks, emoji_checks, evasion_checks, injection_persistence, memory_checks, special_traps


SessionTool = Callable[[Sequence[AnswerRecord]], list[Signal]]

SESSION_TOOLS: tuple[SessionTool, ...] = (
    r_and_h_rules,
    spelling_rules,
    constraint_checks,
    memory_checks,
    special_traps,
    evasion_checks,
    crude_checks,
    emoji_checks,
    injection_persistence,
    latency,
    uniformity,
    lexical_richness,
    contradictions,
    latency_against_reference,
    caricature,
    pasted_block,
    typing_burst,
    markdown,
    rupture,
    register_constancy,
)
