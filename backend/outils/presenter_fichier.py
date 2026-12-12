"""Outil `presenter_fichier` — le modèle désigne un fichier, l'utilisateur le voit dans le fil.

Suit le contrat commun (`backend/outils/contrat.py`) : reçoit des arguments validés et le
`ContexteExecution` de l'appelant, rend un texte destiné à repartir dans le contexte du modèle —
ici un JSON compact que le frontend sait reconnaître et transformer en carte d'artefact cliquable
(`frontend/src/chat/artefacts/detection.ts`).

Aucun octet ne traverse cet outil : la référence existe déjà dans le magasin (`backend.fichiers`),
déposée soit par une pièce jointe de l'utilisateur, soit par le balayage du bac après
`executer_python` (`balayage_bac.py`). Cet outil ne fait que la DÉSIGNER pour l'affichage — c'est
la seule chose qu'« un outil de présentation » doit faire (plan d'exécution, lot L3).
"""

from __future__ import annotations

import json
import mimetypes
from typing import Any
from urllib.parse import urlsplit

from loguru import logger

from backend.core import EchoHubError
from backend.fichiers import (
    FichierConversation,
    FichierIntrouvable,
    chemin_disque,
    deposer_fichier,
    politique,
    resoudre_reference,
)
from backend.outils.balayage_bac import TYPES_IMAGE_RENDUS
from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil

NOM = "presenter_fichier"

# Descriptions et schémas EN ANGLAIS : ils sont rendus tels quels dans le gabarit du modèle, à côté
# d'exemples d'appel eux-mêmes anglais. C'est le texte qui décide de la qualité de l'appel émis.
_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "fichier_id": {
            "type": "string",
            "description": (
                "The file to show. Required — a call without it does nothing. Give EITHER the id "
                "returned by `executer_python` (like `afaaa20c-65a9-…`) OR the file name as it was "
                "produced (`hello.py`, `chart.png`). Both work; the name is enough for a file just "
                "created in this conversation."
            ),
        },
        "url": {
            "type": "string",
            "description": (
                "A web link (https:// or http://) shown as a clickable card, for a page on the internet. "
                "Use it instead of `fichier_id`; never invent a link."
            ),
        },
    },
    # Exactement une des deux cibles, dite par le schéma (même forme que `executer_python`).
    "anyOf": [{"required": ["fichier_id"]}, {"required": ["url"]}],
}

DESCRIPTION = DescriptionOutil(
    nom=NOM,
    description=(
        "Displays a FILE as a card the user can open. Only with the name or id of a file that a tool "
        "produced in THIS conversation (e.g. `executer_python` saved it) or that the user attached — never "
        "an invented id. It shows files, nothing else: to introduce yourself, explain or summarise, just "
        "answer in text."
    ),
    parametres=_SCHEMA,
    # Le modèle désigne un fichier par le nom qu'il lui a donné, et nomme l'argument comme il vient
    # — `nom`, `fichier`, `chemin`. Refuser l'appel pour ce motif reviendrait à perdre une
    # présentation dont la cible est parfaitement identifiée. Voir `DescriptionOutil.normaliser`.
    alias={
        **{
            alias: "fichier_id"
            for alias in ("nom", "nom_fichier", "fichier", "chemin", "name", "filename", "file", "path", "id")
        },
        **{alias: "url" for alias in ("lien", "link", "href")},
    },
)


