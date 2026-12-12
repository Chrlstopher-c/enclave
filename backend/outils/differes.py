"""Outils différés : absents de la liste déclarée au modèle, révélés par `chercher_outil` pour une conversation.

Un outil rare (délégation, serveurs MCP) coûte son schéma à chaque tour, même quand
personne ne l'emploie. Il ne se déclare donc qu'après une recherche : la conversation qui l'a trouvé le
garde, les autres ne le voient pas. L'exécution reste ouverte : un appel à un outil différé passe toujours.
"""

from __future__ import annotations

from collections.abc import Iterable

# Délégation (`delegate_*`) seulement : les outils MCP sont chargés d'office (un modèle qui les découvre
# par `tool_search` hésite ensuite à les appeler en boucle).
DIFFERES: frozenset[str] = frozenset({"confier_a_haiku", "deleguer_code"})

_DEVOILES: dict[str, set[str]] = {}


def devoiler(conversation_id: str, noms: Iterable[str]) -> None:
    """Déclare ces outils différés pour cette conversation, jusqu'à la fin du processus."""
    _DEVOILES.setdefault(conversation_id, set()).update(set(noms) & DIFFERES)


def devoiles(conversation_id: str | None) -> frozenset[str]:
    """Outils différés déjà révélés pour cette conversation. Vide sans identifiant de conversation."""
    if conversation_id is None:
        return frozenset()
    return frozenset(_DEVOILES.get(conversation_id, set()))


__all__ = ["DIFFERES", "devoiler", "devoiles"]
