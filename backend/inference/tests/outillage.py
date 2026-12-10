"""Outillage commun aux tests de la boucle : le superviseur factice est branché sur les modules qui l'appellent."""

from __future__ import annotations

from typing import Any

from backend.inference import boucle, diffusion, moteur


def brancher_superviseur(monkeypatch: Any, superviseur: Any) -> None:
    """Remplace le superviseur par `superviseur` dans chaque module du domaine qui le lit."""
    for module in (diffusion, moteur, boucle):
        monkeypatch.setattr(module, "superviseur", superviseur)
