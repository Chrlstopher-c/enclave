"""Routes HTTP du domaine `chat`.

Le routeur ne porte pas le préfixe `/api` : la couche d'assemblage (`main.py`) le monte, comme pour
les autres domaines, ce qui laisse un seul endroit décider de la forme des URL publiques.

Toutes les routes sont `async`. Les accès SQLite qu'elles font sont synchrones, mais ce sont des
lectures indexées sur un fichier local : leur coût est sans commune mesure avec la génération
elle-même, et les exécuter dans un pool de threads multiplierait les connexions SQLite (une par
thread) pour rien.

Traduction des erreurs : un décorateur unique transforme toute `EchoHubError` en réponse HTTP en
s'appuyant sur `statut_http` et `to_dict()`. Aucune table de correspondance n'est réécrite ici —
c'était la promesse de `core.errors`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from functools import wraps
from typing import TYPE_CHECKING, ParamSpec, TypeVar

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import Response, StreamingResponse
import json

from loguru import logger
from pydantic import BaseModel, Field

from backend.chat import annulation, depot, diffusion, flux_sse, generation, profils
from backend.chat.compaction_manuelle import compacter_maintenant
from backend.chat.modeles import (
    ActivationBranche,
    ArbreConversation,
    ConversationDetaillee,
    CreationConversation,
    DemandeCompaction,
    DemandeEdition,
    DemandeGeneration,
    DemandeRejeu,
    EtatBranche,
    InfoCompaction,
    MajConversation,
    MajReglages,
    ModeHybride,
    MessageChat,
    ModeConfinee,
    ReglagesConversation,
    ResumeConversation,
    OutilDisponible,
    SelectionOutils,
    fusionner_reglages,
)
from backend.core import EchoHubError
from backend.projets import LiaisonProjet, chemin_projet
from backend.chat.routes_effacements import routeur as _routeur_effacements
from backend.chat.routes_profils import routeur as _routeur_profils
from backend.chat.routes_externes import routeur as _routeur_externes

if TYPE_CHECKING:
    from backend.chat.port_inference import MessageInference

PREFIXE = "/chat"

routeur = APIRouter(prefix=PREFIXE, tags=["chat"])

_P = ParamSpec("_P")
_R = TypeVar("_R")


def _traduire_erreurs(fonction: Callable[_P, Awaitable[_R]]) -> Callable[_P, Awaitable[_R]]:
    """Convertit les erreurs métier en réponses HTTP, en préservant la signature vue par FastAPI."""

    @wraps(fonction)
    async def enveloppe(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        try:
            return await fonction(*args, **kwargs)
        except EchoHubError as exc:
            logger.warning("{} : {}", fonction.__name__, exc)
            raise HTTPException(status_code=exc.statut_http, detail=exc.to_dict()) from exc

    return enveloppe


@routeur.get("/conversations", response_model=list[ResumeConversation])
@_traduire_erreurs
async def lister_conversations(archivees: bool = Query(default=False)) -> list[ResumeConversation]:
    """Liste les conversations, actives par défaut."""
    return depot.lister_conversations(archivees=archivees)


@routeur.post("/conversations", response_model=ResumeConversation, status_code=status.HTTP_201_CREATED)
@_traduire_erreurs
async def creer_conversation(corps: CreationConversation) -> ResumeConversation:
    """Crée une conversation et ses réglages initiaux, pris dans le profil choisi s'il y en a un."""
    # Un profil disparu (dernier choix mémorisé par le navigateur) n'empêche pas de créer : la conversation part nue.
    profil = None if corps.profil_id is None else profils.lire(corps.profil_id)
    cree = depot.creer_conversation(corps.titre, corps.modele_id, corps.reglages)
    if profil is not None:
        # La création n'écrit que prompt et paramètres : les réglages complets du profil sont posés ensuite.
        depot.ecrire_reglages(cree.id, profils.lier(corps.reglages, profil))
    return cree


@routeur.get("/conversations/{conversation_id}", response_model=ConversationDetaillee)
@_traduire_erreurs
async def lire_conversation(conversation_id: str) -> ConversationDetaillee:
    """Conversation complète : métadonnées, réglages et branche affichée en une réponse.

    `messages` est le chemin actif de l'arbre. Sur une conversation linéaire — toutes celles
    écrites avant les branches — c'est exactement l'historique complet, dans le même ordre.
    """
    conversation = depot.exiger_conversation(conversation_id)
    branche = depot.lire_branche(conversation_id)
    return ConversationDetaillee(
        conversation=conversation,
        reglages=depot.lire_reglages(conversation_id),
        messages=branche.messages,
        feuille_active=branche.feuille_active,
        variantes=branche.variantes,
    )


