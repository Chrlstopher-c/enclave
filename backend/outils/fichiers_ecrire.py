"""Outil `ecrire_fichier` : poser un fichier en un coup, puis le relire, le linter et dire ce qui a été fait.

Raison d'être, constatée le 2026-08-16 : le seul moyen de produire un fichier était `executer_python`, donc
le modèle emballait son contenu dans du source Python, échappait deux fois guillemets et retours à la ligne,
et réécrivait TOUT à chaque erreur. L'écriture directe règle le contenu ; le retour vérifié règle la confiance.

Chaque écriture est redéposée dans le magasin de `backend.fichiers` : `presenter_fichier` montre ainsi la
version qui vient d'être écrite, pas celle d'avant.
"""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any

from loguru import logger

from backend.agent import attribuer
from backend.core import EchoHubError
from backend.fichiers import deposer_fichier
from backend.outils import mode_hybride
from backend.outils.bac_a_sable import CheminHorsBac, preparer_bac, resoudre_dans_bac, verifier_ecriture
from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil
from backend.outils.fichiers_commun import ALIAS_CHEMIN, CHEMIN, echec_arguments
from backend.outils.fichiers_tmp import ecrire_tmp, est_tmp
from backend.outils.verif_syntaxe import avis_syntaxe
from backend.outils import verification_ecriture

# Extensions de code source que `mimetypes` ne connaît pas, et qui finissaient donc en fichiers
# INACCESSIBLES à l'utilisateur (`hello_x86_64.s` refusé par le magasin, mesuré le 2026-08-26).
_EXTENSIONS_TEXTE = frozenset({
    ".s", ".asm", ".c", ".h", ".cpp", ".hpp", ".cc", ".rs", ".go", ".java", ".kt", ".rb", ".php",
    ".ts", ".tsx", ".jsx", ".sh", ".bash", ".zsh", ".sql", ".toml", ".ini", ".cfg", ".conf",
    ".yml", ".yaml", ".env", ".lua", ".r", ".jl", ".swift", ".m", ".pl", ".vim", ".dockerfile",
    ".gitignore", ".log", ".diff", ".patch", ".tex", ".rst", ".proto", ".gradle", ".make", ".mk",
})

# Au-delà de quoi on cesse de vérifier que le contenu est du texte : lire 64 Kio suffit à trancher.
_ECHANTILLON_TEXTE = 64 * 1024

DESCRIPTION_ECRIRE = DescriptionOutil(
    nom="ecrire_fichier",
    description=(
        "Writes a file into this conversation's sandbox, creating it or overwriting it entirely, then reads it "
        "back, lints it when a linter exists in the workshop (ruff for .py, node --check for .js), and lists the "
        "files modified. Pass the content RAW — no Python quoting, no escaping. This is how you create any file "
        "you intend to run, show, or edit afterwards. To change part of an existing file, use `edit_file` "
        "instead: never rewrite a whole file to fix a few lines."
    ),
    parametres={
        "type": "object",
        "properties": {
            "chemin": CHEMIN,
            "contenu": {
                "type": "string",
                "description": "The full text to write. Required: a call without it does nothing.",
            },
        },
        "required": ["chemin", "contenu"],
    },
    alias={**ALIAS_CHEMIN, "content": "contenu", "texte": "contenu", "text": "contenu", "body": "contenu"},
)

_REQUIS_ECRIRE = {
    "path": "the file name, e.g. page.html",
    "content": "the full text of the file",
}


def _type_mime_devine(chemin_relatif: str, cible: Path) -> str | None:
    """Type MIME du fichier produit — deviné par extension, puis par le CONTENU en dernier recours.

    Le magasin refuse tout type absent de sa liste blanche. Ce fichier-ci vient du bac : la question est
    « ce contenu est-il affichable ? ». Un fichier de texte refusé pour une extension inconnue est une perte.
    """
    suffixe = Path(chemin_relatif).suffix.lower()
    # La table d'extensions PRIME sur `mimetypes`, qui invente des types absurdes pour ces fichiers.
    if suffixe in _EXTENSIONS_TEXTE or not suffixe:
        return "text/plain" if _est_du_texte(cible) else None
    type_mime, _ = mimetypes.guess_type(chemin_relatif)
    if type_mime is not None:
        return type_mime
    return "text/plain" if _est_du_texte(cible) else None


def _est_du_texte(cible: Path) -> bool:
    """Le contenu se décode-t-il en UTF-8 ? Un fichier illisible rend False, jamais une exception."""
    try:
        cible.read_bytes()[:_ECHANTILLON_TEXTE].decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return True


