"""Sortie complète d'un outil, gardée sur disque quand le texte rendu au modèle est tronqué.

Le modèle reçoit le début et la fin de la sortie, et le chemin du fichier qui contient tout. Ce fichier vit
dans `.echohub/sorties/` du bac ou du projet : dossier réservé aux instantanés, donc fermé aux écritures
du modèle, mais lisible par `lire_fichier` (voir `resoudre_sortie`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

from backend.outils.bac_a_sable import CheminHorsBac, chemin_dans_atelier

DOSSIER_SORTIES = ".echohub/sorties"


def chemin_sortie_lisible(chemin: str) -> bool:
    """Le chemin relatif désigne-t-il une sortie gardée, en lecture seule ?"""
    normalise = chemin.strip().removeprefix("./")
    return normalise.startswith(DOSSIER_SORTIES + "/") and ".." not in normalise.split("/")


def resoudre_sortie(racine_bac: Path, chemin: str) -> Path:
    """Chemin réel d'une sortie gardée, lu sous le bac. Lève `CheminHorsBac` si le chemin sort du dossier."""
    if not chemin_sortie_lisible(chemin):
        raise CheminHorsBac(f"Only the saved outputs under `{DOSSIER_SORTIES}/` can be read this way.")
    racine = (racine_bac / DOSSIER_SORTIES).resolve()
    cible = (racine_bac / chemin.strip().removeprefix("./")).resolve()
    if racine not in cible.parents:
        raise CheminHorsBac(f"« {chemin} » is outside `{DOSSIER_SORTIES}/`.")
    return cible


def ecrire_sortie(racine_bac: Path, texte: str) -> str | None:
    """Écrit `texte` dans un nouveau fichier de sorties. Rend son chemin vu de l'atelier, ou `None` si l'écriture échoue."""
    horodatage = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%f")
    cible = racine_bac / DOSSIER_SORTIES / f"{horodatage}.txt"
    try:
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(texte, encoding="utf-8")
    except OSError as exc:
        logger.error("Sortie complète non écrite dans {} : {}", cible, exc)
        return None
    return f"{chemin_dans_atelier(racine_bac)}/{DOSSIER_SORTIES}/{cible.name}"


__all__ = ["DOSSIER_SORTIES", "chemin_sortie_lisible", "ecrire_sortie", "resoudre_sortie"]
