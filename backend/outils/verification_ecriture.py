"""Retour vérifié d'une écriture : fichier relu sur disque, lint de l'atelier s'il existe, fichiers touchés.

Un outil d'écriture qui se contente de dire « écrit » laisse le modèle croire que le fichier est bon. Ici le
retour dit ce qui a été vérifié et avec quel outil. Le lint tourne dans l'atelier (là où ruff et node
vivent) ; absent, il est dit `skipped`, jamais inventé.
"""

from __future__ import annotations

import asyncio
import shlex
from pathlib import Path, PurePosixPath

from loguru import logger

from backend.outils.bac_a_sable import executer_commande_confinee
from backend.outils.contrat import ContexteExecution, EchecOutil

LIGNES_LINT_MAX = 8
_ABSENT = "LINT_SKIPPED"
_LINTEURS = {".py": "ruff", ".js": "node", ".mjs": "node", ".cjs": "node"}


def compter_lignes(texte: str) -> int:
    return len(texte.splitlines())


def _pluriel(nombre: int, mot: str) -> str:
    return f"{nombre} {mot}" if nombre == 1 else f"{nombre} {mot}s"


def _commande_lint(chemin: str, linteur: str) -> str:
    cible = shlex.quote(chemin)
    if linteur == "ruff":
        action = f"ruff check --quiet --output-format concise -- {cible}"
    else:
        action = f"node --check {cible}"
    return f"command -v {linteur} >/dev/null 2>&1 || {{ echo {_ABSENT}; exit 0; }}; {action}"


async def _executer_lint(contexte: ContexteExecution, commande: str) -> tuple[int, str]:
    """Lance la commande de lint dans l'atelier. Rend (code, sortie) ; ne lève pas."""
    resultat = await asyncio.to_thread(executer_commande_confinee, commande, contexte.racine_bac)
    return resultat.code_retour, f"{resultat.sortie}{resultat.erreur}"


async def lint(contexte: ContexteExecution, chemin: str) -> str:
    """La ligne `lint: …` du retour : ok, problèmes, ou skipped avec sa raison."""
    suffixe = PurePosixPath(chemin).suffix.lower()
    linteur = _LINTEURS.get(suffixe)
    if linteur is None:
        return f"lint: skipped (no linter for {suffixe or 'this file'})"
    try:
        code, sortie = await _executer_lint(contexte, _commande_lint(chemin, linteur))
    except Exception as exc:  # noqa: BLE001 — le lint est un plus : son échec ne fait jamais échouer l'écriture
        logger.warning("Lint de {} indisponible : {}", chemin, exc)
        return "lint: skipped (the workshop did not answer)"
    if _ABSENT in sortie:
        return f"lint: skipped (no {linteur} in the workshop)"
    if code == 0:
        return f"lint: ok ({linteur})"
    problemes = "\n".join(sortie.strip().splitlines()[:LIGNES_LINT_MAX])
    return f"lint: {linteur} reported problems:\n{problemes}"


def relire(cible: Path, attendu: str, chemin: str) -> str:
    """Relit le fichier écrit et compare à ce qui devait l'être. Rend la ligne `verified: …` ou lève."""
    try:
        relu = cible.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        logger.error("Relecture de {} impossible après écriture : {}", chemin, exc)
        raise EchecOutil(f"Failed: `{chemin}` was written but cannot be read back ({exc}).") from exc
    if relu != attendu:
        raise EchecOutil(f"Failed: `{chemin}` on disk differs from what was written. Write it again.")
    octets = len(relu.encode("utf-8"))
    return f"verified: re-read OK, {octets} bytes, {_pluriel(compter_lignes(relu), 'line')}"


__all__ = ["compter_lignes", "lint", "relire"]
