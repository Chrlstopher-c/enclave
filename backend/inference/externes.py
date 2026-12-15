"""Appels d'outils délégués ou externes : le tour suspendu attend le résultat posté par Noctis.

Registre en mémoire du processus, comme `chat/annulation.py` : la route qui pose le résultat et la génération qui
attend sont deux requêtes distinctes, sur la même boucle d'événements. Clé : (conversation_id, appel_id). Un appel
résolu sort des appels ouverts ; son identifiant reste dans `_resolus`, pour qu'une seconde réponse soit un 409.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from loguru import logger

TEXTE_ANNULATION = "Interrupted by Chris."


class AppelInconnu(Exception):
    """Aucun appel ouvert ne porte cet identifiant sur cette conversation."""


class AppelDejaResolu(Exception):
    """L'appel existait mais son résultat a déjà été posté."""


@dataclass(slots=True)
class _Ouvert:
    outil: str
    nom_public: str
    arguments: Any
    futur: asyncio.Future[tuple[str, bool]]


@dataclass(slots=True)
class Configuration:
    """Outils que Noctis exécute pour une conversation : délégués (noms internes) et définitions externes."""

    delegues: frozenset[str] = field(default_factory=frozenset)
    definitions: list[dict[str, Any]] = field(default_factory=list)
    environnement: dict[str, str] | None = None


_ouverts: dict[tuple[str, str], _Ouvert] = {}
_resolus: set[tuple[str, str]] = set()
_configurations: dict[str, Configuration] = {}


def definir(conversation_id: str, delegues: list[str], definitions: list[dict[str, Any]],
            environnement: dict[str, str] | None = None) -> None:
    """Pose la configuration des outils externes d'une conversation. Remplacée en bloc, ordre conservé."""
    _configurations[conversation_id] = Configuration(delegues=frozenset(delegues), definitions=list(definitions),
                                                     environnement=environnement)


def configuration(conversation_id: str) -> Configuration:
    """Configuration de la conversation ; vide si rien n'a été déclaré."""
    return _configurations.get(conversation_id, Configuration())


def est_externe(conversation_id: str, nom: str) -> bool:
    """L'appel doit-il être suspendu et confié à Noctis (outil délégué ou défini à l'extérieur) ?"""
    config = configuration(conversation_id)
    return nom in config.delegues or any(d["nom"] == nom for d in config.definitions)


def definitions_moteur(conversation_id: str | None) -> list[dict[str, Any]]:
    """Définitions externes publiées au modèle, dans l'ordre déclaré. Aucune sans conversation."""
    if conversation_id is None:
        return []
    return [{"type": "function", "function": {"name": d["nom"], "description": d["description"],
                                              "parameters": d["parametres"]}}
            for d in configuration(conversation_id).definitions]


def ouvrir(conversation_id: str, appel_id: str, outil: str, nom_public: str,
           arguments: Any) -> asyncio.Future[tuple[str, bool]]:
    """Enregistre l'appel AVANT que son événement parte : un résultat posté aussitôt ne peut pas manquer l'appel."""
    futur: asyncio.Future[tuple[str, bool]] = asyncio.get_running_loop().create_future()
    _ouverts[(conversation_id, appel_id)] = _Ouvert(outil, nom_public, arguments, futur)
    logger.info("Appel externe {} ouvert sur {}", nom_public, conversation_id)
    return futur


async def attendre(conversation_id: str, appel_id: str, futur: asyncio.Future[tuple[str, bool]]) -> tuple[str, bool]:
    """Attend le résultat d'un appel ouvert. Rend (texte, succès) ; l'annulation le rend en échec."""
    try:
        return await futur
    finally:
        _ouverts.pop((conversation_id, appel_id), None)


async def suspendre(conversation_id: str, appel_id: str, outil: str, nom_public: str,
                    arguments: Any) -> tuple[str, bool]:
    """Ouvre l'appel et attend le résultat posté. Rend (texte, succès) ; l'annulation le rend en échec."""
    futur = ouvrir(conversation_id, appel_id, outil, nom_public, arguments)
    return await attendre(conversation_id, appel_id, futur)


def resoudre(conversation_id: str, appel_id: str, etat: str, sortie: str) -> None:
    """Pose le résultat d'un appel ouvert. Lève `AppelInconnu` (404) ou `AppelDejaResolu` (409)."""
    cle = (conversation_id, appel_id)
    ouvert = _ouverts.pop(cle, None)
    if ouvert is None:
        if cle in _resolus:
            raise AppelDejaResolu(appel_id)
        raise AppelInconnu(appel_id)
    _resolus.add(cle)
    ouvert.futur.set_result(_issue(etat, sortie))


def _issue(etat: str, sortie: str) -> tuple[str, bool]:
    """Texte rendu au modèle et succès, selon l'état posté par Noctis."""
    if etat == "ok":
        return sortie, True
    if etat == "refus":
        return f"Refused by Chris: {sortie}", False
    return sortie, False


def annuler_tout(conversation_id: str) -> int:
    """Résout en échec tout appel ouvert de la conversation : l'annulation ferme le tour sans attendre Noctis."""
    ouverts = [appel_id for (conv, appel_id) in _ouverts if conv == conversation_id]
    for appel_id in ouverts:
        resoudre(conversation_id, appel_id, "echec", TEXTE_ANNULATION)
    return len(ouverts)


def lister(conversation_id: str) -> list[dict[str, Any]]:
    """Appels encore ouverts de la conversation, dans l'ordre où ils se sont ouverts."""
    return [{"appel_id": appel_id, "outil": ouvert.outil, "nom_public": ouvert.nom_public,
             "arguments": ouvert.arguments}
            for (conv, appel_id), ouvert in _ouverts.items() if conv == conversation_id]
