"""Un tour du moteur, diffusé au fil de l'eau, et repris si le moteur l'a coupé faute de place.

`recu` sert deux fois : il porte le texte où chercher les appels d'outils, et sa longueur EST le compte de
tokens du tour. Une coupure par la fenêtre reprend le tour là où il s'est arrêté, par un tour d'assistant
suivi de la voix du harnais : forme qui marche avec tous les gabarits.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from loguru import logger

from backend.inference import voix
from backend.inference.boucle_texte import bloc_repete
from backend.inference.engines_adapters import superviseur
from backend.inference.engines_adapters.contrat import (
    CauseEchec,
    MessageChat,
    MorceauGeneration,
    OptionsGeneration,
)
from backend.inference.engines_adapters.diagnostic import EchecChargement
from backend.inference.entree import socle_outils_json
from backend.inference.forme_messages import un_seul_systeme
from backend.inference.harnais import EtatBoucle
from backend.inference.activite import SuiviActivite, progression
from backend.inference.hygiene_historique import sans_balises_imitees
from backend.inference.pre_remplissage import sans_echo
from backend.inference.reprise import (
    AVERTISSEMENT_FENETRE_PLEINE,
    CONSIGNE_REPRISE,
    CONTINUATIONS_MAX,
    MARGE_CONTINUATION_TOKENS,
)

# Surveiller la boucle tous les N jetons : assez souvent pour couper tôt, assez peu pour rester gratuit.
_PAS_BOUCLE_TEXTE = 32


async def diffuser_tour(messages: list[MessageChat], options: OptionsGeneration,
                        etat: EtatBoucle) -> AsyncIterator[dict[str, Any]]:
    """Un tour de la boucle d'outils. Pré-rempli, son écho de l'annonce est retiré avant l'écran."""
    recu: list[str] = []
    etat.envoi = list(messages)
    flux = sans_balises_imitees(diffuser_complet(messages, options, etat.outils_declares, recu, etat))
    if etat.pre_rempli:
        flux = sans_echo(flux, etat.texte_pre_rempli)
    async for morceau in flux:
        yield morceau
    yield {"tokens": len(recu)}
    etat.texte_recu = "".join(recu)


async def diffuser_sans_outils(
    messages: list[MessageChat], options: OptionsGeneration,
) -> AsyncIterator[dict[str, Any]]:
    """Tour de clôture : aucun outil déclaré, la réponse finale seulement."""
    recu: list[str] = []
    async for morceau in sans_balises_imitees(diffuser_complet(messages, options, None, recu)):
        yield morceau
    yield {"tokens": len(recu)}


