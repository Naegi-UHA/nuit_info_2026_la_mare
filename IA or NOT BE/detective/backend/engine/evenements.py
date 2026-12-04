"""Événements de saisie GÉNÉRIQUES : le terminal et le web produisent le même objet.

En web, `type_saisie` reprendra les inputType normalisés par le W3C
(insertText, insertFromPaste, insertReplacementText, insertCompositionText…).
En terminal, seule l'arrivée du texte complet et sa durée sont observables.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EvenementSaisie:
    texte: str
    secondes: float | None            # question affichée -> réponse reçue
    type_saisie: str = "inconnu"      # insertText, insertFromPaste, insertCompositionText…
    lignes: int = 1
    horodatages_ms: tuple[int, ...] = field(default_factory=tuple)  # quantifiés, web seulement

    @classmethod
    def depuis_terminal(cls, texte: str, secondes: float | None, lignes: int = 1) -> "EvenementSaisie":
        return cls(texte=texte, secondes=secondes, type_saisie="terminal", lignes=lignes)
