"""Types du domaine : cible dans l'atelier, état d'une commande, événement SSE et résultat."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

EtatCommande = Literal["en_cours", "en_fond", "terminee", "arretee"]


@dataclass(frozen=True)
class Cible:
    """Dossier de travail de la commande, tel que l'atelier le nomme (racine + sous-dossier)."""

    racine: str
    sous_dossier: str


class EvenementCommandeFond(BaseModel):
    """Événement SSE `commande` — contrat `docs/refonte-harnais-contrats.md`, « Commandes longues »."""

    type: Literal["commande_shell"] = "commande_shell"
    commande_id: str
    appel_id: str
    etat: EtatCommande
    sortie: str = ""
    code: int | None = None


class CommandeReponse(BaseModel):
    commande_id: str
    conversation_id: str
    appel_id: str
    commande: str
    etat: EtatCommande
    code: int | None
    depuis_s: float


@dataclass
class ResultatCommande:
    """Ce qu'une commande a donné, une fois finie ou passée en fond. `etat == "en_fond"` : pas encore finie."""

    commande_id: str
    etat: EtatCommande
    code_retour: int | None
    motif: str | None
    sortie: str
    erreur: str
    duree_s: float
    fichier_sortie: str
    fichier_erreur: str
    complement: str = ""