def enregistrer(contexte: ContexteExecution, chemin_relatif: str, cible: Path) -> str:
    """Redépose le fichier dans le magasin et rend la mention à afficher au modèle.

    Un échec de dépôt n'annule pas l'écriture : le fichier existe dans le bac. On le dit, sans transformer
    un refus d'affichage en échec d'écriture.
    """
    if contexte.projet is not None:
        return f"Project file of `{contexte.projet}`."
    type_mime = _type_mime_devine(chemin_relatif, cible)
    try:
        fichier = deposer_fichier(
            contexte.conversation_id,
            nom_fourni=chemin_relatif,
            type_mime_declare=type_mime,
            octets=cible.read_bytes(),
            origine="modele",
        )
    except EchoHubError as exc:
        logger.warning("Fichier {} écrit mais non déposé dans le magasin : {}", chemin_relatif, exc)
        return "Not previewable in the conversation (refused by the store), but present in the sandbox."
    return f"Stored in the conversation as `{fichier.nom_affiche}` (id {fichier.id})."


def _preparer_cible(contexte: ContexteExecution, chemin_demande: str) -> Path:
    """Résout le chemin dans le bac et crée les dossiers parents. Lève `CheminHorsBac` si hors bac."""
    preparer_bac(contexte.racine_bac)
    cible = resoudre_dans_bac(contexte.racine_bac, chemin_demande)
    verifier_ecriture(cible)
    cible.parent.mkdir(parents=True, exist_ok=True)
    return cible


def poser_fichier(contexte: ContexteExecution, chemin_demande: str, contenu: str) -> str:
    """Écrit le fichier dans le bac ou le projet, le relit, et rend le bloc de retour SANS lint.

    Aussi appelé pour le harnais (code rendu par Haiku), qui n'a pas besoin du lint à cet endroit.
    """
    try:
        cible = _preparer_cible(contexte, chemin_demande)
    except CheminHorsBac as exc:
        raise EchecOutil(f"Failed: {exc}") from exc
    octets = len(contenu.encode("utf-8"))
    cible.write_bytes(contenu.encode("utf-8"))
    attribuer(cible)
    verifie = verification_ecriture.relire(cible, contenu, chemin_demande)
    mention = enregistrer(contexte, chemin_demande, cible)
    taille = f"{octets} bytes, {verification_ecriture.compter_lignes(contenu)} line(s)"
    return f"wrote {chemin_demande}: {taille}\n{verifie}\n{mention}{avis_syntaxe(chemin_demande, contenu)}"


async def ecrire_et_verifier(contexte: ContexteExecution, chemin: str, contenu: str) -> str:
    """Écrit un fichier et rend son bloc de retour complet, lint compris. Sans la ligne `files_modified`."""
    if est_tmp(chemin):
        taille = await ecrire_tmp(chemin, contenu, contexte)
        return f"wrote {chemin} (in /tmp of the workshop, {taille} bytes)."
    refus = mode_hybride.refuse(contexte, len(contenu))
    if refus:
        raise EchecOutil(refus)
    bloc = poser_fichier(contexte, chemin, contenu)
    return f"{bloc}\n{await verification_ecriture.lint(contexte, chemin)}"


async def ecrire_arguments(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    """Valide les arguments d'un fichier, l'écrit, et rend son bloc de retour (sans la ligne `files_modified`)."""
    chemin_demande = str(arguments.get("chemin", "")).strip()
    contenu = arguments.get("contenu")
    # Un objet au lieu d'un texte (un package.json écrit en JSON natif) devient du JSON, pas un repr Python.
    if isinstance(contenu, (dict, list)):
        contenu = json.dumps(contenu, ensure_ascii=False, indent=2) + "\n"
    # Les deux manques sont signalés par le MÊME message : le modèle corrigeait l'un et oubliait l'autre.
    if contenu is None or not chemin_demande:
        raise EchecOutil(echec_arguments("ecrire_fichier", _REQUIS_ECRIRE, arguments))
    return await ecrire_et_verifier(contexte, chemin_demande, str(contenu))


async def _ecrire(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    bloc = await ecrire_arguments(arguments, contexte)
    chemin = str(arguments.get("chemin", "")).strip()
    return f"{bloc}\nfiles_modified: {json.dumps([chemin], ensure_ascii=False)}"


OUTIL_ECRIRE = Outil(description=DESCRIPTION_ECRIRE, executer=_ecrire)

__all__ = ["DESCRIPTION_ECRIRE", "OUTIL_ECRIRE", "ecrire_arguments", "ecrire_et_verifier", "poser_fichier"]