@routeur.patch("/conversations/{conversation_id}", response_model=ResumeConversation)
@_traduire_erreurs
async def modifier_conversation(conversation_id: str, corps: MajConversation) -> ResumeConversation:
    """Renomme, archive ou change le modèle par défaut d'une conversation."""
    return depot.maj_conversation(conversation_id, corps)


@routeur.delete("/conversations/{conversation_id}")
@_traduire_erreurs
async def supprimer_conversation(conversation_id: str) -> dict[str, bool]:
    """Supprime la conversation, ses messages et ses réglages, après avoir arrêté toute génération."""
    annulation.annuler(conversation_id)
    depot.supprimer_conversation(conversation_id)
    return {"supprimee": True}


@routeur.get("/conversations/{conversation_id}/reglages", response_model=ReglagesConversation)
@_traduire_erreurs
async def lire_reglages(conversation_id: str) -> ReglagesConversation:
    """Prompt système et paramètres d'échantillonnage de la conversation."""
    depot.exiger_conversation(conversation_id)
    return depot.lire_reglages(conversation_id)


@routeur.get("/reglages/defauts", response_model=ReglagesConversation)
@_traduire_erreurs
async def defauts_reglages() -> ReglagesConversation:
    """Réglages d'une conversation neuve : les défauts du modèle, rappelés sous chaque réglage du poste."""
    return ReglagesConversation()


@routeur.patch("/conversations/{conversation_id}/reglages", response_model=ReglagesConversation)
@_traduire_erreurs
async def modifier_reglages(conversation_id: str, corps: MajReglages) -> ReglagesConversation:
    """Fusionne un patch partiel avec les réglages existants. Fournir tous les champs équivaut à un remplacement."""
    actuels = depot.lire_reglages(conversation_id)
    # Modifier les réglages à la main détache la conversation de son profil, en gardant ses valeurs.
    fusionnes = fusionner_reglages(actuels, corps).model_copy(update={"profil_id": None})
    return depot.ecrire_reglages(conversation_id, fusionnes)


@routeur.get("/outils", response_model=list[OutilDisponible])
async def catalogue_outils() -> list[OutilDisponible]:
    """Outils du registre, avec leur groupe et ce que leur déclaration coûte en tokens.

    Le coût est MESURÉ avec le tokenizer du modèle chargé, jamais estimé sur un ratio
    caractères/tokens : sur un vocabulaire de 248 320 entrées, l'estimation se trompe assez pour
    faire croire qu'un outil est gratuit. Sans modèle chargé, le champ vaut `null` — une absence
    nommée plutôt qu'un zéro qui se lirait comme « ne coûte rien ».
    """
    from backend.outils import descriptions, groupes

    familles = groupes()
    couts = await _couts_declarations([d.vers_format_moteur() for d in descriptions()])
    return [
        OutilDisponible(
            nom=description.nom,
            description=description.description,
            groupe=familles.get(description.nom, "autre"),
            tokens_definition=cout,
        )
        for description, cout in zip(descriptions(), couts, strict=True)
    ]


async def _couts_declarations(declarations: list[dict[str, object]]) -> list[int | None]:
    """Coût en tokens de chaque déclaration, ou `None` partout si rien n'est mesurable."""
    from backend.inference import superviseur

    textes = [json.dumps(declaration, ensure_ascii=False) for declaration in declarations]
    try:
        comptage = await superviseur.compter_tokens(textes)
    except Exception as exc:  # noqa: BLE001 — un coût est un confort, jamais une condition
        logger.debug("Coût des déclarations d'outils non mesurable ({}) : champ laissé vide.", exc)
        return [None] * len(textes)
    if not comptage.possible or len(comptage.tokens) != len(textes):
        return [None] * len(textes)
    return list(comptage.tokens)


@routeur.get("/conversations/{conversation_id}/outils", response_model=SelectionOutils)
@_traduire_erreurs
async def lire_outils(conversation_id: str) -> SelectionOutils:
    """Outils actifs de la conversation. `null` = tous, `[]` = aucun."""
    depot.exiger_conversation(conversation_id)
    return SelectionOutils(outils_actifs=depot.lire_reglages(conversation_id).outils_actifs)


