"""Descriptions des outils délégués à Noctis (session réelle) : au plus 70 mots chacune.

Forme de Claude Code : ce que fait l'outil, quand l'employer, quand ne pas l'employer (l'outil dédié), une contrainte
qui évite l'erreur fréquente, puis un exemple d'appel court. Les descriptions du mode atelier parlent d'un bac isolé et
d'un conteneur : fausses sur l'hôte, et trop longues pour un socle de 8 k jetons. Clés = noms internes ; le texte
emploie les noms publics (et leurs arguments publics), que la publication laisse tels quels.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.outils.contrat import DescriptionOutil

MOTS_MAX = 70

DESCRIPTIONS: dict[str, str] = {
    "lire_fichier": (
        'Reads a project file, optionally a line range. Read it before `edit_file`. '
        'Not for folders (`list_files`). Example: read_file {"path": "app.py", "start_line": 40}'
    ),
    "ecrire_fichier": (
        'Creates a file, or replaces it whole, with `content` raw. New files and full rewrites only: for a few lines '
        'use `edit_file`. Example: write_file {"path": "notes.md", "content": "# Notes"}'
    ),
    "ecrire_fichiers": (
        'Writes several small new files in one call. `files` is plain text: each file starts with '
        '`=== FILE: <path> ===`, then its raw content. Example: write_files {"files": "=== FILE: a.py ===\\nprint(1)"}'
    ),
    "modifier_fichier": (
        'Replaces one exact fragment of a file you have read. `old_string` is copied verbatim, indentation '
        'included, and must occur once: add lines around it. Not for new files (`write_file`). '
        'Example: edit_file {"path": "app.py", '
        '"old_string": "x = 1", "new_string": "x = 2"}'
    ),
    "lister_fichiers": (
        'Lists project files with their size; `glob` filters them. Not for text inside files (`search_files`). '
        'Example: list_files {"glob": "*.py"}'
    ),
    "chercher_dans_fichiers": (
        'Searches file contents for a text or regex, case-insensitive; returns file and line per match. Then read '
        'that range with `read_file`. Example: search_files {"pattern": "def main"}'
    ),
    "plan_fichier": (
        "Shows the structure of a file: headings, or classes and functions, with line ranges. Use it before a long "
        'file, then read that section only. Example: file_outline {"path": "server.py"}'
    ),
    "executer_commande": (
        'Runs a shell command in the project folder; returns stdout, stderr and the exit code: read the exit '
        'code before saying it worked. For build, test, git, install. Never `cd` out of the folder. '
        'Example: run_command {"command": "pytest -q"}'
    ),
    "serveur_fond": (
        'Runs a process that never exits (dev server, watcher) in the background: `action` is start, logs, stop '
        'or list, with a short `name`. Start returns at once: read the logs once, then test with `run_command` '
        '(curl). Example: '
        'background_process {"action": "start", "name": "app", "command": "uvicorn app:app"}'
    ),
    "presenter_fichier": (
        'Shows a file as a card the user can open. Only a `file_id` a tool returned in this conversation, never '
        'an invented one. Call it once the file is final; to summarise, answer in text. Example: show_file '
        '{"file_id": "<id returned by a tool>"}'
    ),
}


def appliquer(outils: Sequence[DescriptionOutil]) -> list[DescriptionOutil]:
    """Les outils reçus, la description des délégués remplacée par la version réelle ; le reste inchangé."""
    return [outil.model_copy(update={"description": DESCRIPTIONS[outil.nom]}) if outil.nom in DESCRIPTIONS else outil
            for outil in outils]


__all__ = ["DESCRIPTIONS", "MOTS_MAX", "appliquer"]
