"""Outil `blender` — pilote Blender en fond (bpy) dans l'atelier : modélisation, rendus, animations, exports.

Le script est du code Python `bpy` lancé par `blender -b` dans le bac de la conversation : même atelier,
même dossier, mêmes fichiers produits (balayés et déposés dans le magasin) que `executer_python`. Le rendu
est CPU, le GPU étant tenu par le modèle. Suit le contrat commun (`backend/outils/contrat.py`).
"""

from __future__ import annotations

import asyncio
import mimetypes
import shlex
from pathlib import Path
from typing import Any

from loguru import logger

from backend.outils.balayage_bac import balayer_et_enregistrer, etat_bac, images_nouvelles
from backend.outils.bac_a_sable import (
    CheminHorsBac,
    chemin_dans_atelier,
    executer_commande_confinee,
    preparer_bac,
    resoudre_dans_bac,
)
from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil
from backend.outils.executer_python import _formater, _sortie_si_longue
from backend.outils.garde_fous import CommandeRefusee, verifier_code_python

NOM = "executer_blender"
# Un .blend produit par le script doit être déposé comme les autres fichiers : sans type MIME il serait refusé.
TYPE_BLEND = "application/x-blender"
mimetypes.add_type(TYPE_BLEND, ".blend")
TIMEOUT_DEFAUT_S = 600
TIMEOUT_MAX_S = 3600

# Descriptions et schémas EN ANGLAIS, comme pour les autres outils : c'est le texte qui décide de l'appel.
_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "script": {
            "type": "string",
            "description": (
                "Python code using the `bpy` module, run by Blender in background mode (no GUI). Build the scene, "
                "render or export it here. Write output files in the current directory, using absolute paths "
                "(`os.path.join(os.getcwd(), 'render.png')`) for `scene.render.filepath` and exports."
            ),
        },
        "blend_file": {
            "type": "string",
            "description": "Optional. A .blend file of this conversation's folder to open before the script runs.",
        },
        "timeout_s": {
            "type": "integer",
            "description": f"Seconds before the run is killed. Default {TIMEOUT_DEFAUT_S}, maximum {TIMEOUT_MAX_S}.",
        },
    },
    "required": ["script"],
}

DESCRIPTION = DescriptionOutil(
    nom=NOM,
    description=(
        "Runs Blender in background mode (bpy) in the workshop, in this conversation's folder: model, animate, "
        "render and export. Write everything in bpy inside `script`. Render a still with "
        "`bpy.ops.render.render(write_still=True)`, after setting `scene.render.filepath`. For a video set "
        "`scene.render.image_settings.file_format='FFMPEG'`, `scene.render.ffmpeg.format='MPEG4'`, "
        "`scene.render.ffmpeg.codec='H264'`, then `bpy.ops.render.render(animation=True)`. Render on CPU only: "
        "`scene.render.engine='CYCLES'` with `scene.cycles.device='CPU'`, or 'BLENDER_WORKBENCH'; never EEVEE. "
        "The files produced are returned with their ids: show them to the user with `show_file`."
    ),
    parametres=_SCHEMA,
    alias={
        **{a: "script" for a in ("code", "source", "python", "programme")},
        **{a: "blend_file" for a in ("blend", "fichier", "chemin")},
    },
)


def _commande(script: str, blend: str | None) -> str:
    """Ligne de commande shell : `blender -b [fichier.blend] --python-expr <script>`, chaque argument cité.

    `--python-exit-code 1` : une exception Python rend un code d'échec, pas un succès muet.
    """
    argv = ["blender", "-b"]
    if blend is not None:
        argv.append(blend)
    argv += ["--python-exit-code", "1", "--python-expr", script]
    return " ".join(shlex.quote(argument) for argument in argv)


def _timeout(arguments: dict[str, Any]) -> int:
    """Délai demandé, ramené dans [1, TIMEOUT_MAX_S] ; le défaut si absent ou non entier."""
    try:
        demande = int(arguments.get("timeout_s", TIMEOUT_DEFAUT_S))
    except (TypeError, ValueError):
        return TIMEOUT_DEFAUT_S
    return min(max(demande, 1), TIMEOUT_MAX_S)


def _blend_relatif(arguments: dict[str, Any], racine: Path) -> str | None:
    """Chemin relatif au bac du .blend demandé, None si absent. Lève `EchecOutil` s'il n'existe pas."""
    nom = str(arguments.get("blend_file", "")).strip()
    if not nom:
        return None
    try:
        cible = resoudre_dans_bac(racine, nom)
    except CheminHorsBac as exc:
        raise EchecOutil(f"Failed: `{nom}` is not a file of this conversation's folder ({exc}).") from exc
    if not cible.is_file():
        raise EchecOutil(f"Failed: `{nom}` does not exist in this conversation's folder.")
    return str(cible.relative_to(racine.resolve()))


async def executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    """Lance le script Blender dans le bac de la conversation, balaie les fichiers produits, rend le résultat."""
    script = str(arguments.get("script", "")).strip()
    if not script:
        raise EchecOutil(
            "Failed: `blender` was called without `script`. Pass the bpy Python code in the SAME call, "
            "inline; no file is needed."
        )
    racine = contexte.racine_bac
    blend = _blend_relatif(arguments, racine)
    try:
        verifier_code_python(script, chemin_dans_atelier(racine), confine=contexte.confinee)
    except CommandeRefusee as exc:
        raise EchecOutil(str(exc)) from exc

    preparer_bac(racine)
    avant = etat_bac(racine) if contexte.projet is None else frozenset()
    commande = _commande(script, blend)
    resultat = await asyncio.to_thread(executer_commande_confinee, commande, racine, _timeout(arguments))
    fichiers = [] if contexte.projet else balayer_et_enregistrer(contexte.conversation_id, racine, avant)
    if contexte.projet is None:
        contexte.images_produites.extend(images_nouvelles(racine, avant))
    logger.info(
        "blender : code_retour={} durée={:.2f}s fichiers_produits={}",
        resultat.code_retour, resultat.duree_s, len(fichiers),
    )
    return _formater(resultat, fichiers, _sortie_si_longue(resultat, racine))


OUTIL = Outil(description=DESCRIPTION, executer=executer)

__all__ = ["OUTIL"]
