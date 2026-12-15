"""Détail du prompt système par bloc, en jetons : ce que le volet Configuration affiche.

Chaque bloc est compté seul par le tokenizer du modèle chargé (jamais un ratio caractères/jetons) et le total est la
somme des blocs : le détail ne peut donc pas se contredire. Sans tokenizer, les jetons valent `None`, jamais zéro.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence

from loguru import logger

from backend.outils.socle_reel import decouper

Compteur = Callable[[list[str]], Awaitable[Sequence[int | None]]]
NOM_DEFINITIONS = "Définitions d'outils"


async def detail_par_bloc(entete: str, definitions: Sequence[str], compter: Compteur) -> dict[str, object]:
    """`{"blocs": [{"nom", "jetons"}], "blocs_total": somme}` pour le prompt et les définitions d'outils (JSON)."""
    blocs = decouper(entete)
    noms = [nom for nom, _ in blocs] + [NOM_DEFINITIONS]
    textes = [texte for _, texte in blocs] + ["\n".join(definitions)]
    try:
        comptes = list(await compter(textes))
    except Exception as exc:  # noqa: BLE001 — le détail est un confort, jamais une condition
        logger.debug("Détail par bloc non mesurable ({}) : jetons laissés vides.", exc)
        comptes = [None] * len(textes)
    if len(comptes) != len(textes):
        comptes = [None] * len(textes)
    mesures = [c for c in comptes if c is not None]
    total = sum(mesures) if len(mesures) == len(comptes) else None
    return {"blocs": [{"nom": nom, "jetons": jetons} for nom, jetons in zip(noms, comptes, strict=True)],
            "blocs_total": total}


__all__ = ["Compteur", "NOM_DEFINITIONS", "detail_par_bloc"]
