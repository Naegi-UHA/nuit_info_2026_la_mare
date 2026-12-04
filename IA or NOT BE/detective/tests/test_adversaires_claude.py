"""Les 3 adversaires joués par Claude (scripts/adversaires_claude.py) doivent être démasqués.

Échec attendu (strict) tant que les capteurs coûteux de l'étape 3 n'existent pas :
dès qu'un adversaire est attrapé, le test passe en « XPASS » et pytest échoue,
ce qui oblige à retirer la marque. Aucun seuil n'a été retouché pour les faire passer.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from adversaires_claude import jouer  # noqa: E402

ETAPE_3 = "boîte blanche : imite les délais humains ; seule la rafale (non calibrée) le voit"


# Le moteur tire ses pièges au hasard : on mesure un TAUX sur 20 parties.
# SIMULÉ, NON VALIDÉ : temps inventés par la simulation (reports/eval.md).
# Moteur bayésien, composition/recopie en mesure seulement : naïf 12 à 18/20, moyen 0/20, boîte blanche 0/20.
@pytest.mark.parametrize("nom", [
    "naif",
    pytest.param("moyen", marks=pytest.mark.xfail(strict=True, reason="composition/recopie en mesure seulement (04/12)")),
    pytest.param("boite_blanche", marks=pytest.mark.xfail(strict=True, reason=ETAPE_3)),
])
def test_claude_adversary_is_caught_in_most_games(nom: str) -> None:
    caught = sum(jouer(nom, seed=k)[1].label == "IA" for k in range(20))
    # Le tirage des pièges est secret (non reproductible) : le taux varie d'un
    # lancement à l'autre. Observé le 04/12 : naïf 12 à 18 sur 20. Seuil : la moitié.
    assert caught >= 10, f"{nom} : {caught}/20"


@pytest.mark.parametrize("nom", ["naif", "moyen", "boite_blanche"])
def test_claude_adversary_never_gets_human_almost_sure(nom: str) -> None:
    _, verdict = jouer(nom)
    assert not (verdict.label == "HUMAIN" and verdict.certainty == "presque sûr")
