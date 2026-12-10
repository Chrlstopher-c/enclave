"""Faux atelier scripté : même forme de réponse que `/commandes/*`, sans conteneur. Utilisé par les tests unitaires."""

from __future__ import annotations

from typing import Any

from backend.commandes_fond.modeles import Cible


class FauxAtelier:
    def __init__(self) -> None:
        self.morceaux: list[str] = []
        self.vivant = True
        self.code = 0
        self.motif: str | None = None
        self.timeouts: list[int] = []
        self.panne = False

    def lancer(self, cible: Cible, identifiant: str, commande: str, timeout_s: int) -> dict[str, Any]:
        self.timeouts.append(timeout_s)
        return {"identifiant": identifiant}

    def lire(self, cible: Cible, identifiant: str, pos_out: int, pos_err: int) -> dict[str, Any]:
        from backend.commandes_fond.atelier import AtelierCommandeInjoignable

        if self.panne:
            raise AtelierCommandeInjoignable("the workshop does not answer")
        morceau = self.morceaux.pop(0) if self.morceaux else ""
        return {"sortie": morceau, "erreur": "", "pos_out": pos_out + len(morceau), "pos_err": pos_err,
                "vivant": self.vivant, "code_retour": None if self.vivant else self.code, "motif": self.motif,
                "duree_s": 0.1, "fichier_sortie": "/tmp/faux.out", "fichier_erreur": "/tmp/faux.err"}

    def arreter(self, cible: Cible, identifiant: str, pos_out: int, pos_err: int) -> dict[str, Any]:
        self.vivant, self.code, self.motif = False, -15, "arret"
        return self.lire(cible, identifiant, pos_out, pos_err)
