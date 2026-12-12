"""Projecteur de vision d'un modèle : sa présence et sa taille, lues sur disque, jamais devinées."""

from __future__ import annotations

from pathlib import Path

from backend.models.storage import fichiers_projecteurs, octets_fichier


def projecteur_du_dossier(dossier: Path) -> Path | None:
    """Premier projecteur (`mmproj*.gguf`) du dossier d'un modèle, ou `None` s'il n'y en a pas."""
    projecteurs = fichiers_projecteurs(dossier)
    return projecteurs[0] if projecteurs else None


def octets_projecteur(dossier: Path) -> int:
    """Taille du projecteur du dossier, 0 s'il n'y en a pas."""
    projecteur = projecteur_du_dossier(dossier)
    return octets_fichier(projecteur) if projecteur is not None else 0
