"""Registre des commandes du backend : état par commande, avis de fin en attente par conversation.

Mémoire seule, comme le registre de l'atelier : un redémarrage du backend ne garde rien. Toutes les
mutations se font sur la boucle asyncio (routes `async`, tâches de suivi), sans verrou.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field

from backend.commandes_fond.modeles import Cible, EtatCommande

DUREE_CONSERVEE_S = 3600.0


@dataclass
class SuiviCommande:
    commande_id: str
    conversation_id: str
    appel_id: str
    commande: str
    cible: Cible
    debut: float = field(default_factory=time.monotonic)
    etat: EtatCommande = "en_cours"
    code: int | None = None
    fond: asyncio.Event = field(default_factory=asyncio.Event)

    def termine(self) -> bool:
        return self.etat in ("terminee", "arretee")


_COMMANDES: dict[str, SuiviCommande] = {}
_AVIS: dict[str, list[str]] = {}


def _elaguer() -> None:
    maintenant = time.monotonic()
    for identifiant, suivi in list(_COMMANDES.items()):
        if suivi.termine() and maintenant - suivi.debut > DUREE_CONSERVEE_S:
            del _COMMANDES[identifiant]


def creer(conversation_id: str, appel_id: str, commande: str, cible: Cible) -> SuiviCommande:
    _elaguer()
    identifiant = f"cmd_{uuid.uuid4().hex[:12]}"
    suivi = SuiviCommande(commande_id=identifiant, conversation_id=conversation_id, appel_id=appel_id,
                          commande=commande, cible=cible)
    _COMMANDES[identifiant] = suivi
    return suivi


def oublier(commande_id: str) -> None:
    _COMMANDES.pop(commande_id, None)


def obtenir(commande_id: str) -> SuiviCommande | None:
    return _COMMANDES.get(commande_id)


def lister(conversation_id: str) -> list[SuiviCommande]:
    return [s for s in _COMMANDES.values() if s.conversation_id == conversation_id]


def passer_en_fond(suivi: SuiviCommande) -> None:
    """Une commande en cours passe en fond : le tour qui l'attendait rend la main, le suivi continue."""
    if suivi.etat == "en_cours":
        suivi.etat = "en_fond"
    suivi.fond.set()


def ajouter_avis(conversation_id: str, texte: str) -> None:
    _AVIS.setdefault(conversation_id, []).append(texte)


def avis_en_attente(conversation_id: str) -> list[str]:
    """Avis de fin des commandes passées en fond, rendus UNE fois : l'appel les consomme."""
    return _AVIS.pop(conversation_id, [])


def vider() -> None:
    _COMMANDES.clear()
    _AVIS.clear()