async def executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    """Résout la référence DANS cette conversation, rend la référence du fichier en JSON.

    La résolution est déléguée au domaine `fichiers`, qui accepte l'identifiant comme le nom
    affiché : un modèle désigne spontanément « hello.py », pas l'UUID qu'on lui a rendu. Elle
    borne la recherche à la conversation courante, donc un identifiant étranger reste introuvable
    — le rendre visible ici fuiterait un fichier vers une conversation qui n'y a pas droit, même
    discipline que `service.lier_fichiers_au_message`.
    """
    lien = str(arguments.get("url", "")).strip()
    if lien:
        return _lien(lien)
    reference = str(arguments.get("fichier_id", "")).strip()
    if not reference:
        raise EchecOutil(
            "Failed: `show_file` was called without `fichier_id` or `url`.\n"
            "Required argument, in the SAME call:\n"
            "  fichier_id = the file name you created, or the id returned when it was written\n"
            "  url = a web link, for a page on the internet\n"
            "Re-send the call once, with the value inline."
        )
    try:
        fichier = _resoudre(contexte, reference)
        if fichier.type_mime in TYPES_IMAGE_RENDUS:
            contexte.images_produites.append(chemin_disque(fichier))
    except FichierIntrouvable as exc:
        logger.warning("presenter_fichier : « {} » introuvable dans {}", reference, contexte.conversation_id)
        raise EchecOutil(
            f"Failed: no file `{reference}` in this conversation. Only files produced here by a tool or attached by the user can be shown. "
            "Do not retry with another identifier: "
            "if no file was wanted, answer in text."
        ) from exc
    return json.dumps(
        {
            "fichier_id": fichier.id,
            "nom_affiche": fichier.nom_affiche,
            "type_mime": fichier.type_mime,
            "taille_octets": fichier.taille_octets,
            # Le frontend s'en sert pour savoir si le texte des limites du bac à sable (plan
            # d'exécution, 2.6) a un sens à côté de cet artefact : une pièce jointe utilisateur n'a
            # jamais traversé le bac confiné, l'afficher là serait un texte hors sujet.
            "origine": fichier.origine,
        }
    )


def _lien(lien: str) -> str:
    """Un lien web rendu en JSON pour le frontend (`{"url", "lien": true}`). Lève si le schéma n'est pas http(s)."""
    if urlsplit(lien).scheme not in ("http", "https") or not urlsplit(lien).netloc:
        raise EchecOutil(f"Failed: `{lien}` is not a web link. Use a URL starting with https:// or http://.")
    return json.dumps({"url": lien, "lien": True})


def _resoudre(contexte: ContexteExecution, reference: str) -> FichierConversation:
    """Fichier du magasin de la conversation, sinon fichier du projet ouvert (déposé dans le magasin)."""
    try:
        return resoudre_reference(contexte.conversation_id, reference)
    except FichierIntrouvable:
        fichier = _fichier_du_projet(contexte, reference)
        if fichier is None:
            raise
        return fichier


def _chemin_dans_projet(reference: str, projet: str) -> str | None:
    """Chemin relatif au dossier du projet, ou None : un chemin absolu doit être sous `/projets/<projet>/`."""
    prefixe = f"/projets/{projet}/"
    if reference.startswith("/"):
        if not reference.startswith(prefixe):
            return None
        reference = reference[len(prefixe):]
    if reference == "" or ".." in reference.split("/"):
        return None
    return reference


def _fichier_du_projet(contexte: ContexteExecution, reference: str) -> FichierConversation | None:
    """Dépose dans le magasin un fichier du projet ouvert, confiné à son dossier ; None s'il n'est pas présentable."""
    if contexte.projet is None:
        return None
    relatif = _chemin_dans_projet(reference, contexte.projet)
    if relatif is None:
        logger.warning("presenter_fichier : « {} » hors du projet {} refusé", reference, contexte.projet)
        return None
    racine = contexte.racine_bac.resolve()
    cible = (racine / relatif).resolve()
    if not cible.is_file() or not cible.is_relative_to(racine):
        return None
    if cible.stat().st_size > politique.TAILLE_MAX_FICHIER_OCTETS:
        return None
    type_mime, _ = mimetypes.guess_type(relatif)
    try:
        return deposer_fichier(
            contexte.conversation_id,
            nom_fourni=relatif,
            type_mime_declare=type_mime,
            octets=cible.read_bytes(),
            origine="modele",
        )
    except (EchoHubError, OSError) as exc:
        logger.warning("presenter_fichier : « {} » non déposé : {}", relatif, exc)
        return None


OUTIL = Outil(description=DESCRIPTION, executer=executer)

__all__ = ["OUTIL"]
