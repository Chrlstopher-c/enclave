"""Suivi d'une commande : lecture incrémentale de l'atelier, événements SSE, passage en fond, avis de fin.

La boucle tourne dans sa propre tâche asyncio : quand le tour qui l'a lancée rend la main (passage en fond),
elle continue jusqu'à la fin de la commande, puis dépose l'avis pour la conversation.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from loguru import logger

from backend.commandes_fond import atelier, registre
from backend.commandes_fond.atelier import AtelierCommandeInjoignable
from backend.commandes_fond.emission import Publieur, emettre
from backend.commandes_fond.modeles import EvenementCommandeFond, ResultatCommande
from backend.commandes_fond.registre import SuiviCommande
from backend.commandes_fond.rendu import code_affiche, formater_avis

POLL_S = 0.5
FOND_AUTO_S = 60.0
LIMITE_CUMUL = 1_000_000
MOTIFS_ARRET = ("arret", "timeout")
PERDUE = "The workshop stopped answering: the state of this command is unknown."


@dataclass
class _Tampon:
    """Ce que la boucle a lu de l'atelier jusqu'ici. Le cumul sert au compte rendu final."""

    sortie: str = ""
    erreur: str = ""
    pos_out: int = 0
    pos_err: int = 0
    vivant: bool = True
    code_retour: int | None = None
    motif: str | None = None
    duree_s: float = 0.0
    fichier_sortie: str = ""
    fichier_erreur: str = ""
    perdue: bool = False

    def absorber(self, donnees: dict[str, Any]) -> str:
        """Ajoute le morceau reçu au cumul et rend le texte NOUVEAU (sortie puis erreur) pour l'émission."""
        morceau_out = str(donnees["sortie"])
        morceau_err = str(donnees["erreur"])
        if len(self.sortie) < LIMITE_CUMUL:
            self.sortie += morceau_out
        if len(self.erreur) < LIMITE_CUMUL:
            self.erreur += morceau_err
        self.pos_out = int(donnees["pos_out"])
        self.pos_err = int(donnees["pos_err"])
        self.vivant = bool(donnees["vivant"])
        self.code_retour = donnees["code_retour"]
        self.motif = donnees["motif"]
        self.duree_s = float(donnees["duree_s"])
        self.fichier_sortie = str(donnees["fichier_sortie"])
        self.fichier_erreur = str(donnees["fichier_erreur"])
        return morceau_out + morceau_err


def _evenement(suivi: SuiviCommande, sortie: str, code: int | None) -> EvenementCommandeFond:
    return EvenementCommandeFond(commande_id=suivi.commande_id, appel_id=suivi.appel_id, etat=suivi.etat,
                                 sortie=sortie, code=code)


async def _suivre(suivi: SuiviCommande, tampon: _Tampon, publieur: Publieur | None) -> None:
    """Lit l'atelier jusqu'à la fin de la commande ET de ses journaux. Passe en fond au seuil."""
    annonce_fond = False
    while True:
        donnees = await asyncio.to_thread(atelier.lire, suivi.cible, suivi.commande_id, tampon.pos_out,
                                          tampon.pos_err)
        nouveau = tampon.absorber(donnees)
        if nouveau:
            await emettre(publieur, _evenement(suivi, nouveau, None))
        if tampon.vivant and time.monotonic() - suivi.debut > FOND_AUTO_S:
            registre.passer_en_fond(suivi)
        if suivi.etat == "en_fond" and not annonce_fond:
            annonce_fond = True
            await emettre(publieur, _evenement(suivi, "", None))
        if not tampon.vivant and not nouveau:
            return
        if not nouveau:
            await asyncio.sleep(POLL_S)


async def _complement(fonction: Callable[[], str]) -> str:
    try:
        return await asyncio.to_thread(fonction)
    except Exception as exc:
        logger.error("Complément de fin de commande en échec : {}", exc)
        return ""


async def _conclure(suivi: SuiviCommande, tampon: _Tampon, publieur: Publieur | None,
                    complement: Callable[[], str]) -> ResultatCommande:
    etait_en_fond = suivi.fond.is_set()
    suivi.code = code_affiche(tampon.code_retour, tampon.motif)
    suivi.etat = "arretee" if tampon.motif in MOTIFS_ARRET else "terminee"
    await emettre(publieur, _evenement(suivi, "", suivi.code))
    texte_perdu = PERDUE if tampon.perdue else ""
    resultat = ResultatCommande(
        commande_id=suivi.commande_id, etat=suivi.etat, code_retour=tampon.code_retour, motif=tampon.motif,
        sortie=tampon.sortie, erreur=tampon.erreur, duree_s=tampon.duree_s,
        fichier_sortie=tampon.fichier_sortie, fichier_erreur=tampon.fichier_erreur,
        complement="\n".join(x for x in (texte_perdu, await _complement(complement)) if x),
    )
    if etait_en_fond:
        registre.ajouter_avis(suivi.conversation_id, formater_avis(resultat))
    logger.info("commande {} finie : etat {}, code {}", suivi.commande_id, suivi.etat, suivi.code)
    return resultat


async def boucle(suivi: SuiviCommande, publieur: Publieur | None,
                 complement: Callable[[], str]) -> ResultatCommande:
    """Suit la commande jusqu'à sa fin et rend son résultat.

    Une panne de l'atelier en cours de route la marque perdue, sans rien inventer sur son issue.
    """
    tampon = _Tampon()
    try:
        await _suivre(suivi, tampon, publieur)
    except AtelierCommandeInjoignable as exc:
        logger.error("Suivi de la commande {} interrompu : {}", suivi.commande_id, exc)
        tampon.perdue = True
        tampon.vivant = False
    return await _conclure(suivi, tampon, publieur, complement)
