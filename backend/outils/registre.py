"""Registre des outils disponibles, et exécution d'un appel demandé par le modèle.

Le registre est la source unique de ce que le modèle peut faire : le socle de prompt système le lit, la
génération lui passe les mêmes descriptions, et l'exécution passe par lui. Un outil ajouté ici devient visible
partout ; il n'y a pas de seconde liste à tenir à jour.

Une déclaration n'est faite qu'à un outil réellement utilisable (`_utilisable`) : la délégation suppose le mode
hybride (paramètre `hybride`), la recherche web suppose que SearXNG répond (sonde mise en cache). Les outils
rares sont DIFFÉRÉS : absents de la liste, révélés par `chercher_outil` pour la conversation (`differes.py`).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from loguru import logger

from backend.outils import descriptions_reel, differes, recherche_web, sorties
from backend.outils.chercher_outil import OUTIL as OUTIL_CHERCHER_OUTIL
from backend.outils.contrat import (
    LONGUEUR_RESULTAT_MAX, ContexteExecution, DescriptionOutil, EchecOutil, Outil, ResultatOutil, tronque_debut_fin,
)
from backend.outils.creer_artefact import OUTIL as OUTIL_ARTEFACT
from backend.outils.blender import OUTIL as OUTIL_BLENDER
from backend.outils.confier_a_haiku import OUTIL as OUTIL_HAIKU
from backend.outils.deleguer_code import OUTIL as OUTIL_DELEGUER
from backend.outils.ecriture_groupee import OUTIL as OUTIL_ECRIRE_GROUPE
from backend.outils.executer_commande import OUTIL as OUTIL_COMMANDE
from backend.outils.executer_python import OUTIL as OUTIL_PYTHON
from backend.outils.explorer_bac import OUTIL_CHERCHER, OUTIL_LISTER
from backend.outils.fichiers_bac import OUTIL_LIRE, OUTIL_MODIFIER
from backend.outils.fichiers_ecrire import OUTIL_ECRIRE
from backend.outils.presenter_fichier import OUTIL as OUTIL_PRESENTER
from backend.outils.recherche_web import OUTIL as OUTIL_RECHERCHE
from backend.outils.recuperer_page import OUTIL as OUTIL_PAGE
from backend.outils.mcp_registre import OUTIL_MCP_APPELER, OUTIL_MCP_OUTILS
from backend.outils.plan_fichier import OUTIL as OUTIL_PLAN
from backend.outils.serveur_fond import OUTIL as OUTIL_SERVEUR_FOND
from backend.outils.noms_publics import PUBLIC
from backend.outils.suivre_taches import OUTIL as OUTIL_TACHES

# Ordre significatif : c'est celui dans lequel les outils sont présentés au modèle, et le premier est celui vers
# lequel il se tourne le plus volontiers. La recherche web est en tête (l'absence de sources produit des
# inventions). Viennent ensuite les outils de fichier DANS L'ORDRE DE LA BOUCLE DE TRAVAIL — écrire, lire,
# modifier — puis l'exécution, la délégation et la présentation. `chercher_outil` ferme la liste : c'est lui
# qui ouvre les outils différés.
_OUTILS: dict[str, Outil] = {
    OUTIL_TACHES.nom: OUTIL_TACHES,
    OUTIL_RECHERCHE.nom: OUTIL_RECHERCHE,
    OUTIL_PAGE.nom: OUTIL_PAGE,
    OUTIL_ECRIRE.nom: OUTIL_ECRIRE,
    OUTIL_ECRIRE_GROUPE.nom: OUTIL_ECRIRE_GROUPE,
    OUTIL_PLAN.nom: OUTIL_PLAN,
    OUTIL_LIRE.nom: OUTIL_LIRE,
    OUTIL_MODIFIER.nom: OUTIL_MODIFIER,
    OUTIL_LISTER.nom: OUTIL_LISTER,
    OUTIL_CHERCHER.nom: OUTIL_CHERCHER,
    OUTIL_PYTHON.nom: OUTIL_PYTHON,
    OUTIL_BLENDER.nom: OUTIL_BLENDER,
    OUTIL_COMMANDE.nom: OUTIL_COMMANDE,
    OUTIL_SERVEUR_FOND.nom: OUTIL_SERVEUR_FOND,
    OUTIL_HAIKU.nom: OUTIL_HAIKU,
    OUTIL_DELEGUER.nom: OUTIL_DELEGUER,
    OUTIL_PRESENTER.nom: OUTIL_PRESENTER,
    OUTIL_MCP_OUTILS.nom: OUTIL_MCP_OUTILS,
    OUTIL_MCP_APPELER.nom: OUTIL_MCP_APPELER,
    OUTIL_ARTEFACT.nom: OUTIL_ARTEFACT,
    OUTIL_CHERCHER_OUTIL.nom: OUTIL_CHERCHER_OUTIL,
}

# Familles présentées à l'écran de sélection. Un outil absent de cette table serait sans groupe : la couverture
# est vérifiée par `groupes_complets()`.
_GROUPES: dict[str, str] = {
    "suivre_taches": "organisation",
    "chercher_outil": "organisation",
    "recherche_web": "web",
    "recuperer_page": "web",
    "ecrire_fichier": "fichiers",
    "ecrire_fichiers": "fichiers",
    "plan_fichier": "fichiers",
    "lire_fichier": "fichiers",
    "modifier_fichier": "fichiers",
    "lister_fichiers": "fichiers",
    "chercher_dans_fichiers": "fichiers",
    "executer_python": "execution",
    "executer_blender": "execution",
    "executer_commande": "execution",
    "serveur_fond": "execution",
    "deleguer_code": "execution",
    "confier_a_haiku": "execution",
    "presenter_fichier": "presentation",
    "mcp_outils": "mcp",
    "mcp_appeler": "mcp",
    "creer_artefact": "presentation",
}

# Délégation : déclarée seulement en mode hybride (paramètre `hybride` des fonctions ci-dessous).
_EXIGE_HYBRIDE = frozenset({"confier_a_haiku", "deleguer_code"})

# Outils du mode atelier (conteneur Docker, MCP d'EchoHub) : absents d'une session réelle, où Noctis exécute sur la
# tour (`executer_commande`, `browser`) ; `chercher_outil` ne révèle que la délégation, elle aussi hors session réelle.
_ATELIER_SEUL = frozenset({"executer_python", "executer_blender", "mcp_outils", "mcp_appeler", "chercher_outil"})


def groupes_complets() -> bool:
    """Tout outil enregistré a-t-il un groupe ? Faux signale un oubli, jamais un cas normal."""
    return set(_OUTILS) <= set(_GROUPES)


def disponibles() -> list[Outil]:
    """Tous les outils enregistrés, sans filtre de disponibilité ni de différé."""
    return list(_OUTILS.values())


def outils_differes() -> frozenset[str]:
    """Noms internes des outils différés : absents de la liste déclarée, révélés par `chercher_outil`.

    Ce sont la délégation (`confier_a_haiku`, `deleguer_code`). Un outil différé reste exécutable même non révélé.
    """
    return differes.DIFFERES


def differes_cherchables() -> dict[str, Outil]:
    """Les outils différés que `chercher_outil` peut rendre, dans l'ordre du registre."""
    return {nom: outil for nom, outil in _OUTILS.items() if nom in differes.DIFFERES}