@routeur.patch("/conversations/{conversation_id}/outils", response_model=SelectionOutils)
@_traduire_erreurs
async def modifier_outils(conversation_id: str, corps: SelectionOutils) -> SelectionOutils:
    """Remplace la sélection. Un nom inconnu du registre est accepté puis ignoré à l'usage.

    Refuser à l'enregistrement rendrait invalide un réglage écrit hier dès qu'un outil est renommé,
    et l'utilisateur perdrait toute sa sélection pour un seul nom devenu obsolète.
    """
    actuels = depot.lire_reglages(conversation_id)
    ecrits = depot.ecrire_reglages(
        conversation_id, actuels.model_copy(update={"outils_actifs": corps.outils_actifs, "profil_id": None}))
    return SelectionOutils(outils_actifs=ecrits.outils_actifs)


@routeur.get("/conversations/{conversation_id}/confinee", response_model=ModeConfinee)
@_traduire_erreurs
async def lire_confinee(conversation_id: str) -> ModeConfinee:
    """Garde réseau de la session locale (posée par Noctis)."""
    depot.exiger_conversation(conversation_id)
    return ModeConfinee(confinee=depot.lire_reglages(conversation_id).confinee)


@routeur.patch("/conversations/{conversation_id}/confinee", response_model=ModeConfinee)
@_traduire_erreurs
async def modifier_confinee(conversation_id: str, corps: ModeConfinee) -> ModeConfinee:
    """Active ou coupe la garde réseau ; pris en compte dès l'outil suivant."""
    actuels = depot.lire_reglages(conversation_id)
    ecrits = depot.ecrire_reglages(conversation_id, actuels.model_copy(update={"confinee": corps.confinee}))
    return ModeConfinee(confinee=ecrits.confinee)


@routeur.get("/conversations/{conversation_id}/flux")
@_traduire_erreurs
async def rejoindre_flux(conversation_id: str) -> Response:
    """Se raccroche à la génération EN COURS (déjà-produit puis direct) ; 204 s'il n'y en a pas."""
    depot.exiger_conversation(conversation_id)
    publication = diffusion.en_cours(conversation_id)
    if publication is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return StreamingResponse(_encoder_rejointe(publication), media_type=flux_sse.TYPE_MEDIA_SSE,
                             headers=flux_sse.ENTETES_SSE)


@routeur.post("/conversations/{conversation_id}/compacter", response_model=InfoCompaction)
@_traduire_erreurs
async def compacter(conversation_id: str, corps: DemandeCompaction) -> InfoCompaction:
    """Compaction manuelle (`/compact [instructions]`) de la branche affichée, tout de suite."""
    depot.exiger_conversation(conversation_id)
    return await compacter_maintenant(conversation_id, corps.instructions)


@routeur.get("/conversations/{conversation_id}/projet")
@_traduire_erreurs
async def lire_projet(conversation_id: str) -> LiaisonProjet:
    """Projet confié à la conversation, `null` si aucun."""
    depot.exiger_conversation(conversation_id)
    return LiaisonProjet(projet=depot.lire_reglages(conversation_id).projet)


@routeur.patch("/conversations/{conversation_id}/projet")
@_traduire_erreurs
async def modifier_projet(conversation_id: str, corps: LiaisonProjet) -> LiaisonProjet:
    """Confie un projet existant à la conversation (`null` le lui retire). Un nom inconnu est refusé."""
    projet = corps.projet
    if projet is not None:
        chemin_projet(projet)
    actuels = depot.lire_reglages(conversation_id)
    ecrits = depot.ecrire_reglages(conversation_id, actuels.model_copy(update={"projet": projet}))
    logger.info("Conversation {} : projet {}", conversation_id, ecrits.projet or "retiré")
    return LiaisonProjet(projet=ecrits.projet)


@routeur.get("/conversations/{conversation_id}/hybride")
@_traduire_erreurs
async def lire_hybride(conversation_id: str) -> ModeHybride:
    """Mode hybride de la conversation (le modèle local pilote, Haiku écrit le code)."""
    depot.exiger_conversation(conversation_id)
    return ModeHybride(hybride=depot.lire_reglages(conversation_id).hybride)


@routeur.patch("/conversations/{conversation_id}/hybride")
@_traduire_erreurs
async def modifier_hybride(conversation_id: str, corps: ModeHybride) -> ModeHybride:
    """Active ou coupe le mode hybride ; pris en compte dès le tour suivant."""
    actuels = depot.lire_reglages(conversation_id)
    ecrits = depot.ecrire_reglages(conversation_id, actuels.model_copy(update={"hybride": corps.hybride}))
    logger.info("Conversation {} : mode hybride {}", conversation_id, "actif" if ecrits.hybride else "coupé")
    return ModeHybride(hybride=ecrits.hybride)


@routeur.get("/conversations/{conversation_id}/messages", response_model=list[MessageChat])
@_traduire_erreurs
async def lister_messages(conversation_id: str) -> list[MessageChat]:
    """Chemin actif, de la racine à la feuille affichée, dans l'ordre d'écriture."""
    depot.exiger_conversation(conversation_id)
    return depot.lister_messages(conversation_id)


