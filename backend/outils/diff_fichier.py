"""Diff unifié d'une modification de fichier, borné pour rester lisible par le modèle.

Le modèle n'a pas besoin du fichier entier après une correction : il a besoin de voir ce qui a changé, et
c'est le diff qui le dit. Borné à `LIGNES_DIFF_MAX` lignes pour ne jamais rouvrir la porte aux réémissions.
"""

from __future__ import annotations

import difflib

LIGNES_DIFF_MAX = 40


def diff_borne(avant: str, apres: str, chemin: str) -> str:
    """Diff unifié de `avant` vers `apres`, au plus `LIGNES_DIFF_MAX` lignes ; `(no change)` si rien ne bouge."""
    lignes = list(difflib.unified_diff(
        avant.splitlines(keepends=True),
        apres.splitlines(keepends=True),
        fromfile=f"a/{chemin}",
        tofile=f"b/{chemin}",
        n=2,
    ))
    if not lignes:
        return "(no change)"
    if len(lignes) <= LIGNES_DIFF_MAX:
        return "".join(lignes).rstrip("\n")
    coupe = lignes[: LIGNES_DIFF_MAX - 1]
    return "".join(coupe).rstrip("\n") + f"\n[diff truncated: {len(lignes) - len(coupe)} more line(s)]"