def _utilisable(nom: str, hybride: bool) -> bool:
    """Un outil se déclare seulement s'il peut répondre : délégation en mode hybride, recherche si SearXNG répond."""
    if nom in _EXIGE_HYBRIDE:
        return hybride
    if nom == recherche_web.NOM:
        return recherche_web.recherche_joignable()
    return True


def descriptions(actifs: Sequence[str] | None = None, *, hybride: bool = False,
                 conversation_id: str | None = None) -> list[DescriptionOutil]:
    """Déclarations des outils déclarables. `actifs` : `None` = tous, `[]` = aucun.

    Sont retenus : les outils actifs (sélection de la conversation), non différés OU révélés pour cette
    conversation, et utilisables (`_utilisable`). Un nom inconnu est ignoré : un réglage écrit hier ne doit pas
    priver une conversation de tous ses outils parce qu'un seul a été renommé.
    """
    retenus = None if actifs is None else set(actifs)
    revelés = differes.devoiles(conversation_id)
    reelle = session_reelle(conversation_id)
    sortie: list[DescriptionOutil] = []
    for nom, outil in _OUTILS.items():
        if reelle and nom in _ATELIER_SEUL:
            continue
        if retenus is not None and nom not in retenus:
            continue
        if nom in differes.DIFFERES and nom not in revelés:
            continue
        if _utilisable(nom, hybride):
            sortie.append(outil.description)
    return descriptions_reel.appliquer(sortie) if reelle else sortie