@routeur.get("/conversations/{conversation_id}/branche", response_model=EtatBranche)
@_traduire_erreurs
async def lire_branche(conversation_id: str) -> EtatBranche:
    """Vue courante : chemin actif, feuille, et variantes de chaque message du chemin."""
    depot.exiger_conversation(conversation_id)
    return depot.lire_branche(conversation_id)


@routeur.post("/conversations/{conversation_id}/branche", response_model=EtatBranche)
@_traduire_erreurs
async def activer_branche(conversation_id: str, corps: ActivationBranche) -> EtatBranche:
    """Bascule la vue vers la branche contenant ce message, et rend la vue obtenue.

    Sert les flèches « ‹ 2 / 3 › » du frontend : on lui envoie l'identifiant de la variante
    choisie, il reçoit le chemin complet à afficher — il n'a aucun arbre à reconstruire.
    """
    depot.exiger_conversation(conversation_id)
    return depot.activer_branche(conversation_id, corps.message_id)


@routeur.get("/conversations/{conversation_id}/arbre", response_model=ArbreConversation)
@_traduire_erreurs
async def lire_arbre(conversation_id: str) -> ArbreConversation:
    """Tous les messages, branches abandonnées comprises : rien n'est perdu, et ça se vérifie."""
    return depot.lire_arbre(conversation_id)


@routeur.delete("/conversations/{conversation_id}/messages")
@_traduire_erreurs
async def vider_messages(conversation_id: str) -> dict[str, int]:
    """Vide l'historique en conservant la conversation et ses réglages."""
    return {"supprimes": depot.supprimer_messages(conversation_id)}


@routeur.post("/conversations/{conversation_id}/generer", response_class=StreamingResponse)
@_traduire_erreurs
async def generer(conversation_id: str, corps: DemandeGeneration) -> StreamingResponse:
    """Ouvre un flux SSE de génération.

    La préparation est faite avant de rendre la réponse : une conversation inconnue ou une
    génération déjà en cours restent de vrais statuts HTTP (404, 409). Passé ce point, les en-têtes
    sont partis et tout échec devient un événement `erreur` dans le flux.
    """
    return _flux(generation.preparer(conversation_id, corps))


@routeur.post("/conversations/{conversation_id}/messages/{message_id}/rejouer", response_class=StreamingResponse)
@_traduire_erreurs
async def rejouer_message(conversation_id: str, message_id: str, corps: DemandeRejeu) -> StreamingResponse:
    """Rejoue un message dans une sous-branche, et streame la réponse obtenue.

    Sur une réponse du modèle : une nouvelle réponse naît sous le même parent, l'ancienne reste
    accessible en variante. Sur un message utilisateur : son texte est renvoyé tel quel dans une
    branche sœur. Dans les deux cas, l'existant est conservé.
    """
    return _flux(generation.preparer_rejeu(conversation_id, message_id, corps))


@routeur.post("/conversations/{conversation_id}/messages/{message_id}/editer", response_class=StreamingResponse)
@_traduire_erreurs
async def editer_message(conversation_id: str, message_id: str, corps: DemandeEdition) -> StreamingResponse:
    """Édite un message utilisateur : nouvelle branche depuis son parent, puis génération.

    L'historique n'est jamais réécrit — le message d'origine et la réponse qu'il avait obtenue
    restent lisibles dans l'arbre. Éditer une réponse du modèle est refusé (422).
    """
    return _flux(generation.preparer_edition(conversation_id, message_id, corps))


def _flux(preparation: generation.PreparationGeneration) -> StreamingResponse:
    """Enveloppe SSE commune : un seul endroit décide des en-têtes et du type de média."""
    return StreamingResponse(
        _encoder_flux(preparation),
        media_type=flux_sse.TYPE_MEDIA_SSE,
        headers=flux_sse.ENTETES_SSE,
    )


async def _encoder_flux(preparation: generation.PreparationGeneration) -> AsyncIterator[str]:
    async for evenement in generation.diffuser(preparation):
        yield flux_sse.encoder(evenement)


async def _encoder_rejointe(publication: diffusion.Diffusion) -> AsyncIterator[str]:
    async for evenement in publication.abonner():
        yield flux_sse.encoder(evenement)


@routeur.post("/conversations/{conversation_id}/annuler")
@_traduire_erreurs
async def annuler_generation(conversation_id: str) -> dict[str, bool]:
    """Demande l'arrêt de la génération en cours. `annulee` vaut `false` s'il n'y en avait aucune."""
    depot.exiger_conversation(conversation_id)
    return {"annulee": await annulation.annuler_et_attendre(conversation_id)}


