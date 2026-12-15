"""Routes des outils délégués et externes d'une conversation (contrat `controle/contrat/outils-externes.md`).

Sans préfixe : `routes.py` l'inclut dans son propre routeur, qui applique `/chat`.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field

from backend.chat import depot
from backend.inference import externes
from backend.outils import registre

routeur = APIRouter(tags=["chat"])


class DefinitionExterne(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nom: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1)
    parametres: dict[str, Any]


class EnvironnementExterne(BaseModel):
    """Dossier réel de la session sur la machine de Chris, et son état git tel que Noctis le lit."""

    model_config = ConfigDict(extra="forbid")

    dossier: str = Field(min_length=1)
    git: str = Field(min_length=1)


class OutilsExternes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    delegues: list[str] = Field(default_factory=list)
    definitions: list[DefinitionExterne] = Field(default_factory=list)
    environnement: EnvironnementExterne | None = None


class ResultatAppel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    etat: Literal["ok", "echec", "refus"]
    sortie: str


def _noms_internes() -> set[str]:
    return {outil.nom for outil in registre.disponibles()}


def _vue(conversation_id: str) -> dict[str, Any]:
    document = depot.lire_outils_externes(conversation_id)
    return {"delegues": sorted(document["delegues"]), "definitions": document["definitions"]}


@routeur.patch("/conversations/{conversation_id}/outils_externes")
async def definir_outils_externes(conversation_id: str, corps: OutilsExternes) -> dict[str, Any]:
    """Déclare les outils délégués (noms internes connus du registre) et les définitions externes, en base."""
    inconnus = sorted(set(corps.delegues) - _noms_internes())
    if inconnus:
        raise HTTPException(status_code=422, detail=f"Outils délégués inconnus : {', '.join(inconnus)}.")
    definitions = [d.model_dump() for d in corps.definitions]
    environnement = corps.environnement.model_dump() if corps.environnement is not None else None
    depot.ecrire_outils_externes(conversation_id, corps.delegues, definitions, environnement)
    externes.definir(conversation_id, corps.delegues, definitions, environnement)
    return _vue(conversation_id)


@routeur.get("/conversations/{conversation_id}/outils_externes")
async def lire_outils_externes(conversation_id: str) -> dict[str, Any]:
    """Outils délégués et définitions externes déclarés pour la conversation."""
    return _vue(conversation_id)


@routeur.post("/conversations/{conversation_id}/appels/{appel_id}")
async def repondre_appel(conversation_id: str, appel_id: str, corps: ResultatAppel) -> dict[str, str]:
    """Pose le résultat d'un appel ouvert : 404 s'il n'existe pas, 409 s'il est déjà résolu."""
    try:
        externes.resoudre(conversation_id, appel_id, corps.etat, corps.sortie)
    except externes.AppelInconnu as exc:
        raise HTTPException(status_code=404, detail="Appel inconnu ou fermé.") from exc
    except externes.AppelDejaResolu as exc:
        logger.warning("Appel {} déjà résolu sur {}", appel_id, conversation_id)
        raise HTTPException(status_code=409, detail="Appel déjà résolu.") from exc
    return {"appel_id": appel_id}


@routeur.get("/conversations/{conversation_id}/appels_en_attente")
async def appels_en_attente(conversation_id: str) -> dict[str, list[dict[str, Any]]]:
    """Appels externes encore ouverts : ce que Noctis doit exécuter, dans l'ordre d'ouverture."""
    return {"appels": externes.lister(conversation_id)}