async def diffuser_complet(
    messages: list[MessageChat], options: OptionsGeneration, outils: list[dict[str, Any]] | None,
    recu: list[str], etat: EtatBoucle | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Diffuse un tour et le REPREND tant que le moteur l'a coupé faute de place.

    `length` recouvre deux causes : fenêtre pleine, ou plafond demandé. Reprendre dans le second cas
    passerait outre un réglage voulu ; `max_tokens` absent veut dire « aucun plafond ».
    """
    raisons: list[str | None] = []
    try:
        async for morceau in _diffuser(messages, options, outils, recu, raisons, etat):
            yield morceau
    except EchecChargement as exc:
        if exc.diagnostic.cause is not CauseEchec.CONTEXTE_TROP_GRAND or not _signaler_pleine(etat):
            raise
        logger.warning("Requête refusée, fenêtre pleine : compaction forcée par la boucle.")
        return
    if options.max_tokens is not None:
        if raisons and raisons[-1] == "length":
            logger.info("Réponse arrêtée au plafond demandé ({} tokens) : pas de reprise.", options.max_tokens)
        return
    async for morceau in _reprendre(messages, options, outils, recu, raisons, etat):
        yield morceau


async def _reprendre(
    messages: list[MessageChat], options: OptionsGeneration, outils: list[dict[str, Any]] | None,
    recu: list[str], raisons: list[str | None], etat: EtatBoucle | None,
) -> AsyncIterator[dict[str, Any]]:
    """Reprises d'une réponse coupée par la fenêtre, bornées par `CONTINUATIONS_MAX`."""
    for essai in range(CONTINUATIONS_MAX):
        if not raisons or raisons[-1] != "length":
            return
        if etat is not None:
            etat.modele_fiable = False
        suite = prompt_de_reprise(messages, recu)
        libres = await tokens_libres(suite)
        if libres is not None and libres < MARGE_CONTINUATION_TOKENS:
            logger.warning("Reprise impossible : {} tokens libres dans la fenêtre.", libres)
            if not _signaler_pleine(etat):
                yield {"texte": AVERTISSEMENT_FENETRE_PLEINE}
            return
        logger.info("Réponse coupée par la fenêtre : reprise {}/{}.", essai + 1, CONTINUATIONS_MAX)
        raisons.clear()
        try:
            async for morceau in _diffuser(suite, options, outils, recu, raisons, etat):
                yield morceau
        except EchecChargement as exc:
            if exc.diagnostic.cause is not CauseEchec.CONTEXTE_TROP_GRAND:
                raise
            logger.warning("Reprise refusée par le moteur, fenêtre pleine : arrêt propre.")
            if not _signaler_pleine(etat):
                yield {"texte": AVERTISSEMENT_FENETRE_PLEINE}
            return
    logger.warning("Borne de {} reprises atteinte : la réponse reste incomplète.", CONTINUATIONS_MAX)
    yield {"texte": AVERTISSEMENT_FENETRE_PLEINE}


def prompt_de_reprise(messages: list[MessageChat], recu: list[str]) -> list[MessageChat]:
    """Le partiel devient un tour d'assistant, suivi de la consigne de reprise."""
    return [*messages, MessageChat(role="assistant", content="".join(recu)),
            voix.message(CONSIGNE_REPRISE)]


def _signaler_pleine(etat: EtatBoucle | None) -> bool:
    """Dans une tâche d'outils, une fenêtre pleine n'arrête rien : la boucle compacte et reprend."""
    if etat is None or etat.outils_declares is None:
        return False
    etat.fenetre_pleine = True
    return True


async def tokens_libres(messages: list[MessageChat]) -> int | None:
    """Place restante dans la fenêtre, ou `None` si elle n'est pas mesurable (la reprise se tente alors)."""
    try:
        occupation = await superviseur.compter_contexte(socle_outils_json(), messages)
    except Exception as exc:  # noqa: BLE001 — une mesure absente ne doit jamais couper la réponse
        logger.warning("Place restante non mesurable ({}) : reprise tentée quand même.", exc)
        return None
    return occupation.tokens_libres if occupation.mesurable else None


async def _diffuser(
    messages: list[MessageChat], options: OptionsGeneration, outils: list[dict[str, Any]] | None,
    recu: list[str], raisons: list[str | None], etat: EtatBoucle | None,
) -> AsyncIterator[dict[str, Any]]:
    """Un tour de moteur, token par token. Interrompu si la boucle de texte a trouvé une répétition."""
    from backend.outils.noms_publics import publier_messages, publier_outils

    envoyes = un_seul_systeme(publier_messages(messages))
    flux = superviseur.generer(envoyes, options, publier_outils(outils))
    try:
        async for morceau in flux:
            async for sortie in _sorties(morceau, recu, raisons, etat):
                yield sortie
            if etat is not None and etat.boucle_texte is not None:
                break
    finally:
        await flux.aclose()


async def _sorties(
    morceau: MorceauGeneration, recu: list[str], raisons: list[str | None], etat: EtatBoucle | None,
) -> AsyncIterator[dict[str, Any]]:
    """Ce qu'un morceau du moteur produit pour l'écran, en tenant `recu` et `raisons` à jour."""
    suivi = etat.activite if etat is not None else None
    if suivi is not None:
        await _suivre(suivi, morceau, etat)
        instantane = suivi.instantane()
        if instantane is not None:
            yield {"activite": instantane}
    if morceau.type == "token" and morceau.contenu:
        recu.append(morceau.contenu)
        yield {"texte": morceau.contenu}
        _guetter_boucle(recu, etat)
    elif morceau.type == "erreur":
        logger.error("Génération interrompue par le moteur : {}", morceau.contenu)
        raise RuntimeError(morceau.contenu or "Le moteur a interrompu la génération.")
    elif morceau.type == "fin":
        raisons.append(morceau.raison_arret)


async def _suivre(suivi: SuiviActivite, morceau: MorceauGeneration, etat: EtatBoucle | None) -> None:
    """Nourrit le suivi d'activité : texte visible, ou progression (appel d'outil en cours d'écriture)."""
    if morceau.type == "token" and morceau.contenu:
        suivi.compter(1, progression=False)
        suivi.texte(morceau.contenu)
    elif morceau.type == "progression":
        await progression(suivi, morceau.details, etat.ecrire_tot if etat is not None else None)


def _guetter_boucle(recu: list[str], etat: EtatBoucle | None) -> None:
    """Note dans `etat` le passage répété si le tour récite en boucle (voir `boucle_texte`)."""
    if etat is None or len(recu) % _PAS_BOUCLE_TEXTE:
        return
    bloc = bloc_repete("".join(recu[-1200:]))
    if bloc is not None:
        logger.warning("Boucle de texte détectée ({} caractères répétés) : tour coupé.", len(bloc))
        etat.boucle_texte = bloc


__all__ = ["diffuser_sans_outils", "diffuser_tour", "prompt_de_reprise", "tokens_libres"]
