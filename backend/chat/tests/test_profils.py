"""Profils : deux par défaut, gestion complète, lien vivant avec les conversations, détachement à la main."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from backend.chat import depot, routes, routes_profils
from backend.chat.modeles import CreationConversation, MajReglages, ParametresEchantillonnage, ResumeConversation
from backend.chat.profils import PROFIL_CODING, PROFIL_CONVERSATION, EditionProfil, LiaisonProfil


def _choisir(conversation_id: str, profil_id: str | None) -> None:
    asyncio.run(routes_profils.choisir_profil(conversation_id, LiaisonProfil(profil_id=profil_id)))


def test_deux_profils_par_defaut(base: object) -> None:
    profils = asyncio.run(routes_profils.lister_profils())
    assert [p.id for p in profils] == [PROFIL_CODING, PROFIL_CONVERSATION]
    coding, conversation = profils
    assert coding.mode_projet and coding.outils is None
    assert not conversation.mode_projet and "recherche_web" in (conversation.outils or [])
    assert "executer_commande" not in (conversation.outils or [])


def test_lien_vivant(conversation: ResumeConversation) -> None:
    _choisir(conversation.id, PROFIL_CONVERSATION)
    assert depot.lire_reglages(conversation.id).outils_actifs == routes_profils.profils.OUTILS_CONVERSATION
    edition = EditionProfil(nom="Conversation", style="Sois bref.", outils=["recherche_web"],
                            parametres=ParametresEchantillonnage(temperature=1.1))
    asyncio.run(routes_profils.modifier_profil(PROFIL_CONVERSATION, edition))
    effectifs = depot.lire_reglages(conversation.id)
    assert effectifs.prompt_systeme == "Sois bref." and effectifs.outils_actifs == ["recherche_web"]
    assert effectifs.parametres.temperature == 1.1


def test_modifier_a_la_main_detache_en_gardant_les_valeurs(conversation: ResumeConversation) -> None:
    _choisir(conversation.id, PROFIL_CONVERSATION)
    asyncio.run(routes.modifier_reglages(conversation.id, MajReglages(prompt_systeme="Perso.")))
    reglages = depot.lire_reglages(conversation.id)
    assert reglages.profil_id is None and reglages.prompt_systeme == "Perso."
    assert reglages.outils_actifs == routes_profils.profils.OUTILS_CONVERSATION


def test_profil_sans_mode_projet_retire_le_projet(conversation: ResumeConversation) -> None:
    actuels = depot.lire_reglages(conversation.id)
    depot.ecrire_reglages(conversation.id, actuels.model_copy(update={"projet": "mon-app"}))
    _choisir(conversation.id, PROFIL_CODING)
    assert depot.lire_reglages(conversation.id).projet == "mon-app"
    _choisir(conversation.id, PROFIL_CONVERSATION)
    assert depot.lire_reglages(conversation.id).projet is None


def test_creer_supprimer_et_garder_le_dernier(conversation: ResumeConversation) -> None:
    perso = asyncio.run(routes_profils.creer_profil(EditionProfil(nom="Prof", style="Explique simplement.")))
    _choisir(conversation.id, perso.id)
    asyncio.run(routes_profils.supprimer_profil(perso.id))
    reglages = depot.lire_reglages(conversation.id)
    assert reglages.prompt_systeme == "Explique simplement."
    assert asyncio.run(routes_profils.lire_profil_conversation(conversation.id)).profil_id is None
    asyncio.run(routes_profils.supprimer_profil(PROFIL_CODING))
    with pytest.raises(HTTPException) as refus:
        asyncio.run(routes_profils.supprimer_profil(PROFIL_CONVERSATION))
    assert refus.value.status_code == 409


def test_creation_de_conversation_avec_profil(base: object) -> None:
    cree = asyncio.run(routes.creer_conversation(CreationConversation(profil_id=PROFIL_CODING)))
    assert depot.lire_reglages(cree.id).profil_id == PROFIL_CODING


def test_projet_lie_donne_tous_les_outils_a_la_generation(conversation: ResumeConversation) -> None:
    _choisir(conversation.id, PROFIL_CONVERSATION)
    actuels = depot.lire_reglages(conversation.id)
    depot.ecrire_reglages(conversation.id, actuels.model_copy(update={"projet": "mon-app"}))
    reglages = depot.lire_reglages(conversation.id)
    assert reglages.outils_actifs == routes_profils.profils.OUTILS_CONVERSATION
    assert routes_profils.profils.outils_de_generation(reglages) is None
    sans_projet = reglages.model_copy(update={"projet": None})
    assert routes_profils.profils.outils_de_generation(sans_projet) == routes_profils.profils.OUTILS_CONVERSATION