def session_reelle(conversation_id: str | None) -> bool:
    """La conversation a des outils confiés à Noctis (délégués ou définis à l'extérieur) : session réelle."""
    from backend.inference import externes  # import local : `inference` dépend de `outils`

    if conversation_id is None:
        return False
    config = externes.configuration(conversation_id)
    return bool(config.delegues or config.definitions)


def format_moteur(actifs: Sequence[str] | None = None, *, hybride: bool = False,
                  conversation_id: str | None = None) -> list[dict[str, Any]]:
    """Liste `tools=` telle que `create_chat_completion` l'attend, filtrée par la sélection et la disponibilité.

    Les définitions externes de la conversation suivent les outils du registre, dans leur ordre de déclaration.
    """
    from backend.inference import externes  # import local : `inference` dépend de `outils`

    internes = [description.vers_format_moteur()
                for description in descriptions(actifs, hybride=hybride, conversation_id=conversation_id)]
    return [*internes, *externes.definitions_moteur(conversation_id)]


def preparer_externe(nom: str, arguments: object) -> tuple[str, dict[str, Any]]:
    """Nom et arguments d'un appel confié à Noctis : normalisés comme un outil interne, tels quels sinon."""
    charge = _arguments(arguments)
    outil = _OUTILS.get(nom)
    if outil is None:
        return nom, charge
    return nom, outil.description.normaliser(charge)


def rendre_resultat_externe(texte: str, contexte: ContexteExecution) -> str:
    """Texte posté par Noctis, rendu au modèle comme la sortie d'un outil interne (troncature comprise)."""
    return _rendre_texte(texte, contexte)


def groupes() -> dict[str, str]:
    """Groupe de chaque outil, pour l'écran de sélection. Défini ici : une seconde liste finirait par oublier un outil."""
    return dict(_GROUPES)


def _arguments(brut: object) -> dict[str, Any]:
    """Les arguments arrivent en JSON sérialisé, parfois mal formé. Un JSON invalide devient un résultat d'échec."""
    if isinstance(brut, dict):
        return brut
    if not isinstance(brut, str) or not brut.strip():
        return {}
    try:
        charge = json.loads(brut)
    except json.JSONDecodeError as exc:
        logger.warning("Arguments d'outil illisibles ({}) : {!r}", exc, brut[:200])
        return {}
    return charge if isinstance(charge, dict) else {}


def _rendre_texte(texte: str, contexte: ContexteExecution) -> str:
    """Texte rendu au modèle : entier s'il tient, sinon début + fin et chemin de la sortie complète.

    Le texte complet est écrit dans `.echohub/sorties/` du bac. Si l'écriture échoue, la troncature seule reste.
    """
    if len(texte) <= LONGUEUR_RESULTAT_MAX:
        return texte
    chemin = sorties.ecrire_sortie(contexte.racine_bac, texte)
    rendu = tronque_debut_fin(texte, LONGUEUR_RESULTAT_MAX)
    return f"{rendu}\n[full output: {chemin}]" if chemin else rendu


