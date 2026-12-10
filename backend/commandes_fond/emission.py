"""Émission de l'événement SSE `commande` vers le flux de la conversation.

Le flux vit dans `backend.chat.diffusion` : une génération y publie, un client qui se raccroche y relit le
déjà-produit. Ce module s'y branche SANS le modifier : `diffusion_de` récupère la diffusion ouverte pour la
conversation (ou `None` si le tour est fini, auquel cas seul l'avis de fin compte). L'import est local parce
que `backend.chat` importe les outils, qui importent ce module : un import au niveau du module ferait un cycle.
"""

from __future__ import annotations

from typing import Any, Protocol

from loguru import logger

from backend.commandes_fond.modeles import EvenementCommandeFond


class Publieur(Protocol):
    async def put(self, evenement: Any) -> None: ...


def diffusion_de(conversation_id: str) -> Publieur | None:
    """La diffusion vivante de la conversation, ou `None` si aucun flux n'est ouvert."""
    from backend.chat.diffusion import en_cours

    return en_cours(conversation_id)


async def emettre(publieur: Publieur | None, evenement: EvenementCommandeFond) -> None:
    """Publie l'événement si un flux est ouvert. Un échec de publication est journalisé, jamais propagé."""
    if publieur is None:
        return
    try:
        await publieur.put(evenement)
    except Exception as exc:
        logger.error("Publication de l'événement commande {} impossible : {}", evenement.commande_id, exc)
