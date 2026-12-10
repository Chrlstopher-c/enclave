"""Registre des processus de fond de l'atelier — serveurs de dev ET commandes passées en fond.

Un seul gestionnaire pour deux usages : `serveur_fond` (processus nommé, qui vit longtemps) et les
commandes `run_command` qui dépassent le seuil de fond (`commandes.py`). Les deux sont détachés dans
leur propre groupe de processus, et un arrêt tue le GROUPE entier, enfants compris.

Bornes : `MAX_PAR_DOSSIER` processus vivants par dossier de travail, journal relu en queue seulement.
L'état est en mémoire : un redémarrage de l'atelier tue les processus de toute façon, rien à persister.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loguru import logger

DOSSIER_JOURNAUX = Path("/tmp/echohub-processus")
MAX_PAR_DOSSIER = 5
LIGNES_JOURNAL_MAX = 400
PREFIXE_COMMANDE = "cmd_"
DELAI_ARRET_SERVEUR_S = 5.0
DELAI_ARRET_COMMANDE_S = 0.5


@dataclass
class ProcessusFond:
    nom: str
    dossier: Path
    commande: str
    proc: subprocess.Popen[bytes]
    journal: Path
    debut: float
    erreur: Path | None = None
    motif: str | None = None
    echeance: threading.Timer | None = None

    def vivant(self) -> bool:
        return self.proc.poll() is None


_PROCESSUS: dict[tuple[str, str], ProcessusFond] = {}
_VERROU = threading.RLock()


def _cle(dossier: Path, nom: str) -> tuple[str, str]:
    return (str(dossier), nom)


def obtenir(dossier: Path, nom: str) -> ProcessusFond | None:
    return _PROCESSUS.get(_cle(dossier, nom))


def _vivants_du_dossier(dossier: Path) -> list[ProcessusFond]:
    return [p for p in _PROCESSUS.values() if p.dossier == dossier and p.vivant()]


def _queue(journal: Path, lignes: int) -> str:
    try:
        texte = journal.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning("Journal illisible {} : {}", journal, exc)
        return ""
    return "\n".join(texte.splitlines()[-max(1, min(lignes, LIGNES_JOURNAL_MAX)):])


def decrire(p: ProcessusFond) -> dict[str, Any]:
    return {
        "nom": p.nom,
        "commande": p.commande,
        "pid": p.proc.pid,
        "vivant": p.vivant(),
        "code_retour": p.proc.poll(),
        "motif": p.motif,
        "depuis_s": round(time.monotonic() - p.debut, 1),
    }


def _envoyer(pid: int, signal_: int) -> None:
    try:
        os.killpg(pid, signal_)
    except ProcessLookupError:
        logger.info("groupe {} déjà vide", pid)


def tuer_groupe(p: ProcessusFond, delai_s: float) -> None:
    """SIGTERM au groupe ; SIGKILL si le chef ne tombe pas dans `delai_s`. Ne lève jamais.

    Un groupe déjà vide est un succès : la cible de l'arrêt est atteinte, pas une erreur.
    """
    _envoyer(p.proc.pid, signal.SIGTERM)
    try:
        p.proc.wait(timeout=delai_s)
    except subprocess.TimeoutExpired:
        logger.warning("« {} » ignore SIGTERM : SIGKILL du groupe", p.nom)
        _envoyer(p.proc.pid, signal.SIGKILL)
        p.proc.wait(timeout=delai_s)


def _ouvrir_erreur(erreur: Path | None) -> Any:
    return erreur.open("wb") if erreur is not None else nullcontext(None)


def lancer_detache(dossier: Path, nom: str, commande: str, journal: Path,
                   erreur: Path | None = None) -> ProcessusFond:
    """Lance `commande` détachée dans `dossier`, sortie dans `journal` (et `erreur` si donné).

    Lève ValueError si le nom est pris, si la borne est atteinte, ou si le lancement échoue.
    """
    with _VERROU:
        existant = obtenir(dossier, nom)
        if existant is not None and existant.vivant():
            raise ValueError(f"A process named « {nom} » is already running here (pid {existant.proc.pid}). "
                             "Stop it first.")
        if len(_vivants_du_dossier(dossier)) >= MAX_PAR_DOSSIER:
            raise ValueError(f"Limit reached: {MAX_PAR_DOSSIER} background processes alive in this folder.")
        try:
            with journal.open("wb") as sortie, _ouvrir_erreur(erreur) as err_fichier:
                proc = subprocess.Popen(["bash", "-lc", commande], cwd=dossier, stdout=sortie,
                                        stderr=err_fichier if err_fichier is not None else subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            logger.error("Lancement de fond impossible ({}) : {}", nom, exc)
            raise ValueError(f"Could not start: {exc}") from exc
        p = ProcessusFond(nom=nom, dossier=dossier, commande=commande, proc=proc, journal=journal,
                          debut=time.monotonic(), erreur=erreur)
        _PROCESSUS[_cle(dossier, nom)] = p
    logger.info("processus de fond « {} » lancé dans {} (pid {})", nom, dossier.name, proc.pid)
    return p


def lancer(dossier: Path, nom: str, commande: str) -> dict[str, object]:
    """`serveur_fond` lancer : un processus nommé, journal unique (sortie et erreur mêlées)."""
    if nom.startswith(PREFIXE_COMMANDE):
        raise ValueError(f"Names starting with « {PREFIXE_COMMANDE} » are reserved for commands.")
    DOSSIER_JOURNAUX.mkdir(parents=True, exist_ok=True)
    journal = DOSSIER_JOURNAUX / f"{abs(hash(_cle(dossier, nom)))}.log"
    return decrire(lancer_detache(dossier, nom, commande, journal))


def journal(dossier: Path, nom: str, lignes: int) -> dict[str, object]:
    p = obtenir(dossier, nom)
    if p is None:
        raise KeyError(nom)
    return {**decrire(p), "journal": _queue(p.journal, lignes)}


def arreter(dossier: Path, nom: str) -> dict[str, object]:
    """SIGTERM au groupe, puis SIGKILL après `DELAI_ARRET_SERVEUR_S` : un serveur de dev engendre des enfants."""
    p = obtenir(dossier, nom)
    if p is None:
        raise KeyError(nom)
    if p.vivant():
        tuer_groupe(p, DELAI_ARRET_SERVEUR_S)
    logger.info("processus de fond « {} » arrêté dans {}", nom, dossier.name)
    return {**decrire(p), "journal": _queue(p.journal, 40)}


def lister(dossier: Path) -> list[dict[str, object]]:
    return [decrire(p) for p in _PROCESSUS.values() if p.dossier == dossier]


def elaguer_termines(prefixe: str, duree_s: float) -> None:
    """Retire du registre les processus de ce préfixe, finis depuis plus de `duree_s` (mémoire bornée)."""
    with _VERROU:
        for cle, p in list(_PROCESSUS.items()):
            if cle[1].startswith(prefixe) and not p.vivant() and time.monotonic() - p.debut > duree_s:
                del _PROCESSUS[cle]

