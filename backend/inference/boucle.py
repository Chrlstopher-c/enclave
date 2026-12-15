"""La boucle d'outils : un tour du modèle, puis ses appels ou sa fin, jusqu'à la clôture.

Les messages sont modifiés EN PLACE : la boucle, la compaction et les relances partagent la même liste.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from loguru import logger

from backend.inference import boucle_texte, budget_reflexion, externes, voix
from backend.inference.activite import Ecriture
from backend.inference.appels import appels_demandes, appels_natifs, ecriture_anticipee, jouer_appels
from backend.inference.compaction_boucle import compacter_si_besoin, demarrer
from backend.inference.diffusion import diffuser_sans_outils, diffuser_tour
from backend.inference.engines_adapters import superviseur
from backend.inference.engines_adapters.contrat import MessageChat, OptionsGeneration
from backend.inference.entree import modele_servi, socle_outils_json, taches
from backend.inference.harnais import DEFAUT, OUTILS_ECRITURE, EtatBoucle, budget_epuise
from backend.inference.harnais_outils import BALISE_FIN_ETAPE, _sans_appels_outils, reflexion_passee_du_modele
from backend.inference.hygiene_historique import pour_le_modele
from backend.inference.relances import consigne_de_relance, rearmer, relancer, retirer_relances
from backend.inference.reprise import AVERTISSEMENT_FENETRE_PLEINE

if TYPE_CHECKING:
    from backend.outils.contrat import ContexteExecution

FENETRE, BOUCLE_TEXTE, APPELS, SANS_APPEL = "fenetre", "boucle_texte", "appels", "sans_appel"

CONSIGNE_APRES_FENETRE = (
    "Your last turn was cut off: the context window was full. Older work has been summarized above. Continue "
    "the task from where you stopped; if you were writing a file, write it again in full."
)
CONSIGNE_RETRAIT = (
    "Tools are removed for this turn. Say where you stand now: one precise question for the user, or "
    "`blocked: <reason>` if you cannot go on. Do not announce any further step."
)
NOTE_ARRET_VISIBLE = (
    "\n\n*[Arrêt automatique : le même appel revient sans progrès. "
    "Outils retirés pour faire le point.]*\n\n"
)
# Injecté quand AUCUN appel du tour n'a abouti : sans lui, le modèle annonce un fichier qui n'existe pas.
_AUCUN_OUTIL_ABOUTI = (
    "None of the tool calls in this turn succeeded: no file was written, read, or shown. Answer the user now, in "
    "French, using only what you actually have. Say plainly that the operation failed. Do NOT claim a file was "
    "created, and do NOT refer to a card or an attachment."
)


async def boucle_outils(
    messages: list[MessageChat], options: OptionsGeneration, outils: list[dict[str, Any]], contexte: ContexteExecution,
) -> AsyncIterator[dict[str, Any]]:
    """Les tours d'outils, puis la clôture si la boucle est coupée. Rend aussi `tokens` par tour."""
    etat = _nouvel_etat(messages, outils, contexte)
    while not budget_epuise(etat):
        _debut_de_tour(messages, contexte, etat)
        yield {"activite": etat.activite.instantane(force=True)}
        async for morceau in diffuser_tour(messages, budget_reflexion.options_du_tour(options, etat.issue_tour), etat):
            yield morceau
        issue, appels = _clore_tour(etat, bool(outils))
        if issue == FENETRE:
            note = await _compacter_fenetre_pleine(messages, etat)
            if note is None:
                yield {"texte": AVERTISSEMENT_FENETRE_PLEINE}
                return
            yield {"texte": note}
        elif issue == BOUCLE_TEXTE:
            if not _couper_boucle_texte(messages, etat):
                break
            yield {"texte": BALISE_FIN_ETAPE}
        elif issue == APPELS:
            async for etape in _tour_avec_appels(messages, appels, contexte, etat):
                yield etape
            if etat.repetition.retrait:
                break
        else:
            async for etape in _tour_sans_appel(messages, contexte, etat):
                yield etape
            if etat.termine:
                modele = _modele_du_tour(etat)
                if modele is not None:
                    yield {"modele_tour": modele}
                return
    async for morceau in _cloturer(messages, options, etat):
        yield morceau


def _nouvel_etat(messages: list[MessageChat], outils: list[dict[str, Any]], contexte: ContexteExecution) -> EtatBoucle:
    projet = contexte.projet is not None
    return EtatBoucle(
        harnais=DEFAUT, outils_declares=outils or None, mode_projet=projet,
        pre_remplissage_permis=_moteur_pre_remplit(), ecrire_tot=_ecriture_anticipee_si_locale(contexte),
        compaction=demarrer(messages, projet=projet, socle_outils=socle_outils_json(
            contexte.hybride, contexte.conversation_id) if outils else ""),
    )


