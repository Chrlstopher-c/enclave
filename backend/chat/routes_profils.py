"""Routes des profils de conversation. Montées par `routes.py`, sous `/chat`."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import ParamSpec, TypeVar

from fastapi import APIRouter, HTTPException, status
from loguru import logger

from backend.chat import depot, profils
from backend.chat.profils import EditionProfil, LiaisonProfil, Profil
from backend.core import EchoHubError

routeur = APIRouter(tags=["chat"])

_P = ParamSpec("_P")
_R = TypeVar("_R")


def _traduire_erreurs(fonction: Callable[_P, Awaitable[_R]]) -> Callable[_P, Awaitable[_R]]:
    """Convertit les erreurs métier en réponses HTTP, en préservant la signature vue par FastAPI."""

    @wraps(fonction)
    async def enveloppe(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        try:
            return await fonction(*args, **kwargs)
        except EchoHubError as exc:
            logger.warning("{} : {}", fonction.__name__, exc)
            raise HTTPException(status_code=exc.statut_http, detail=exc.to_dict()) from exc

    return enveloppe


def profil_existant(profil_id: str) -> Profil:
    """Le profil, ou un 404 lisible : jamais une conversation liée à un profil qui n'existe pas."""
    profil = profils.lire(profil_id)
    if profil is None:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    return profil


@routeur.get("/profils", response_model=list[Profil])
@_traduire_erreurs
async def lister_profils() -> list[Profil]:
    return profils.lister()


@routeur.post("/profils", response_model=Profil, status_code=status.HTTP_201_CREATED)
@_traduire_erreurs
async def creer_profil(corps: EditionProfil) -> Profil:
    return profils.creer(corps)


@routeur.patch("/profils/{profil_id}", response_model=Profil)
@_traduire_erreurs
async def modifier_profil(profil_id: str, corps: EditionProfil) -> Profil:
    """Remplace le profil ; ses conversations liées suivent dès leur tour suivant."""
    profil = profils.modifier(profil_id, corps)
    if profil is None:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    return profil


@routeur.delete("/profils/{profil_id}")
@_traduire_erreurs
async def supprimer_profil(profil_id: str) -> dict[str, bool]:
    """Supprime le profil ; ses conversations gardent les valeurs copiées au moment du choix."""
    existants = profils.lister()
    if all(p.id != profil_id for p in existants):
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    if len(existants) == 1:
        raise HTTPException(status_code=409, detail="Impossible de supprimer le dernier profil.")
    profils.supprimer(profil_id)
    return {"supprime": True}


@routeur.get("/conversations/{conversation_id}/profil", response_model=LiaisonProfil)
@_traduire_erreurs
async def lire_profil_conversation(conversation_id: str) -> LiaisonProfil:
    depot.exiger_conversation(conversation_id)
    reglages = depot.lire_reglages(conversation_id)
    lie = reglages.profil_id if reglages.profil_id and profils.lire(reglages.profil_id) else None
    return LiaisonProfil(profil_id=lie)


@routeur.patch("/conversations/{conversation_id}/profil", response_model=LiaisonProfil)
@_traduire_erreurs
async def choisir_profil(conversation_id: str, corps: LiaisonProfil) -> LiaisonProfil:
    """Lie la conversation à un profil (ou l'en détache avec `null`) ; pris en compte au tour suivant."""
    depot.exiger_conversation(conversation_id)
    profil = None if corps.profil_id is None else profil_existant(corps.profil_id)
    ecrits = depot.ecrire_reglages(conversation_id, profils.lier(depot.lire_reglages(conversation_id), profil))
    logger.info("Conversation {} : profil {}", conversation_id, profil.nom if profil else "aucun")
    return LiaisonProfil(profil_id=ecrits.profil_id)
