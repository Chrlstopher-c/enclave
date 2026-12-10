"""Surface fichier du bac, côté lecture et correction : `lire_fichier` et `modifier_fichier`.

L'écriture en un coup (`ecrire_fichier`) vit dans `fichiers_ecrire`. Les trois outils forment la boucle de
travail attendue : écrire, relire l'état RÉEL avant de corriger, puis corriger un fragment exact.

`modifier_fichier` exige que le fragment cherché apparaisse EXACTEMENT une fois. Zéro occurrence : le modèle
s'est trompé de texte, il doit relire. Plusieurs : la modification serait ambiguë, et choisir à sa place
produirait une édition au mauvais endroit, silencieuse. Le retour renvoie le diff, pas le fichier entier.
"""

from __future__ import annotations

import json
from typing import Any

from loguru import logger

from backend.agent import attribuer
from backend.outils import mode_hybride
from backend.outils.bac_a_sable import CheminHorsBac, resoudre_dans_bac, verifier_ecriture
from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil
from backend.outils.diff_fichier import diff_borne
from backend.outils.fichiers_commun import ALIAS_CHEMIN, CHEMIN, echec_arguments
from backend.outils.fichiers_ecrire import enregistrer
from backend.outils.fichiers_ecrire import DESCRIPTION_ECRIRE, OUTIL_ECRIRE, poser_fichier  # noqa: F401 — re-export
from backend.outils.fichiers_tmp import est_tmp, lire_tmp, ecrire_tmp
from backend.outils.fragment_approche import localiser_sans_accents
from backend.outils.sorties import chemin_sortie_lisible, resoudre_sortie
from backend.outils.verification_ecriture import relire
from backend.outils.verif_syntaxe import avis_syntaxe

# Un fichier relu repart dans le contexte du modèle. Au-delà, la fenêtre se remplit d'un seul fichier.
LONGUEUR_LECTURE_MAX = 6_000

# --- lire_fichier ------------------------------------------------------------------------------

DESCRIPTION_LIRE = DescriptionOutil(
    nom="lire_fichier",
    description=(
        "Reads back a file from this conversation's sandbox, exactly as it stands on disk. Use it "
        "before editing: `edit_file` needs the exact current text, and your memory of what you wrote is "
        "not the file. Also use it after an error, to see the real state rather than guessing. Saved "
        "command outputs under `.echohub/sorties/` are readable here too."
    ),
    parametres={
        "type": "object",
        "properties": {
            "chemin": CHEMIN,
            "ligne_debut": {
                "type": "integer",
                "description": "Optional 1-based line to start from, to read a long file in pieces.",
            },
            "ligne_fin": {
                "type": "integer",
                "description": (
                    "Optional last line to read (inclusive). With `ligne_debut`, reads only that range — "
                    "the lines `search_files` pointed to, instead of the whole file."
                ),
            },
        },
        "required": ["chemin"],
    },
    alias={**ALIAS_CHEMIN, "start_line": "ligne_debut", "debut": "ligne_debut", "offset": "ligne_debut",
           "end_line": "ligne_fin", "fin": "ligne_fin"},
)


def _entier(valeur: object) -> int | None:
    try:
        return max(1, int(str(valeur))) if valeur not in (None, "") else None
    except ValueError:
        return None


def _extrait(texte: str, ligne_debut: object, ligne_fin: object) -> tuple[str, str]:
    """Lignes `ligne_debut`..`ligne_fin` (1-based, incluses) et l'en-tête qui les situe. Sans borne : tout."""
    debut, fin = _entier(ligne_debut) or 1, _entier(ligne_fin)
    if debut == 1 and fin is None:
        return texte, ""
    lignes = texte.splitlines(keepends=True)
    fin_effective = min(fin or len(lignes), len(lignes))
    return "".join(lignes[debut - 1:fin_effective]), f"[lines {debut}-{fin_effective} of {len(lignes)}]\n"


def _texte_bac(contexte: ContexteExecution, chemin_demande: str) -> str:
    try:
        cible = (resoudre_sortie(contexte.racine_bac, chemin_demande) if chemin_sortie_lisible(chemin_demande)
                 else resoudre_dans_bac(contexte.racine_bac, chemin_demande))
    except CheminHorsBac as exc:
        raise EchecOutil(f"Failed: {exc}") from exc
    if not cible.is_file():
        raise EchecOutil(f"Failed: `{chemin_demande}` does not exist in this conversation's sandbox.")
    try:
        return cible.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("Lecture de {} impossible : {}", chemin_demande, exc)
        raise EchecOutil(f"Failed: `{chemin_demande}` is not readable as text ({exc}).") from exc