class ConsigneGlissee(BaseModel):
    """Message écrit pendant que l'agent travaille : lu à la fin de son étape en cours."""

    id: str = Field(min_length=1, max_length=64, pattern=r"^[\w-]+$")
    texte: str = Field(min_length=1, max_length=20_000)


@routeur.post("/conversations/{conversation_id}/consignes")
@_traduire_erreurs
async def glisser_consigne(conversation_id: str, corps: ConsigneGlissee) -> dict[str, bool]:
    """`acceptee` vaut `false` sans génération en cours : l'interface l'envoie alors comme un message."""
    from backend.inference import consignes

    depot.exiger_conversation(conversation_id)
    if not annulation.est_active(conversation_id):
        return {"acceptee": False}
    consignes.deposer(conversation_id, corps.id, corps.texte)
    return {"acceptee": True}


@routeur.get("/conversations/{conversation_id}/contexte")
@_traduire_erreurs
async def mesurer_contexte(conversation_id: str) -> dict[str, object]:
    """Occupation de la fenêtre pour ce que la génération enverrait VRAIMENT au prochain message.

    Socle et prompt système, définitions d'outils, historique déplié et budgété, compaction active : la
    même construction que `generation`. L'ancienne mesure (`/inference/contexte`) ne voyait ni le socle ni
    les outils et retirait les sorties d'outils — 24K affichés pour un contexte bien plus lourd (2026-11-10).
    """
    from backend.chat import compaction
    from backend.chat.generation import contexte_de_branche

    depot.exiger_conversation(conversation_id)
    contexte = contexte_de_branche(conversation_id, depot.feuille_active(conversation_id))
    active = depot.lire_compaction_active(conversation_id, {a.id for a in contexte.ancres})
    messages = compaction.appliquer(contexte.entete, contexte.ancres, active)
    return await _mesure_contexte(messages, contexte, conversation_id)


@routeur.get("/socle/contexte")
@_traduire_erreurs
async def mesurer_socle() -> dict[str, object]:
    """Poids du socle réel sans conversation (volet Configuration hors session) : même mesure, historique vide."""
    from backend.chat import compaction
    from backend.chat.generation import contexte_hors_session

    contexte = contexte_hors_session()
    return await _mesure_contexte(compaction.appliquer(contexte.entete, [], None), contexte, None)


async def _mesure_contexte(
    messages: list[MessageInference], contexte: "generation._ContexteConstruit", conversation_id: str | None,
) -> dict[str, object]:
    """Occupation mesurée par le moteur, complétée du détail par bloc ; non mesurable si le moteur ne sait pas."""
    from backend.chat import port_inference

    mesurer = getattr(port_inference.obtenir_moteur(), "mesurer_detail", None)
    detail = await mesurer(messages) if mesurer is not None else None
    blocs = await _detail_blocs(conversation_id, contexte)
    if detail is None:
        return {**blocs, "mesurable": False, "raison": "Le moteur ne sait pas mesurer le contexte.", "postes": [],
                "avertissements": [], "moteur": None, "modele": None, "contexte_total": None,
                "contexte_plan": None, "tokens_mesures": None, "tokens_libres": None, "depassement_tokens": None}
    return {**detail, **blocs}


async def _compter_textes(textes: list[str]) -> list[int | None]:
    """Jetons de chaque texte au tokenizer du modèle chargé ; `None` partout si rien n'est mesurable."""
    from backend.inference import superviseur

    actif = getattr(superviseur, "_actif", None)
    if actif is None:
        return [None] * len(textes)
    comptage = await actif.compter_tokens(textes)
    if not comptage.possible or len(comptage.tokens_par_texte) != len(textes):
        return [None] * len(textes)
    return list(comptage.tokens_par_texte)


async def _detail_blocs(conversation_id: str | None, contexte: "generation._ContexteConstruit") -> dict[str, object]:
    """Détail par bloc du prompt système et des définitions d'outils, pour le volet Configuration."""
    from backend.outils import format_moteur
    from backend.outils.socle_detail import detail_par_bloc

    definitions = [json.dumps(d, ensure_ascii=False)
                   for d in format_moteur(contexte.outils_actifs, hybride=contexte.hybride,
                                          conversation_id=conversation_id)]
    return await detail_par_bloc(contexte.entete, definitions, _compter_textes)

routeur.include_router(_routeur_effacements)
routeur.include_router(_routeur_profils)
routeur.include_router(_routeur_externes)
