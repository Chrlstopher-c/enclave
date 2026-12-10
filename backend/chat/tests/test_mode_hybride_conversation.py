"""Mode hybride choisi par conversation : coupé par défaut, persistant, et préservé par les autres réglages."""

from __future__ import annotations

import asyncio

from backend.chat import depot, routes
from backend.chat.modeles import MajReglages, ModeHybride, ResumeConversation, fusionner_reglages


def test_coupe_par_defaut_puis_persiste(conversation: ResumeConversation) -> None:
    assert asyncio.run(routes.lire_hybride(conversation.id)).hybride is False
    assert asyncio.run(routes.modifier_hybride(conversation.id, ModeHybride(hybride=True))).hybride is True
    assert depot.lire_reglages(conversation.id).hybride is True
    asyncio.run(routes.modifier_hybride(conversation.id, ModeHybride(hybride=False)))
    assert depot.lire_reglages(conversation.id).hybride is False


def test_un_patch_des_reglages_ne_coupe_pas_le_mode(conversation: ResumeConversation) -> None:
    asyncio.run(routes.modifier_hybride(conversation.id, ModeHybride(hybride=True)))
    actuels = depot.lire_reglages(conversation.id)
    depot.ecrire_reglages(conversation.id, fusionner_reglages(actuels, MajReglages(prompt_systeme="court")))
    assert depot.lire_reglages(conversation.id).hybride is True
