"""Briques partagées par les outils de fichiers du bac : arguments, alias et message d'arguments manquants.

Extrait de `fichiers_bac` pour que l'écriture (`fichiers_ecrire`) et la lecture / modification
(`fichiers_bac`) partagent exactement le même vocabulaire d'arguments.
"""

from __future__ import annotations

from typing import Any

from backend.outils.noms_publics import PUBLIC, publier_arguments

CHEMIN = {
    "type": "string",
    "description": (
        "Path of the file inside this conversation's sandbox, relative — `app.py`, `src/page.html`. "
        "Required: a call without it does nothing. Absolute paths and paths leaving the sandbox are "
        "refused."
    ),
}

# Synonymes constatés ou attendus pour le chemin. `nom` n'est pas une hypothèse : c'est le nom que
# le modèle a réellement employé le 2026-08-16 en accompagnant un contenu de 12 173 caractères, que
# le harnais a jeté pour ce seul motif. Voir `DescriptionOutil.normaliser`.
ALIAS_CHEMIN = {
    alias: "chemin"
    for alias in ("nom", "nom_fichier", "fichier", "name", "filename", "file", "file_path", "path")
}


def echec_arguments(outil: str, requis: dict[str, str], recus: dict[str, Any]) -> str:
    """Échec d'un appel incomplet, rédigé pour être ACTIONNABLE plutôt que seulement exact.

    Trois informations : ce qui est attendu, ce qui a été envoyé, et le fait que tout doit tenir dans
    le MÊME appel. Le modèle rejouait le même appel incomplet trois tours de suite sans elles.

    Rédigé en anglais, comme le socle : ces modèles raisonnent en anglais et suivent mieux une consigne
    de forme dans cette langue. Aucune syntaxe de balise n'est montrée — les deux dialectes d'appel
    cohabitent selon le modèle.
    """
    attendus = "\n".join(f"  {cle} = {aide}" for cle, aide in requis.items())
    envoyes = ", ".join(sorted(publier_arguments(outil, recus))) if recus else "nothing"
    nom = PUBLIC.get(outil, outil)
    return (
        f"Failed: `{nom}` was called without everything it needs.\n"
        f"Required arguments, all in the SAME call:\n{attendus}\n"
        f"You sent: {envoyes}.\n"
        "Re-send the call once, with every argument and its full value inline. There is no way to "
        "supply an argument afterwards, and repeating the same incomplete call will fail again."
    )


__all__ = ["ALIAS_CHEMIN", "CHEMIN", "echec_arguments"]
