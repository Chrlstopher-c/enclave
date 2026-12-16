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
    "lire_fichier": 'Reads a project file, optionally a line range. Example: read_file {"path": "app.py"}',
    "ecrire_fichier": (
        'Creates or replaces a whole file; for a few lines use `edit_file`. '
        'Example: write_file {"path": "notes.md", "content": "# Notes"}'
    ),
    "ecrire_fichiers": (
        'Writes several new small files in one call; `files` holds `=== FILE: <path> ===` headers. '
        'Example: write_files {"files": "=== FILE: a.py ===\\nprint(1)"}'
    ),
    "modifier_fichier": (
        'Replaces one exact fragment of a file you read; `old_string` must occur once. '
        'Example: edit_file {"path": "app.py", "old_string": "x = 1", "new_string": "x = 2"}'
    ),
    "lister_fichiers": 'Lists project files; `glob` filters. Example: list_files {"glob": "*.py"}',
    "chercher_dans_fichiers": (
        'Searches file contents for a text or regex; then read that range. '
        'Example: search_files {"pattern": "def main"}'
    ),
    "plan_fichier": (
        "Shows a file's structure with line ranges; then read that section. "
        'Example: file_outline {"path": "server.py"}'
    ),
    "executer_commande": (
        'Runs a shell command in the project folder; read the exit code before saying it worked. '
        'Example: run_command {"command": "pytest -q"}'
    ),
    "serveur_fond": (
        'Runs a never-ending process (dev server) in background: `action` start, logs, stop or list. '
        'Example: background_process {"action": "start", "name": "app", '
        '"command": "uvicorn app:app"}'
    ),
    "presenter_fichier": (
        'Shows an image, video, PDF or HTML file in the conversation, or a web link. `file_id` = its path in the '
        'project folder or under /tmp; `url` = a link. Example: show_file {"file_id": "out/plot.png"}'
    ),
}


def appliquer(outils: Sequence[DescriptionOutil]) -> list[DescriptionOutil]:
    """Les outils reçus, la description des délégués remplacée par la version réelle ; le reste inchangé."""
    return [outil.model_copy(update={"description": DESCRIPTIONS[outil.nom]}) if outil.nom in DESCRIPTIONS else outil
            for outil in outils]


__all__ = ["DESCRIPTIONS", "MOTS_MAX", "appliquer"]