async def _executer_outil(outil: Outil, arguments: dict[str, Any], contexte: ContexteExecution) -> tuple[bool, str]:
    """Exécute l'outil. Rend (succès, texte) ; ne lève jamais."""
    nom = outil.nom
    try:
        return True, await outil.executer(arguments, contexte)
    except EchecOutil as exc:
        # Échec ATTENDU : le message est déjà rédigé pour le modèle. Le distinguer d'une panne permet au
        # harnais de savoir qu'un tour n'a rien produit.
        logger.info("Outil {} en échec attendu : {}", nom, exc)
        return False, str(exc)
    except Exception as exc:  # noqa: BLE001 — un outil qui explose ne doit pas tuer la génération
        logger.exception("Outil {} a échoué", nom)
        return False, f"Failed: the tool crashed ({exc})."


def _hors_selection(nom: str, contexte: ContexteExecution) -> bool:
    """Session confinée : un outil absent de la sélection de la conversation ne s'exécute pas, différé ou non.

    Sélection vide ou absente (`None`) = aucun outil : une session confinée n'a que ce que la garde de Noctis pose.
    """
    if not contexte.confinee:
        return False
    from backend.chat import depot  # import local : `depot` dépend de `chat.modeles`, chargé par ce paquet

    actifs = depot.lire_reglages(contexte.conversation_id).outils_actifs or []
    return nom not in actifs and PUBLIC.get(nom, nom) not in actifs


def _noms_declares(conversation_id: str | None) -> list[str]:
    """Noms publics des outils réellement déclarés au modèle pour cette conversation (liste de l'erreur d'outil inconnu)."""
    noms = [PUBLIC.get(t["function"]["name"], t["function"]["name"]) for t in format_moteur(conversation_id=conversation_id)]
    return noms or ["none"]


async def executer(nom: str, arguments_bruts: object, contexte: ContexteExecution) -> ResultatOutil:
    """Exécute l'outil demandé. Ne lève jamais : un échec est un résultat rendu au modèle.

    `contexte` porte l'identité de la conversation appelante : le registre la REÇOIT en paramètre.
    """
    arguments = _arguments(arguments_bruts)
    if _hors_selection(nom, contexte):
        logger.warning("Outil {} hors de la sélection d'une session confinée : refusé", nom)
        return ResultatOutil(nom=nom, succes=False, arguments=arguments,
                             texte=f"Tool {nom} is not available in this session; use the listed tools.")
    outil = _OUTILS.get(nom)
    if outil is not None and nom in _ATELIER_SEUL and session_reelle(contexte.conversation_id):
        outil = None  # outil du mode atelier : absent de cette session, traité comme inconnu
    if outil is None:
        connus = ", ".join(_noms_declares(contexte.conversation_id))
        logger.warning("Outil inconnu demandé par le modèle : {}", nom)
        return ResultatOutil(
            nom=nom, succes=False, arguments=arguments,
            texte=f"Failed: there is no tool named `{nom}`. Available tools: {connus}.",
        )
    # Synonymes ramenés à leur nom canonique AVANT exécution. `arguments` garde la forme reçue pour l'affichage.
    normalises = outil.description.normaliser(arguments)
    if normalises != arguments:
        logger.info("Arguments de {} normalisés : {} -> {}", nom, sorted(arguments), sorted(normalises))
    succes, texte = await _executer_outil(outil, normalises, contexte)
    logger.info("Outil {} exécuté ({} caractères rendus)", nom, len(texte))
    return ResultatOutil(nom=nom, succes=succes, arguments=arguments, texte=_rendre_texte(texte, contexte))

