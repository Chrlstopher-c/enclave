"""Descriptions des outils délégués à Noctis (session réelle) : au plus 70 mots chacune.

Forme de Claude Code : ce que fait l'outil, quand l'employer, quand ne pas l'employer (l'outil dédié), une contrainte
qui évite l'erreur fréquente. Les descriptions du mode atelier parlent d'un bac isolé et d'un conteneur : fausses sur
l'hôte, et trop longues pour un socle de 8 k jetons. Clés = noms internes ; le texte emploie les noms publics, que la
publication laisse tels quels.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.outils.contrat import DescriptionOutil

MOTS_MAX = 70

DESCRIPTIONS: dict[str, str] = {
    "lire_fichier": (
        "Reads a file of the project, optionally a line range. Use it before `edit_file` or `write_file` on an "
        "existing file, and after an error to see the real state. Prefer a range (`start_line`, `end_line`) found "
        "with `search_files` or `file_outline` over a whole long file. Not for listing folders (`list_files`), and "
        "never `cat` or `head` in the shell."
    ),
    "ecrire_fichier": (
        "Creates a file, or replaces it entirely, with `content` given raw (no escaping). Use it for new files and "
        "full rewrites only; read an existing file first. To change part of a file use `edit_file`: never rewrite a "
        "whole file for a few lines. A large file gets its own call. Never `echo >` or a heredoc in the shell."
    ),
    "ecrire_fichiers": (
        "Writes several small independent files in one call. `files` is plain text: each file starts with a line "
        "`=== FILE: <relative path> ===`, followed by its raw content. Use it for the first files of a new module. "
        "Not for a large file (`write_file`) and not for changing an existing file (`edit_file`)."
    ),
    "modifier_fichier": (
        "Replaces one exact fragment of an existing file with `new_string`. Use it for any change to a file you have "
        "read. `old_string` is copied verbatim from the file, indentation included, and must occur exactly once or "
        "the call fails: add surrounding lines to make it unique. Not for new files (`write_file`), and never "
        "`sed -i` in the shell."
    ),
    "lister_fichiers": (
        "Lists the project files with their size; `glob` filters them. Use it to see what exists before naming a "
        "file, and after a command that may have produced files. Not for searching inside files (`search_files`), "
        "and never `ls` or `find` in the shell."
    ),
    "chercher_dans_fichiers": (
        "Searches file contents for a text or a regular expression (case-insensitive) and returns each match with "
        "its file and line. Use it to locate a function, a constant or a message, then read only that range with "
        "`read_file`. `glob` restricts the files searched. Not for file names (`list_files`), and never `grep` in "
        "the shell."
    ),
    "plan_fichier": (
        "Shows the structure of a file: markdown headings, or the classes and functions of a code file, each with "
        "its line range. Use it before reading a long file, then read only the section you need with `read_file` "
        "and a line range. Not for a short file: just read it."
    ),
    "executer_commande": (
        "Runs a shell command in the project folder on the user's machine and returns stdout, stderr and the exit "
        "code: read the exit code before saying it worked. Use it to build, test, run git, install. Commands are "
        "non-interactive; set a timeout that fits the job; `background: true` for what does not end. Never use it "
        "to read or edit files, and never `cd` out of the folder."
    ),
    "serveur_fond": (
        "Runs a process that never exits (dev server, watcher) in the background: `action` is start, logs, stop or "
        "list, with a short `name`. Use it instead of `run_command`, which would block until its timeout. After "
        "start, read the logs once, then test with `run_command` (curl). Stop the process when done. Start returns "
        "at once: do not poll in a loop."
    ),
    "presenter_fichier": (
        "Shows a file as a card the user can open. Use it only with the name or id of a file that a tool produced "
        "in this conversation or that the user attached, never an invented one. Not for introducing yourself or "
        "summarising: answer in text. Call it once the file is final."
    ),
}


def appliquer(outils: Sequence[DescriptionOutil]) -> list[DescriptionOutil]:
    """Les outils reçus, la description des délégués remplacée par la version réelle ; le reste inchangé."""
    return [outil.model_copy(update={"description": DESCRIPTIONS[outil.nom]}) if outil.nom in DESCRIPTIONS else outil
            for outil in outils]


__all__ = ["DESCRIPTIONS", "MOTS_MAX", "appliquer"]
