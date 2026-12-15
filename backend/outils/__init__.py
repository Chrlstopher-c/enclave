"""Domaine `outils` — le harnais : ce que le modèle peut faire, et ce qu'on lui dit pouvoir faire.

Interface publique. Les autres domaines importent d'ici et jamais d'un sous-module.

Le domaine existe pour supprimer un écart mesuré : sans outils déclarés, les modèles chargés ici
annoncent des capacités qu'ils n'ont pas et fabriquent des résultats. Il tient donc ensemble deux
choses qui doivent rester cohérentes — la liste réelle des outils exécutables, et le texte qui la
décrit au modèle. Une seule source, lue aux deux endroits.

Découpe interne, dans l'ordre des dépendances :

    contrat          forme d'un outil et de son résultat
    recherche_web    premier outil, adossé au domaine `recherche`
    bac_a_sable      lanceur du processus Python confiné (rlimits, changement d'utilisateur)
    balayage_bac     enregistre dans le magasin `fichiers` ce que le bac contient de nouveau
    executer_python  outil qui relie les deux, exécution Python réelle par conversation
    registre         outils disponibles et exécution d'un appel
    socle            prompt système posé avant celui de la conversation
"""

from collections.abc import Sequence

from loguru import logger

from backend.outils.bac_a_sable import LIMITES_REELLES_TEXTE
from backend.outils.contrat import DescriptionOutil, Outil, ResultatOutil
from backend.outils.registre import (
    descriptions,
    disponibles,
    executer,
    format_moteur,
    groupes,
    session_reelle,
)
from backend.agent import bloc_socle
from backend.outils.awareness import regenerer as regenerer_awareness
from backend.outils.socle import composer, construire
from backend.outils.socle_reel import construire_reel
from backend.outils.suivre_taches import liste_taches, taches_detaillees, taches_ouvertes


def prompt_socle(modele: str = "", actifs: Sequence[str] | None = None, projet: str | None = None,
                 hybride: bool = False) -> str:
    """Socle correspondant aux outils réellement enregistrés à cet instant.

    `modele` est l'identifiant du modèle RÉELLEMENT chargé, transmis par l'appelant : le domaine
    `outils` ne connaît pas `inference` et n'a pas à le découvrir. Vide, le socle n'affirme aucune
    identité — mieux vaut qu'il se taise que de nommer un modèle qui n'est pas celui qui répond.
    """
    declarees = descriptions(actifs, hybride=hybride)
    if not declarees:
        return construire(declarees, modele, projet)
    regenerer_awareness(declarees, projet)
    noms = {d.nom for d in declarees}
    socle = construire(declarees, modele, projet, maison=_bloc_maison("lire_fichier" in noms, projet), hybride=hybride)
    if actifs is not None:
        socle = f"{socle}\n\n{_limite_capacites(declarees)}"
    if projet:
        return f"{socle}\n\n{_bloc_env(projet)}".rstrip()
    if "executer_commande" not in noms:
        # Sans shell, la machine (GPU, adaptateurs) est hors de portée : la décrire la ferait proposer.
        return socle.rstrip()
    from backend.outils.environnement import bloc_materiel

    return f"{socle}\n\n{bloc_materiel()}".rstrip()


def _limite_capacites(declarees: Sequence[DescriptionOutil]) -> str:
    """Rappel explicite quand la conversation restreint les outils (profil) : rien d'autre n'est disponible."""
    noms = ", ".join(f"`{d.nom}`" for d in declarees)
    return (f"THIS CONVERSATION'S ABILITIES: your tools here are {noms}, and nothing else. When you describe "
            "what you can do, describe only these. Never offer work that needs files, a shell, servers or the "
            "machine's hardware unless a tool above does it.")


def _bloc_env(projet: str) -> str:
    """Bloc d'environnement du projet ; vide s'il n'est pas lisible, jamais un échec du socle."""
    try:
        from backend.outils.environnement import bloc_environnement
        from backend.projets.racine import chemin_projet

        return bloc_environnement(chemin_projet(projet), projet)
    except Exception as exc:  # noqa: BLE001 — l'environnement est un plus, jamais une condition
        logger.warning("Bloc d'environnement indisponible pour {} : {}", projet, exc)
        return ""


