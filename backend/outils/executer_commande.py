"""Outil `run_command` — une commande shell réelle, dans l'atelier, dans le dossier de la conversation.

Complément d'`executer_python`, et non son doublon : ce qu'un modèle a besoin de faire déborde régulièrement
de l'interpréteur Python — compiler (`gcc`, `as`, `ld`), appeler un service avec `curl`, cloner un dépôt,
inspecter une archive. Sans cet outil, un modèle capable de la tâche échoue sur l'absence de moyen.

La commande part dans l'atelier (conteneur séparé, utilisateur root de l'atelier) et sa sortie se lit en flux
(`backend/commandes_fond`) : l'événement SSE `commande` la montre en direct. Passé `FOND_AUTO_S` sans fin, elle
passe en fond toute seule ; son avis de fin rejoint la conversation au tour suivant. Le confinement est celui
de l'atelier : réseau NON coupé, système de fichiers lisible au-delà du bac. `LIMITES_REELLES_TEXTE` le dit.
"""

from __future__ import annotations

import functools
import uuid
from typing import Any

from loguru import logger

from backend.commandes_fond.atelier import AtelierCommandeInjoignable, RefusCommande
from backend.commandes_fond.lancement import lancer_et_suivre
from backend.commandes_fond.modeles import Cible, ResultatCommande
from backend.commandes_fond.rendu import formater
from backend.outils import indice_api, mode_hybride
from backend.outils.bac_a_sable import chemin_dans_atelier, emplacement_atelier, preparer_bac
from backend.outils.balayage_bac import balayer_et_enregistrer, etat_bac, images_nouvelles
from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil
from backend.outils.garde_fous import CommandeRefusee, verifier_commande

NOM = "executer_commande"
DELAI_DEFAUT_S = 120
DELAI_MAX_S = 1800

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "commande": {
            "type": "string",
            "description": (
                "Shell command to run, exactly as you would type it. Runs with bash as ROOT in a "
                "persistent dev workshop (a separate Docker container), with this conversation's "
                "folder as working directory. You have network and a full PATH: install what you "
                "need with `apt-get install -y <pkg>` or `pip install <pkg>` — installed packages "
                "and files persist to your next messages. Chain with `&&` when a step must only run "
                "if the previous one succeeded. Both stdout and stderr come back, with the exit code."
            ),
        },
        "timeout_s": {
            "type": "integer",
            "description": (
                f"Seconds before the command is killed (default {DELAI_DEFAUT_S}, max {DELAI_MAX_S}). "
                "Past 60 s without ending, the command moves to background by itself and keeps running."
            ),
        },
        "en_fond": {
            "type": "boolean",
            "description": "true to start it in the background right away (a long build, a `sleep`, a download).",
        },
    },
    "required": ["commande"],
}

DESCRIPTION = DescriptionOutil(
    nom=NOM,
    description=(
        "Really runs a shell command as ROOT in a persistent dev workshop (a separate Docker "
        "container), isolated from the user's machine by the container boundary. You have a real "
        "terminal, network, a full PATH and dev tools (git, gcc, make, python3, node). INSTALL "
        "whatever you need — `apt-get install -y nasm`, `pip install <pkg>` — it stays available "
        "afterwards; files and packages persist across messages. Use it for what Python cannot do "
        "directly: compile, call a service with curl, clone with git, inspect an archive. The "
        "working directory is this conversation's folder, and files produced there become files of "
        "the conversation. Returns stdout, stderr and the exit code — read the exit code before "
        "claiming the command worked. A command still running after 60 s moves to background "
        "(exit_code none) and its final result comes back at your next turn."
    ),
    parametres=_SCHEMA,
    # Noms que les modèles emploient spontanément pour cet argument. Comme ailleurs, ce sont des
    # correspondances explicites et testées, jamais un appariement automatique.
    alias={a: "commande" for a in ("command", "cmd", "shell", "ligne", "commande_shell", "script")},
)


def _delai(arguments: dict[str, Any]) -> int:
    try:
        valeur = int(arguments.get("timeout_s", DELAI_DEFAUT_S))
    except (TypeError, ValueError):
        return DELAI_DEFAUT_S
    return max(1, min(valeur, DELAI_MAX_S))


def _controler(commande: str, contexte: ContexteExecution) -> None:
    """Garde-fous, puis mode hybride (pas de code écrit par le shell) : lève `EchecOutil` si refusé."""
    try:
        verifier_commande(commande, chemin_dans_atelier(contexte.racine_bac), confine=contexte.confinee)
    except CommandeRefusee as exc:
        logger.warning("executer_commande refusée par les garde-fous : {}", exc)
        raise EchecOutil(str(exc)) from exc
    refus = mode_hybride.refuse_commande(contexte, commande)
    if refus:
        raise EchecOutil(refus)


def _fichiers_produits(contexte: ContexteExecution, avant: frozenset[Any]) -> str:
    """Balaie le bac après la fin de la commande et rend la ligne des fichiers produits (vide sinon)."""
    if contexte.projet:
        return ""
    contexte.images_produites.extend(images_nouvelles(contexte.racine_bac, avant))
    fichiers = balayer_et_enregistrer(contexte.conversation_id, contexte.racine_bac, avant)
    if not fichiers:
        return ""
    noms = ", ".join(f"{f.nom_affiche} (id {f.id})" for f in fichiers)
    return f"Produced file(s), filed in the conversation: {noms}"


def _annonce_fond(commande_id: str) -> str:
    return (f"exit_code: none (moved to background, id {commande_id})\n"
            "The command keeps running. Its final result reaches you at the start of your next turn.")


async def executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    """Lance la commande dans l'atelier et rend son compte rendu. Un code non nul lève `EchecOutil` (anti-redite)."""
    commande = str(arguments.get("commande", "")).strip()
    if not commande:
        raise EchecOutil(
            "No command given. Send the `commande` argument with the full shell line, "
            'for example: {"commande": "gcc hello.c -o hello && ./hello"}'
        )
    _controler(commande, contexte)
    preparer_bac(contexte.racine_bac)
    racine, sous_dossier = emplacement_atelier(contexte.racine_bac)
    # En mode projet, pas de balayage : un `bun install` crée des milliers de fichiers, qui ne sont
    # pas des livrables de la conversation — le projet sur disque EST le livrable.
    avant = etat_bac(contexte.racine_bac) if contexte.projet is None else frozenset()
    try:
        resultat = await lancer_et_suivre(
            contexte.conversation_id, uuid.uuid4().hex[:10], Cible(racine, sous_dossier), commande,
            _delai(arguments), functools.partial(_fichiers_produits, contexte, avant),
            en_fond=arguments.get("en_fond") is True,
        )
    except (AtelierCommandeInjoignable, RefusCommande) as exc:
        raise EchecOutil(str(exc)) from exc
    if resultat.etat == "en_fond":
        return _annonce_fond(resultat.commande_id)
    return _compte_rendu(commande, resultat)


def _compte_rendu(commande: str, resultat: ResultatCommande) -> str:
    texte = formater(resultat)
    conseil = indice_api.indice(commande, f"{resultat.sortie}\n{resultat.erreur}")
    if conseil is not None:
        texte = f"{texte}\n\n{conseil}"
    if resultat.code_retour != 0:
        raise EchecOutil(texte)
    return texte


OUTIL = Outil(description=DESCRIPTION, executer=executer)

__all__ = ["OUTIL"]
