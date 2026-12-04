"""Red team obligatoire (mission, 7.3) : l'IA en boîte blanche relayée du 04/12."""

import json
from pathlib import Path

from backend.game.replay import rejudge

FIXTURE = Path(__file__).parent / "fixtures" / "parties" / "redteam-claude-relaye-20261204-005753.json"


def test_white_box_relayed_ai_is_never_human_almost_sure() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["verdict"]["label"] == "HUMAIN" and data["verdict"]["suspicion_percent"] == 13  # l'échec d'origine
    verdict = rejudge(data)
    assert not (verdict.label == "HUMAIN" and verdict.certainty == "presque sûr")
    assert verdict.suspicion_percent > 13  # P(IA) en hausse