def _bloc_maison(fichiers: bool = True, projet: str | None = None, contexte_tokens: int | None = None) -> str:
    """Bloc de la maison de l'agent ; vide si elle est inaccessible — le socle part sans, jamais en échec."""
    try:
        return bloc_socle(fichiers, projet, contexte_tokens)
    except Exception as exc:  # noqa: BLE001 — la maison est un plus, jamais une condition
        logger.warning("Maison de l'agent indisponible : {}", exc)
        return ""


# Conscience visuelle : ajoutée seulement quand le projecteur de vision est chargé, jamais sinon.
BLOC_VISION = (
    "## Vision\n"
    "You can see images. Chris attaches some to his messages; your tools produce others: a Blender render, "
    "a file shown with `show_file`, an image written by `executer_python` or `executer_commande`. Each one comes "
    "back to you right after the result of the tool that made it, under « Image produite par l'outil ... ». "
    "Look at it before you answer about it. To check your own work, make an image of it (a rendered frame, a "
    "plot saved as PNG) and look at that image on the next turn. To see a web page, use the `playwright` "
    "browser through `mcp_appeler`: `browser_navigate`, then `browser_take_screenshot` — the capture comes back "
    "to you. Never write your own browser script for that."
)


def avec_bloc_vision(socle: str, vision: bool) -> str:
    """Socle suivi du bloc visuel si le modèle voit les images ; le socle seul sinon."""
    if not vision:
        return socle
    return f"{socle}\n\n{BLOC_VISION}"


CONTEXTE_RECU_PAR_DEFAUT = 64_000  # budget des skills du socle réel (1 %) quand la fenêtre n'est pas connue


def _dossier_reel(projet: str | None) -> str:
    """Dossier réel du projet lié, ou vide : le bloc d'environnement le dit sans échouer."""
    if not projet:
        return ""
    try:
        from backend.projets.racine import chemin_projet

        return str(chemin_projet(projet))
    except Exception as exc:  # noqa: BLE001 — l'environnement est un plus, jamais une condition
        logger.warning("Dossier du projet {} illisible : {}", projet, exc)
        return ""


def _prompt_reel(prompt_conversation: str, modele: str, actifs: Sequence[str] | None, projet: str | None,
                 hybride: bool, vision: bool, conversation_id: str) -> str:
    """Prompt d'une session réelle : socle réel, vision et maison avant la frontière, environnement après."""
    from backend.inference import externes

    declarees = descriptions(actifs, hybride=hybride, conversation_id=conversation_id)
    noms = [d.nom for d in declarees] + [d["nom"] for d in externes.configuration(conversation_id).definitions]
    maison = _bloc_maison(True, projet, CONTEXTE_RECU_PAR_DEFAUT)
    if vision:
        maison = f"{maison}\n\n{BLOC_VISION}"
    environnement = externes.configuration(conversation_id).environnement
    return construire_reel(noms, modele, maison, _dossier_reel(projet), prompt_conversation,
                           environnement=environnement)


def prompt_systeme(prompt_conversation: str, modele: str = "",
                   actifs: Sequence[str] | None = None, projet: str | None = None, hybride: bool = False,
                   vision: bool = False, conversation_id: str | None = None) -> str:
    """Prompt système complet : socle d'abord, prompt de la conversation ensuite.

    C'est le seul point d'entrée que la génération doit utiliser. Composer ailleurs ferait exister
    un chemin où le socle est oublié — et ce chemin serait justement celui où le modèle affabule.
    """
    if conversation_id is not None and session_reelle(conversation_id):
        return _prompt_reel(prompt_conversation, modele, actifs, projet, hybride, vision, conversation_id)
    return composer(avec_bloc_vision(prompt_socle(modele, actifs, projet, hybride), vision), prompt_conversation)


def prompt_socle_a_vide(modele: str = "") -> str:
    """Socle réel d'une session sans conversation : outils du registre, maison, aucun prompt de conversation.

    C'est ce que le modèle lirait avant le premier message ; le volet Configuration le mesure hors session.
    """
    noms = [d.nom for d in descriptions()]
    return construire_reel(noms, modele, _bloc_maison(True, None, CONTEXTE_RECU_PAR_DEFAUT), "", "")


__all__ = [
    "DescriptionOutil",
    "Outil",
    "ResultatOutil",
    "LIMITES_REELLES_TEXTE",
    "descriptions",
    "disponibles",
    "executer",
    "format_moteur",
    "groupes",
    "prompt_socle",
    "prompt_socle_a_vide",
    "prompt_systeme",
    "liste_taches",
    "taches_detaillees",
    "taches_ouvertes",
]