async def _lire(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    chemin_demande = str(arguments.get("chemin", "")).strip()
    if not chemin_demande:
        raise EchecOutil(echec_arguments("lire_fichier", {"path": "the file name to read back"}, arguments))
    texte = await lire_tmp(chemin_demande, contexte) if est_tmp(chemin_demande) else _texte_bac(contexte,
                                                                                                   chemin_demande)
    total = len(texte.splitlines())
    debut = _entier(arguments.get("ligne_debut")) or 1
    if debut > max(total, 1):
        # Un succès vide sur une plage hors fichier a fait boucler un 9B quinze fois (2026-11-10).
        raise EchecOutil(
            f"Failed: `{chemin_demande}` has {total} lines; start_line {debut} is past the end. "
            "There is nothing further: what you are looking for is not in the rest of this file. "
            "Find it with `search_files`, or work with what you already read.")
    texte, entete = _extrait(texte, arguments.get("ligne_debut"), arguments.get("ligne_fin"))
    if len(texte) > LONGUEUR_LECTURE_MAX:
        coupe = texte[:LONGUEUR_LECTURE_MAX]
        suite = coupe.count("\n") + 1
        return (f"{entete}{coupe}\n\n[read truncated at {LONGUEUR_LECTURE_MAX} characters of {len(texte)} — "
                f"read the rest with start_line (about {suite} lines read so far)]")
    return f"{entete}{texte}"


# --- modifier_fichier --------------------------------------------------------------------------

DESCRIPTION_MODIFIER = DescriptionOutil(
    nom="modifier_fichier",
    description=(
        "Replaces one exact fragment inside an existing sandbox file, leaving everything else untouched. "
        "This is the tool to fix an error: change the few lines that are wrong instead of rewriting the whole "
        "file. The fragment must appear EXACTLY once — read the file first with `read_file` and copy the text "
        "verbatim, including its indentation. The reply shows the diff of your change."
    ),
    parametres={
        "type": "object",
        "properties": {
            "chemin": CHEMIN,
            "ancien": {
                "type": "string",
                "description": (
                    "The exact text to replace, copied verbatim from the file, including "
                    "indentation and line breaks. Must occur exactly once. Required."
                ),
            },
            "nouveau": {
                "type": "string",
                "description": "The text to put in its place. Required — use an empty string to delete.",
            },
        },
        "required": ["chemin", "ancien", "nouveau"],
    },
    alias={
        **ALIAS_CHEMIN,
        "old": "ancien",
        "old_string": "ancien",
        "ancien_texte": "ancien",
        "new": "nouveau",
        "new_string": "nouveau",
        "nouveau_texte": "nouveau",
        "remplacement": "nouveau",
    },
)

_REQUIS_MODIFIER = {
    "path": "the file to edit",
    "old_string": "the exact text to replace, copied verbatim from the file",
    "new_string": "the text to put in its place (empty string to delete)",
}


def _lignes_des_occurrences(texte: str, ancien: str) -> list[int]:
    """Numéro de ligne (1-based) où commence chaque occurrence de `ancien`."""
    lignes: list[int] = []
    position = texte.find(ancien)
    while position != -1:
        lignes.append(texte.count("\n", 0, position) + 1)
        position = texte.find(ancien, position + 1)
    return lignes


def _verdict_occurrences(texte: str, ancien: str, chemin: str) -> str | None:
    """Message d'échec quand le fragment n'est pas trouvable exactement une fois, sinon `None`."""
    nombre = texte.count(ancien)
    if nombre == 1:
        return None
    extrait = ancien[:80].replace("\n", "⏎")
    if nombre == 0:
        return (
            f"Failed: 0 occurrences of the text `{extrait}` in `{chemin}`. "
            "Read the file with `read_file` and copy the text exactly, indentation included."
        )
    lignes = ", ".join(str(n) for n in _lignes_des_occurrences(texte, ancien))
    return (
        f"Failed: {nombre} occurrences of the text `{extrait}` in `{chemin}` "
        f"(lines {lignes}). Include the lines around it so that it matches exactly once."
    )


def _remplacer(texte: str, ancien: str, nouveau: str, chemin: str) -> tuple[str, str]:
    """Le texte avec le fragment remplacé, et une note quand il n'a été trouvé qu'aux accents près."""
    if texte.count(ancien) == 0:
        zone = localiser_sans_accents(texte, ancien)
        if zone is not None:
            debut, fin = zone
            return texte[:debut] + nouveau + texte[fin:], " (matched ignoring accents)"
    refus = _verdict_occurrences(texte, ancien, chemin)
    if refus is not None:
        raise EchecOutil(refus)
    return texte.replace(ancien, nouveau, 1), ""


# Banc du 25/11/2026 (T1) : 155 appels sur 162 remplaçaient un texte par lui-même, rendus « edited » ; le modèle
# croyait avancer et l'anti-boucle, remis à zéro par chaque « écriture », ne voyait rien. Un remplacement nul est un échec.
_SANS_EFFET = ("Failed: nothing changed in `{}`: the replacement gives the same text, the file already contains it. "
               "Do not repeat this edit. Rerun the failing check and read its LAST lines: the cause is elsewhere, "
               "possibly in another file.")


def _exiger_effet(avant: str, apres: str, chemin: str) -> None:
    if avant == apres:
        raise EchecOutil(_SANS_EFFET.format(chemin))


async def _modifier(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    chemin_demande = str(arguments.get("chemin", "")).strip()
    ancien = arguments.get("ancien")
    nouveau = arguments.get("nouveau")
    if not ancien or nouveau is None or not chemin_demande:
        raise EchecOutil(echec_arguments("modifier_fichier", _REQUIS_MODIFIER, arguments))
    if est_tmp(chemin_demande):
        return await _modifier_tmp(chemin_demande, str(ancien), str(nouveau), contexte)
    try:
        cible = resoudre_dans_bac(contexte.racine_bac, chemin_demande)
        verifier_ecriture(cible)
    except CheminHorsBac as exc:
        raise EchecOutil(f"Failed: {exc}") from exc
    if not cible.is_file():
        raise EchecOutil(f"Failed: `{chemin_demande}` does not exist. Create it first with `write_file`.")
    refus = mode_hybride.refuse(contexte, len(str(nouveau)))
    if refus:
        raise EchecOutil(refus)
    try:
        texte = cible.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise EchecOutil(f"Failed: `{chemin_demande}` is not readable as text ({exc}).") from exc
    nouveau_texte, note = _remplacer(texte, str(ancien), str(nouveau), chemin_demande)
    _exiger_effet(texte, nouveau_texte, chemin_demande)
    cible.write_text(nouveau_texte, encoding="utf-8")
    attribuer(cible)
    relu = relire(cible, nouveau_texte, chemin_demande)
    mention = enregistrer(contexte, chemin_demande, cible)
    diff = diff_borne(texte, nouveau_texte, chemin_demande)
    return (f"edited {chemin_demande}: one fragment replaced{note}, the rest of the file is untouched.\n"
            f"{diff}\n{relu}\n{mention}{avis_syntaxe(chemin_demande, nouveau_texte)}\n"
            f"files_modified: {json.dumps([chemin_demande], ensure_ascii=False)}")


async def _modifier_tmp(chemin: str, ancien: str, nouveau: str, contexte: ContexteExecution) -> str:
    texte = await lire_tmp(chemin, contexte)
    nouveau_texte, note = _remplacer(texte, ancien, nouveau, chemin)
    _exiger_effet(texte, nouveau_texte, chemin)
    await ecrire_tmp(chemin, nouveau_texte, contexte)
    diff = diff_borne(texte, nouveau_texte, chemin)
    return f"edited {chemin} (in /tmp of the workshop): one fragment replaced{note}.\n{diff}"


OUTIL_LIRE = Outil(description=DESCRIPTION_LIRE, executer=_lire)
OUTIL_MODIFIER = Outil(description=DESCRIPTION_MODIFIER, executer=_modifier)

__all__ = ["DESCRIPTION_ECRIRE", "OUTIL_ECRIRE", "OUTIL_LIRE", "OUTIL_MODIFIER", "poser_fichier"]
