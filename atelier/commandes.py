"""Commandes `run_command` de l'atelier : lancées, lues en flux, bornées dans le temps, arrêtables.

Chaque commande vit dans le registre commun des processus de fond (`processus.py`), avec sa paire de
journaux — sortie et erreur séparées, comme le contrat de résultat les rend. Le backend ne garde aucun
état d'exécution : il relit les journaux à partir d'une position (`lire`). Le chronomètre `timeout_s` est
ici, dans l'atelier, pour qu'une commande mise en fond reste bornée même quand plus aucun backend ne l'attend.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from loguru import logger

import processus
from processus import PREFIXE_COMMANDE, ProcessusFond

OCTETS_PAR_LECTURE = 65_536
DUREE_CONSERVEE_S = 600.0
MOTIF_TIMEOUT = "timeout"
MOTIF_ARRET = "arret"


def _dossier_journaux() -> Path:
    return processus.DOSSIER_JOURNAUX / "commandes"


def _commande(dossier: Path, identifiant: str) -> ProcessusFond:
    p = processus.obtenir(dossier, identifiant) if identifiant.startswith(PREFIXE_COMMANDE) else None
    if p is None:
        raise KeyError(identifiant)
    return p


def _expirer(p: ProcessusFond) -> None:
    """Le chronomètre a sonné : si la commande tourne encore, son groupe tombe avec le motif `timeout`."""
    if p.vivant():
        p.motif = MOTIF_TIMEOUT
        logger.warning("commande {} dépasse son délai : arrêt du groupe", p.nom)
        processus.tuer_groupe(p, processus.DELAI_ARRET_COMMANDE_S)


def lancer_commande(dossier: Path, identifiant: str, commande: str, timeout_s: int) -> dict[str, Any]:
    """Lance `commande` détachée, avec son chronomètre. Lève ValueError si le lancement est refusé."""
    processus.elaguer_termines(PREFIXE_COMMANDE, DUREE_CONSERVEE_S)
    journaux = _dossier_journaux()
    journaux.mkdir(parents=True, exist_ok=True)
    p = processus.lancer_detache(dossier, identifiant, commande, journaux / f"{identifiant}.out",
                                 journaux / f"{identifiant}.err")
    minuteur = threading.Timer(timeout_s, _expirer, args=(p,))
    minuteur.daemon = True
    p.echeance = minuteur
    minuteur.start()
    logger.info("commande {} lancée dans {} (délai {} s)", identifiant, dossier.name, timeout_s)
    return lire(dossier, identifiant, 0, 0)


def _octets_incomplets(brut: bytes) -> int:
    """Nombre d'octets finaux d'un caractère UTF-8 coupé par la fin de lecture : repoussés à la lecture suivante."""
    for recul in range(1, min(4, len(brut)) + 1):
        octet = brut[-recul]
        if octet & 0b1100_0000 == 0b1000_0000:
            continue
        longueur = 2 if octet & 0b1110_0000 == 0b1100_0000 else 3 if octet & 0b1111_0000 == 0b1110_0000 else (
            4 if octet & 0b1111_1000 == 0b1111_0000 else 1)
        return recul if recul < longueur else 0
    return 0


def _lire_depuis(chemin: Path, position: int) -> tuple[str, int]:
    """Texte ajouté depuis `position` (borné par `OCTETS_PAR_LECTURE`) et la nouvelle position."""
    try:
        with chemin.open("rb") as fichier:
            fichier.seek(position)
            brut = fichier.read(OCTETS_PAR_LECTURE)
    except OSError as exc:
        logger.warning("Journal de commande illisible {} : {}", chemin, exc)
        return "", position
    complet = len(brut) - _octets_incomplets(brut)
    return brut[:complet].decode("utf-8", "replace"), position + complet


def lire(dossier: Path, identifiant: str, pos_out: int, pos_err: int) -> dict[str, Any]:
    """État de la commande et sortie ajoutée depuis les positions données. Lève KeyError si inconnue."""
    p = _commande(dossier, identifiant)
    vivant = p.vivant()
    if not vivant and p.echeance is not None:
        p.echeance.cancel()
    sortie, pos_out = _lire_depuis(p.journal, pos_out)
    erreur, pos_err = _lire_depuis(p.erreur, pos_err) if p.erreur is not None else ("", pos_err)
    return {
        "vivant": vivant,
        "code_retour": p.proc.poll(),
        "motif": p.motif,
        "sortie": sortie,
        "erreur": erreur,
        "pos_out": pos_out,
        "pos_err": pos_err,
        "duree_s": round(time.monotonic() - p.debut, 2),
        "fichier_sortie": str(p.journal),
        "fichier_erreur": str(p.erreur) if p.erreur is not None else "",
    }


def arreter_commande(dossier: Path, identifiant: str, pos_out: int, pos_err: int) -> dict[str, Any]:
    """Tue le GROUPE de la commande (enfants compris) et rend son état. Lève KeyError si inconnue."""
    p = _commande(dossier, identifiant)
    if p.vivant():
        p.motif = MOTIF_ARRET
        logger.info("arrêt de la commande {} demandé", identifiant)
        processus.tuer_groupe(p, processus.DELAI_ARRET_COMMANDE_S)
    return lire(dossier, identifiant, pos_out, pos_err)