def _ecriture_anticipee_si_locale(contexte: ContexteExecution) -> Ecriture | None:
    """Pas d'écriture anticipée si un outil d'écriture est confié à Noctis : EchoHub n'écrit jamais ses fichiers."""
    if any(externes.est_externe(contexte.conversation_id, nom) for nom in OUTILS_ECRITURE):
        return None
    return ecriture_anticipee(contexte)


def _moteur_pre_remplit() -> bool:
    """Le moteur continue-t-il un tour d'assistant ouvert ? Un superviseur de test l'ignore : non."""
    accepte = getattr(superviseur, "accepte_pre_remplissage", None)
    return bool(accepte()) if callable(accepte) else False


def _debut_de_tour(messages: list[MessageChat], contexte: ContexteExecution, etat: EtatBoucle) -> None:
    """Un tour commence : les avis des commandes de fond entrent (sauf pendant un pré-remplissage)."""
    etat.tours_faits += 1
    etat.activite.relecture(None)
    if not etat.pre_rempli:
        messages.extend(voix.avis_fond(contexte.conversation_id))


def _clore_tour(etat: EtatBoucle, outils_actifs: bool) -> tuple[str, list[dict[str, Any]]]:
    """Un tour finit : ce qu'il exige ensuite — compacter, couper une répétition, jouer des appels, ou finir."""
    etat.activite.fin_de_tour()
    etat.issue_tour = "relance"
    if etat.fenetre_pleine:
        return FENETRE, []
    if etat.boucle_texte is not None:
        return BOUCLE_TEXTE, []
    appels = appels_demandes(etat.texte_recu) if outils_actifs else []
    return (APPELS if appels else SANS_APPEL), appels


async def _compacter_fenetre_pleine(messages: list[MessageChat], etat: EtatBoucle) -> str | None:
    """Le tour a buté sur la fenêtre : on garde ce qu'il avait écrit, on compacte, la tâche continue."""
    etat.fenetre_pleine = False
    etat.modele_fiable = False
    partiel = pour_le_modele(_sans_appels_outils(etat.texte_recu)).strip()
    if partiel:
        messages.append(MessageChat(role="assistant", content=partiel[-4_000:]))
    messages.append(voix.message(CONSIGNE_APRES_FENETRE))
    return await compacter_si_besoin(messages, etat.compaction, etape_terminee=True, forcer=True)


def _couper_boucle_texte(messages: list[MessageChat], etat: EtatBoucle) -> bool:
    """Tour coupé pour répétition : une seule copie du passage reste, et le modèle est sommé de vérifier.

    Rend `False` quand les coupures sont épuisées : la boucle clôture plutôt que de recommencer sans fin.
    """
    bloc, etat.boucle_texte = etat.boucle_texte or "", None
    etat.coupures_boucle += 1
    if etat.coupures_boucle > boucle_texte.COUPURES_MAX:
        logger.warning("Boucle de texte récidivante ({} coupures) : clôture.", etat.coupures_boucle)
        return False
    tronque = pour_le_modele(boucle_texte.tronquer(etat.texte_recu, bloc))
    messages[:] = [*_sans_reflexion(messages), MessageChat(role="assistant", content=tronque),
                   voix.message(boucle_texte.consigne(bloc))]
    return True


def _modele_du_tour(etat: EtatBoucle) -> list[dict[str, Any]] | None:
    """Messages exacts du dernier appel, suivis de sa réponse : le préfixe que le moteur garde en cache.

    Rendus seulement si rien n'a changé hors de cet appel (compaction, reprise, pré-remplissage).
    """
    if etat.envoi is None or not etat.modele_fiable or etat.pre_rempli:
        return None
    reponse = MessageChat(role="assistant", content=etat.texte_recu)
    return [message.model_dump(mode="json", exclude_none=True) for message in [*etat.envoi, reponse]]


def _sans_reflexion(messages: list[MessageChat]) -> list[MessageChat]:
    """Réflexion passée selon le modèle servi : même règle que la reconstruction de l'historique (`entree`)."""
    return reflexion_passee_du_modele(messages, modele_servi())


