"""Outil `ecrire_fichiers` — poser plusieurs fichiers indépendants en un seul appel.

Mesuré le 2026-10-01 (projet `spoofer`) : six fichiers écrits, cinq restants, et le modèle réécrit
sept fois « let me write them all in one batch » sans jamais y parvenir — `ecrire_fichier` ne
prend qu'un fichier, et il ne savait pas émettre cinq appels d'affilée. L'outil groupé lui donne
la forme qu'il réclamait. Chaque fichier passe par `ecrire_fichier` : même frontière de bac, même
dépôt dans le magasin, mêmes alias d'arguments.
"""

from __future__ import annotations

import json
import re
from typing import Any

from loguru import logger

from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil
from backend.outils.fichiers_ecrire import DESCRIPTION_ECRIRE, ecrire_arguments

# Au-delà, l'appel lui-même devient trop long à émettre d'un bloc : mieux vaut deux appels.
FICHIERS_PAR_APPEL_MAX = 20

# Format TEXTE BRUT des fichiers groupés. Constaté le 2026-11-11 (MoE 35B, appels XML) : une LISTE d'objets oblige le
# modèle à écrire du code en JSON à l'intérieur du XML, donc à échapper chaque `"`. Un `"""` mal échappé fermait la
# chaîne trop tôt : guillemets perdus, fichier tronqué, trois fichiers à réécrire. En texte brut, rien à échapper —
# comme `ecrire_fichier`, qui n'a jamais eu ce défaut.
ENTETE = re.compile(r"^=== FILE: (?P<chemin>[^\n]*?\S) ===[ \t]*$", re.MULTILINE)

DESCRIPTION = DescriptionOutil(
    nom="ecrire_fichiers",
    description=(
        "Writes SEVERAL files in one call — the way to create the files of a new project or module that do not "
        "depend on each other's content. Put all the files in the single argument, as PLAIN TEXT, each one introduced by a "
        "header line `=== FILE: <relative path> ===` followed by its full raw content (no quoting, no escaping):\n"
        "=== FILE: app/__init__.py ===\n\"\"\"Package.\"\"\"\n=== FILE: app/config.py ===\nPORT = 8000\n"
        f"Up to {FICHIERS_PAR_APPEL_MAX} files per call; a very large file gets its own `ecrire_fichier` call. To "
        "change part of an existing file, use `modifier_fichier`."
    ),
    parametres={
        "type": "object",
        "properties": {
            "fichiers": {
                "type": "string",
                "description": "All the files, each starting with its header line `=== FILE: <path> ===`, then "
                               "its raw content.",
            },
        },
        "required": ["fichiers"],
    },
    alias={alias: "fichiers" for alias in ("files", "liste", "entries", "items")},
)


def sections(texte: str) -> list[dict[str, str]]:
    """Fichiers du format texte, dans l'ordre : `{chemin, contenu}`, le contenu tel qu'écrit (sans la ligne d'en-tête)."""
    entetes = list(ENTETE.finditer(texte))
    fichiers = []
    for rang, entete in enumerate(entetes):
        fin = entetes[rang + 1].start() if rang + 1 < len(entetes) else len(texte)
        contenu = texte[entete.end():fin].removeprefix("\n")
        fichiers.append({"chemin": entete.group("chemin").strip(), "contenu": contenu})
    return fichiers


def _entrees(arguments: dict[str, Any]) -> list[dict[str, Any]]:
    """Fichiers demandés : format texte (`=== FILE: … ===`), ou liste JSON d'objets {chemin, contenu}."""
    brut = DESCRIPTION.normaliser(arguments).get("fichiers")
    if isinstance(brut, str) and ENTETE.search(brut):
        brut = sections(brut)
    elif isinstance(brut, str):
        try:
            brut = json.loads(brut)
        except json.JSONDecodeError as exc:
            raise EchecOutil(
                "Failed: `files` has no header line `=== FILE: <path> ===`. Write each file preceded by its "
                f"header line, raw content after it ({exc}).") from exc
    if not isinstance(brut, list) or not brut:
        raise EchecOutil(
            "Failed: `write_files` expects `files`: each file preceded by a line "
            "`=== FILE: <path> ===`, then its raw content."
        )
    if len(brut) > FICHIERS_PAR_APPEL_MAX:
        raise EchecOutil(f"Failed: {len(brut)} files requested, {FICHIERS_PAR_APPEL_MAX} at most per call. "
                         "Split them over two calls.")
    return [DESCRIPTION_ECRIRE.normaliser(e) if isinstance(e, dict) else {} for e in brut]


async def _executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    blocs: list[str] = []
    modifies: list[str] = []
    echecs: list[str] = []
    for rang, entree in enumerate(_entrees(arguments), start=1):
        nom = str(entree.get("chemin") or f"entry {rang}").strip()
        try:
            blocs.append(await ecrire_arguments(entree, contexte))
            modifies.append(nom)
        except EchecOutil as exc:
            echecs.append(f"- {nom}: {exc}")
    if echecs:
        logger.warning("write_files : {} written, {} refused.", len(modifies), len(echecs))
        faits = "\n".join(blocs) or "none"
        raise EchecOutil(f"Written:\n{faits}\nRefused (send them again corrected):\n" + "\n".join(echecs))
    return "\n".join(blocs) + f"\nfiles_modified: {json.dumps(modifies, ensure_ascii=False)}"


OUTIL = Outil(description=DESCRIPTION, executer=_executer)

__all__ = ["ENTETE", "FICHIERS_PAR_APPEL_MAX", "OUTIL", "sections"]
