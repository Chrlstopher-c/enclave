"""La voix du harnais : un message `system` court, préfixé `[harness]`. Jamais `user`, jamais dans un résultat d'outil.

Le gabarit n'accepte un `system` qu'en tête de conversation : `forme_messages.un_seul_systeme` le rend `user` à la
frontière moteur, avec son préfixe. Le modèle le reconnaît ainsi comme la voix du harnais, pas celle de Chris.
"""

from __future__ import annotations

from loguru import logger

from backend.inference.engines_adapters.contrat import MessageChat

PREFIXE = "[harness]"


def message(texte: str) -> MessageChat:
    """Message du harnais. Le préfixe est ajouté une seule fois, même si le texte le porte déjà."""
    corps = texte.strip()
    if not corps.startswith(PREFIXE):
        corps = f"{PREFIXE} {corps}"
    return MessageChat(role="system", content=corps)


def avis_fond(conversation_id: str) -> list[MessageChat]:
    """Avis des commandes de fond terminées, glissés au début du tour. Vide tant que le module n'existe pas."""
    try:
        from backend.commandes_fond.registre import avis_en_attente
    except ImportError:
        return []
    try:
        avis = avis_en_attente(conversation_id) or []
    except Exception as exc:  # noqa: BLE001 — un avis illisible ne doit jamais casser le tour
        logger.warning("Avis de commandes de fond illisibles ({}) : ignorés.", exc)
        return []
    return [message(str(texte)) for texte in avis]
