"""Outil `chercher_outil` (`tool_search`) — trouve les outils différés, rend leur schéma, et les déclare.

Le modèle ne voit au départ que les outils courants. Pour un besoin rare, il cherche par mots-clés : le
résultat donne le nom public, la description et le schéma exact, et l'outil devient appelable dans la
conversation. Les outils trouvés sont lus dans le registre au moment de l'appel (import tardif : le registre
importe ce module).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from loguru import logger

from backend.outils.contrat import ContexteExecution, DescriptionOutil, Outil
from backend.outils.differes import devoiler
from backend.outils.noms_publics import PUBLIC, publier_outils

NOM = "chercher_outil"
TOUS = frozenset({"*", "all", "tous"})

DESCRIPTION = DescriptionOutil(
    nom=NOM,
    description=(
        "Looks up tools that are not declared up front (deferred tools) by keywords matched against their names "
        "and descriptions, and returns each match with its exact parameter schema. A tool found this way is "
        "callable in this conversation from then on. Use it before saying a capability is missing; pass `*` to "
        "list every deferred tool."
    ),
    parametres={
        "type": "object",
        "properties": {
            "requete": {
                "type": "string",
                "description": "Keywords to look for, e.g. `delegate haiku`, `artifact`, `mcp`. `*` lists all.",
            },
        },
        "required": ["requete"],
    },
    alias={"query": "requete", "q": "requete", "search": "requete", "mots": "requete"},
)


def _correspond(mots: list[str], nom_public: str, description: str) -> bool:
    cible = f"{nom_public} {description}".lower()
    return any(mot in cible for mot in mots)


def _selection(requete: str, candidats: Mapping[str, Outil]) -> list[str]:
    """Noms internes des outils différés correspondant à la requête, dans l'ordre du registre."""
    mots = [m for m in requete.lower().split() if m]
    if not mots or set(mots) & TOUS:
        return list(candidats)
    return [
        nom for nom, outil in candidats.items()
        if _correspond(mots, PUBLIC.get(nom, nom), outil.description.description)
    ]


def _fiche(outil: Outil) -> str:
    publie = publier_outils([outil.description.vers_format_moteur()]) or []
    fonction: dict[str, Any] = publie[0]["function"]
    parametres = json.dumps(fonction.get("parameters", {}), ensure_ascii=False)
    return f"{fonction['name']}\n  {fonction.get('description', '')}\n  parameters: {parametres}"


def chercher(requete: str, candidats: Mapping[str, Outil], conversation_id: str) -> str:
    """Texte rendu au modèle : les fiches trouvées, et la révélation de ces outils pour la conversation."""
    trouves = _selection(requete, candidats)
    if not trouves:
        logger.info("chercher_outil : aucun outil différé pour {!r}", requete)
        return f'No deferred tool matches "{requete}". Deferred tools: {", ".join(PUBLIC.get(n, n) for n in candidats)}.'
    devoiler(conversation_id, trouves)
    fiches = "\n\n".join(_fiche(candidats[nom]) for nom in trouves)
    return f'Deferred tools matching "{requete}" (now callable in this conversation):\n\n{fiches}'


async def _executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    from backend.outils.registre import differes_cherchables

    requete = str(arguments.get("requete", "")).strip()
    return chercher(requete or "*", differes_cherchables(), contexte.conversation_id)


OUTIL = Outil(description=DESCRIPTION, executer=_executer)

__all__ = ["DESCRIPTION", "NOM", "OUTIL", "chercher"]
