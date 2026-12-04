"""Profil de capacités de la session (mission, section 2.2)."""

from dataclasses import dataclass, replace

from backend.engine.evenements import EvenementSaisie

# Types de saisie W3C qui rendent le débit de frappe non fiable.
_SAISIE_SANS_DEBIT = {"insertCompositionText": "ime", "insertFromDictation": "dictee",
                      "insertReplacementText": "autocorrection", "insertFromPaste": "collage"}


def _llm_vote() -> bool:
    from backend.scoring.settings import load_weights
    return bool(load_weights().get("bayes", {}).get("juge_llm_vote", False))


@dataclass(frozen=True)
class ProfilSession:
    interface: str = "terminal"      # terminal | web
    appareil: str = "bureau"         # bureau | mobile
    modalite: str = "frappe"         # frappe | collage | autocorrection | dictee | ime | inconnue
    llm: bool = True
    quota_restant: int | None = None
    oculus: bool = False
    horloge_locale: bool = True
    etalon: bool = True              # étalon de recopie réussi (sinon : repli, abstention)

    @property
    def modalites(self) -> frozenset[str]:
        """Modalités d'entrée observables, comparées aux prérequis des capteurs."""
        dispo = {"texte", "duree"}
        if self.horloge_locale:
            dispo.add("horloge_locale")
        if self.oculus:
            dispo.add("oculus")
        if self.llm and _llm_vote():
            dispo.add("llm_vote")
        if self.etalon:
            dispo.add("etalon")
        if self.interface == "web":
            dispo |= {"texte_invisible", "evenements_collage", "edition"}
        if self.appareil == "bureau" and self.modalite in {"frappe", "inconnue"}:
            dispo.add("debit_fiable")
        return frozenset(dispo)

    def mettre_a_jour(self, evenement: EvenementSaisie) -> "ProfilSession":
        """Ajuste la modalité au fil des tours (en terminal : rien d'observable)."""
        modalite = _SAISIE_SANS_DEBIT.get(evenement.type_saisie)
        return replace(self, modalite=modalite) if modalite and modalite != self.modalite else self


# Profil par défaut : Oculus PEUT être là ; s'il n'est pas chargé, son capteur
# s'abstient déjà de lui-même (signal abstain), sans rien peser.
TERMINAL = ProfilSession(oculus=True)
