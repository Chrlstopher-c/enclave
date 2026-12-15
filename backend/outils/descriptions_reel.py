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
        'Reads a file of the project, optionally a line range. Use it before `edit_file` or `write_file` on an '
        'existing file, and after an error to see the real state. Prefer a range found with `search_files` or '
        '`file_outline`. Not for listing folders (`list_files`), never `cat` or `head` in the shell. Example: '
        'read_file {"path": "src/app.py", "start_line": 40, "end_line": 80}'
    ),
    "ecrire_fichier": (
        'Creates a file, or replaces it entirely, with `content` given raw. Use it for new files and full rewrites '
        'only; read an existing file first. For a few changed lines use `edit_file`. Never `echo >` or a heredoc in '
        'the shell. Example: write_file {"path": "notes.md", "content": "# Notes"}'
    ),
    "ecrire_fichiers": (
        'Writes several small independent files in one call. `files` is plain text: each file starts with a line '
        '`=== FILE: <relative path> ===`, then its raw content. For the first files of a new module, not for a large '
        'file (`write_file`) nor an existing one (`edit_file`). Example: write_files {"files": "=== FILE: a.py ===\\n'
        'print(1)"}'
    ),
    "modifier_fichier": (
        'Replaces one exact fragment of an existing file. Use it for any change to a file you have read. `old_string` '
        'is copied verbatim, indentation included, and must occur exactly once or the call fails: add surrounding '
        'lines. Not for new files (`write_file`), never `sed -i` in the shell. Example: edit_file {"path": "app.py", '
        '"old_string": "x = 1", "new_string": "x = 2"}'
    ),
    "lister_fichiers": (
        'Lists the project files with their size; `glob` filters them. Use it to see what exists before naming a file, '
        'and after a command that may have produced files. Not for text inside files (`search_files`), never `ls` or '
        '`find` in the shell. Example: list_files {"glob": "*.py"}'
    ),
    "chercher_dans_fichiers": (
        'Searches file contents for a text or regular expression, case-insensitive, and returns each match with file '
        'and line. Use it to locate a function or a message, then read only that range with `read_file`. Not for file '
        'names (`list_files`), never `grep` in the shell. Example: search_files {"pattern": "def main", "glob": "*.py"}'
    ),
    "plan_fichier": (
        'Shows the structure of a file: markdown headings, or the classes and functions of a code file, each with its '
        'line range. Use it before reading a long file, then read only that section with `read_file`. Not for a short '
        'file: just read it. Example: file_outline {"path": "server.py"}'
    ),
    "executer_commande": (
        'Runs a shell command in the project folder and returns stdout, stderr and the exit code: read the exit code '
        'before saying it worked. Use it to build, test, run git, install. Non-interactive; `timeout_s` fits the job; '
        '`background: true` for what does not end. Never to read or edit files, never `cd` out of the folder. Example: '
        'run_command {"command": "pytest -q", "timeout_s": 300}'
    ),
    "serveur_fond": (
        'Runs a process that never exits (dev server, watcher) in the background: `action` is start, logs, stop or '
        'list, with a short `name`. Use it instead of `run_command`, which blocks until its timeout. After start, read '
        'the logs once, then test with `run_command` (curl). Start returns at once: do not poll in a loop. Example: '
        'background_process {"action": "start", "name": "app", "command": "uvicorn app:app --port 8000"}'
    ),
    "presenter_fichier": (
        'Shows a file as a card the user can open. Use it only with the `file_id` a tool returned in this '
        'conversation, or a file the user attached, never an invented one. Not to introduce yourself or summarise: answer in text. '
        'Call it once the file is final. Example: show_file {"file_id": "<id returned by a tool>"}'
    ),
}


def appliquer(outils: Sequence[DescriptionOutil]) -> list[DescriptionOutil]:
    """Les outils reçus, la description des délégués remplacée par la version réelle ; le reste inchangé."""
    return [outil.model_copy(update={"description": DESCRIPTIONS[outil.nom]}) if outil.nom in DESCRIPTIONS else outil
            for outil in outils]


__all__ = ["DESCRIPTIONS", "MOTS_MAX", "appliquer"]
