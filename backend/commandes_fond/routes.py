"""Routes des commandes longues : lister celles d'une conversation, passer en fond, arrêter.

`/fond` rend la main au tour qui attend la commande ; `/arreter` tue le GROUPE de processus dans l'atelier.
"""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from backend.commandes_fond import atelier, registre
from backend.commandes_fond.atelier import AtelierCommandeInjoignable
from backend.commandes_fond.modeles import CommandeReponse
from backend.commandes_fond.registre import SuiviCommande

routeur = APIRouter(prefix="/commandes", tags=["commandes-fond"])

_EN_COURS = ("en_cours", "en_fond")


def _reponse(suivi: SuiviCommande) -> CommandeReponse:
    return CommandeReponse(commande_id=suivi.commande_id, conversation_id=suivi.conversation_id,
                           appel_id=suivi.appel_id, commande=suivi.commande, etat=suivi.etat, code=suivi.code,
                           depuis_s=round(time.monotonic() - suivi.debut, 1))


def _trouver(commande_id: str) -> SuiviCommande:
    suivi = registre.obtenir(commande_id)
    if suivi is None:
        raise HTTPException(status_code=404, detail=f"Unknown command {commande_id}.")
    return suivi


@routeur.get("", response_model=list[CommandeReponse])
async def lister_commandes(conversation_id: str = Query(min_length=1)) -> list[CommandeReponse]:
    return [_reponse(s) for s in registre.lister(conversation_id)]


@routeur.post("/{commande_id}/fond", response_model=CommandeReponse)
async def passer_en_fond(commande_id: str) -> CommandeReponse:
    suivi = _trouver(commande_id)
    if suivi.etat != "en_cours":
        raise HTTPException(status_code=409, detail=f"Command {commande_id} is {suivi.etat}, not running.")
    registre.passer_en_fond(suivi)
    return _reponse(suivi)


@routeur.post("/{commande_id}/arreter", response_model=CommandeReponse)
async def arreter_commande(commande_id: str) -> CommandeReponse:
    suivi = _trouver(commande_id)
    if suivi.etat not in _EN_COURS:
        raise HTTPException(status_code=409, detail=f"Command {commande_id} is already {suivi.etat}.")
    try:
        await asyncio.to_thread(atelier.arreter, suivi.cible, suivi.commande_id, 0, 0)
    except AtelierCommandeInjoignable as exc:
        logger.error("Arrêt de {} impossible : {}", commande_id, exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    suivi.etat = "arretee"
    return _reponse(suivi)
