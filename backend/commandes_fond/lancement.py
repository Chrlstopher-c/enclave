"""Lancer une commande `run_command` et la suivre : le tour attend au plus `FOND_AUTO_S`, la commande continue au-delà.

Le tour qui appelle l'outil n'attend que jusqu'au passage en fond (automatique à `FOND_AUTO_S`, ou demandé par la
route `/fond`). La tâche de suivi, elle, vit jusqu'à la fin de la commande : c'est elle qui dépose l'avis.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from loguru import logger

from backend.commandes_fond import atelier, emission, registre, suivi
from backend.commandes_fond.atelier import AtelierCommandeInjoignable, RefusCommande
from backend.commandes_fond.emission import emettre
from backend.commandes_fond.modeles import Cible, EvenementCommandeFond, ResultatCommande
from backend.commandes_fond.registre import SuiviCommande


def _journaliser(tache: asyncio.Task[ResultatCommande]) -> None:
    if not tache.cancelled() and tache.exception() is not None:
        logger.error("Suivi de commande terminé sur une erreur : {}", tache.exception())


def _encore_en_fond(suivi_: SuiviCommande) -> ResultatCommande:
    return ResultatCommande(
        commande_id=suivi_.commande_id, etat="en_fond", code_retour=None, motif=None, sortie="", erreur="",
        duree_s=round(time.monotonic() - suivi_.debut, 2), fichier_sortie="", fichier_erreur="",
    )


async def lancer_et_suivre(conversation_id: str, appel_id: str, cible: Cible, commande: str, timeout_s: int,
                           complement: Callable[[], str], en_fond: bool = False) -> ResultatCommande:
    """Lance `commande` dans l'atelier et rend son résultat, ou l'état `en_fond` si elle dépasse le seuil.

    Lève `AtelierCommandeInjoignable` ou `RefusCommande` si l'atelier ne l'a pas lancée.
    """
    suivi_ = registre.creer(conversation_id, appel_id, commande, cible)
    publieur = emission.diffusion_de(conversation_id)
    try:
        await asyncio.to_thread(atelier.lancer, cible, suivi_.commande_id, commande, timeout_s)
    except (AtelierCommandeInjoignable, RefusCommande):
        registre.oublier(suivi_.commande_id)
        raise
    await emettre(publieur, EvenementCommandeFond(commande_id=suivi_.commande_id, appel_id=appel_id,
                                                  etat="en_cours"))
    if en_fond:
        registre.passer_en_fond(suivi_)
    tache = asyncio.create_task(suivi.boucle(suivi_, publieur, complement))
    tache.add_done_callback(_journaliser)
    attente_fond = asyncio.create_task(suivi_.fond.wait())
    try:
        await asyncio.wait({tache, attente_fond}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        attente_fond.cancel()
    return tache.result() if tache.done() else _encore_en_fond(suivi_)