async def _tour_avec_appels(
    messages: list[MessageChat], appels: list[dict[str, Any]], contexte: ContexteExecution, etat: EtatBoucle,
) -> AsyncIterator[dict[str, Any]]:
    """Le tour d'assistant porte ses appels (sans balisage), puis les appels sont joués."""
    yield {"texte": BALISE_FIN_ETAPE}
    messages[:] = [
        *_sans_reflexion(retirer_relances(messages, etat)),
        MessageChat(role="assistant", content=pour_le_modele(_sans_appels_outils(etat.texte_recu)),
                    tool_calls=appels_natifs(appels, etat)),
    ]
    async for etape in _jouer_tour_outil(appels, messages, contexte, etat):
        yield etape
    for etape in _lire_consignes(messages, contexte):
        yield etape


async def _jouer_tour_outil(
    appels: list[dict[str, Any]], messages: list[MessageChat], contexte: ContexteExecution, etat: EtatBoucle,
) -> AsyncIterator[dict[str, Any]]:
    """Joue les appels, prépare le tour suivant (compaction de fin d'étape, activité) et réarme les relances."""
    rearmer(etat)
    ouvertes_avant = len(etat.taches_ouvertes or [])
    async for etape in jouer_appels(appels, messages, contexte, etat):
        yield etape
    etat.issue_tour = "succes" if etat.dernier_succes else "echec"
    # Fin d'étape au sens de Quart : une tâche s'est fermée pendant ce tour.
    etape_terminee = etat.taches_ouvertes is not None and len(etat.taches_ouvertes) < ouvertes_avant
    etat.compaction.suivi = etat.activite.suivre_compaction
    tache = asyncio.create_task(compacter_si_besoin(messages, etat.compaction, etape_terminee, taches(contexte)))
    async for instantane in etat.activite.battements(tache):
        yield {"activite": instantane}
    note = tache.result()
    if note is not None:
        etat.modele_fiable = False
        yield {"texte": note}
    if etat.compaction.occupation is not None and etat.compaction.fenetre:
        etat.activite.contexte = {"tokens": etat.compaction.occupation, "total": etat.compaction.fenetre}
        yield {"activite": etat.activite.instantane(force=True)}


async def _tour_sans_appel(messages: list[MessageChat], contexte: ContexteExecution,
                           etat: EtatBoucle) -> AsyncIterator[dict[str, Any]]:
    """Un tour sans appel : relancé selon les trois relances, ou la réponse est finie."""
    texte = etat.texte_recu
    consigne = consigne_de_relance(texte, etat)
    if consigne is None and not _consignes_en_attente(contexte):
        etat.termine = True
        return
    if consigne is None:
        messages.append(MessageChat(role="assistant", content=pour_le_modele(texte)))
    else:
        messages[:] = relancer(messages, texte, consigne, etat)
    yield {"texte": BALISE_FIN_ETAPE}
    if not etat.pre_rempli:
        for etape in _lire_consignes(messages, contexte):
            yield etape


async def _cloturer(messages: list[MessageChat], options: OptionsGeneration,
                    etat: EtatBoucle) -> AsyncIterator[dict[str, Any]]:
    """Tour final sans outil, quand la boucle est coupée. La voix du harnais dit pourquoi, et dit quoi faire."""
    logger.warning("Clôture sans outil (retrait : {}, appels réussis : {}).", etat.repetition.retrait, etat.aboutis)
    if etat.repetition.retrait:
        messages.append(voix.message(CONSIGNE_RETRAIT))
        yield {"texte": NOTE_ARRET_VISIBLE}
    if etat.aboutis == 0:
        logger.warning("Aucun outil abouti sur ce tour : clôture avec consigne explicite.")
        messages.append(voix.message(_AUCUN_OUTIL_ABOUTI))
    yield {"texte": BALISE_FIN_ETAPE}
    async for morceau in diffuser_sans_outils(messages, options):
        yield morceau


def _consignes_en_attente(contexte: ContexteExecution) -> bool:
    from backend.inference import consignes

    return bool(consignes._files.get(contexte.conversation_id))


def _lire_consignes(messages: list[MessageChat], contexte: ContexteExecution) -> list[dict[str, Any]]:
    """Messages glissés pendant l'étape : ajoutés au contexte, et tracés dans la réponse."""
    from backend.inference import consignes

    lues = consignes.prendre(contexte.conversation_id)
    for consigne in lues:
        messages.append(MessageChat(role="user", content=consignes.pour_le_modele(consigne.texte)))
    return [{"texte": consignes.balise(consigne)} for consigne in lues]


__all__ = ["CONSIGNE_APRES_FENETRE", "CONSIGNE_RETRAIT", "boucle_outils"]
