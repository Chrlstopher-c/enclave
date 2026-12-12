"""Préfixe du tour suivant : les messages EXACTS du tour précédent, relus tels quels par le moteur.

Le moteur garde en cache ce qu'il a lu à la fin d'un tour. Reconstruire ce tour depuis son texte (outils aplatis,
sorties résumées, appels absents) donnait au tour suivant un préfixe différent : llama.cpp relisait 4 000 à
15 000 tokens au premier appel de chaque nouveau message. Ici, le message assistant porte à côté de son texte les
messages que `inference` a envoyés pour son dernier appel, suivis de sa réponse (table `chat_modeles_tour`).

Le préfixe n'est repris que s'il vaut pour ce tour : même racine de conversation (rien n'a été effacé ni tronqué
devant), même système qu'aujourd'hui, aucune compaction active sur la branche. Sinon, ou sans ligne stockée
(conversations anciennes), la reconstruction depuis le texte s'applique comme avant.
"""

from __future__ import annotations

import json
from typing import Any

from loguru import logger
from pydantic import BaseModel

from backend.chat import depot
from backend.chat.modeles import MessageChat
from backend.core import execute, fetch_one, maintenant


class _LigneTour(BaseModel):
    racine_id: str
    messages: str


def enregistrer(conversation_id: str, message_id: str, messages: list[dict[str, Any]]) -> None:
    """Stocke les messages exacts du tour de `message_id`. Un échec est journalisé : la réponse reste écrite."""
    try:
        racine = depot.chemin_jusqua(conversation_id, message_id)[0].id
        execute(
            "INSERT OR REPLACE INTO chat_modeles_tour (message_id, racine_id, messages, cree_le) VALUES (?, ?, ?, ?)",
            (message_id, racine, json.dumps(messages, ensure_ascii=False), maintenant()),
        )
    except Exception as exc:  # noqa: BLE001 — le préfixe stocké est un gain, jamais une condition de réponse
        logger.error("Messages du tour non stockés pour {} : {}", message_id, exc)


def _lire(message_id: str) -> _LigneTour | None:
    try:
        return fetch_one(_LigneTour, "SELECT racine_id, messages FROM chat_modeles_tour WHERE message_id = ?",
                         (message_id,))
    except Exception as exc:  # noqa: BLE001 — une lecture ratée reconstruit le tour, comme avant
        logger.error("Messages du tour illisibles pour {} : {}", message_id, exc)
        return None


def prefixe_stocke(
    conversation_id: str, historique: list[MessageChat], entete: str,
) -> tuple[list[dict[str, Any]] | None, list[MessageChat]]:
    """Messages du tour précédent et suite à reconstruire, ou `(None, historique)` si le préfixe ne vaut pas.

    Le préfixe est celui du DERNIER message assistant de l'historique ; les messages qui le suivent (la suite)
    sont reconstruits comme d'habitude. Pas de suite, pas de préfixe : il faut un message à envoyer.
    """
    indices = [rang for rang, message in enumerate(historique) if message.role == "assistant"]
    if not indices or indices[-1] == len(historique) - 1:
        return None, historique
    ligne = _lire(historique[indices[-1]].id)
    if ligne is None:
        return None, historique
    precedent: list[dict[str, Any]] = json.loads(ligne.messages)
    if not _valide(conversation_id, historique, ligne, precedent, entete):
        return None, historique
    return precedent, historique[indices[-1] + 1:]


def _valide(
    conversation_id: str, historique: list[MessageChat], ligne: _LigneTour,
    precedent: list[dict[str, Any]], entete: str,
) -> bool:
    systeme = precedent[0].get("content", "") if precedent and precedent[0].get("role") == "system" else ""
    attendu = entete if entete.strip() else ""
    return (
        ligne.racine_id == historique[0].id
        and systeme == attendu
        and depot.lire_compaction_active(conversation_id, {message.id for message in historique}) is None
    )
