"""Outils rares chargés à la demande (story 2.5) et outils déclarés = utilisables (story 1.5).

`tool_search` révèle les outils différés pour la conversation qui les cherche ; la délégation ne se
déclare qu'en mode hybride ; la recherche web ne se déclare que si SearXNG répond (sonde mise en cache).
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from backend.chat.modeles import ResumeConversation
from backend.outils import differes, recherche_web, registre
from backend.outils.contrat import ContexteExecution
from backend.outils.noms_publics import nom_interne

DIFFERES_ATTENDUS = {"confier_a_haiku", "deleguer_code", "mcp_outils", "mcp_appeler", "creer_artefact"}


@pytest.fixture
def contexte(conversation: ResumeConversation, racine_bac: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)


@pytest.fixture
def recherche_joignable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recherche_web, "recherche_joignable", lambda: True)


def test_outils_differes_documentes() -> None:
    assert registre.outils_differes() == frozenset(DIFFERES_ATTENDUS)


def test_differes_absents_sans_recherche(recherche_joignable: None) -> None:
    noms = {d.nom for d in registre.descriptions(hybride=True)}
    assert not (DIFFERES_ATTENDUS & noms)
    assert "chercher_outil" in noms and "lire_fichier" in noms


def test_tool_search_revele_la_delegation(contexte: ContexteExecution, recherche_joignable: None) -> None:
    rendu = asyncio.run(registre.executer("chercher_outil", {"requete": "delegate haiku"}, contexte))
    assert rendu.succes
    assert "delegate_to_haiku" in rendu.texte and '"properties"' in rendu.texte
    assert nom_interne("delegate_to_haiku") == "confier_a_haiku"
    assert "confier_a_haiku" in {d.nom for d in registre.descriptions(
        hybride=True, conversation_id=contexte.conversation_id)}
    autre = {d.nom for d in registre.descriptions(hybride=True, conversation_id="autre-conversation")}
    assert "confier_a_haiku" not in autre


def test_tool_search_sans_resultat_le_dit(contexte: ContexteExecution) -> None:
    rendu = asyncio.run(registre.executer("chercher_outil", {"requete": "zzz-rien"}, contexte))
    assert "No deferred tool matches" in rendu.texte


def test_delegation_non_declaree_hors_mode_hybride(recherche_joignable: None) -> None:
    differes.devoiler("conv-h", {"confier_a_haiku", "deleguer_code"})
    hors = {d.nom for d in registre.descriptions(conversation_id="conv-h", hybride=False)}
    dans = {d.nom for d in registre.descriptions(conversation_id="conv-h", hybride=True)}
    assert not ({"confier_a_haiku", "deleguer_code"} & hors)
    assert {"confier_a_haiku", "deleguer_code"} <= dans


def test_recherche_absente_si_service_eteint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recherche_web, "recherche_joignable", lambda: False)
    assert "recherche_web" not in {d.nom for d in registre.descriptions(hybride=True)}


def test_sonde_recherche_mise_en_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[int] = []
    horloge = [1000.0]
    monkeypatch.setattr(recherche_web, "_sonder_maintenant", lambda: appels.append(1) or True)
    monkeypatch.setattr(recherche_web, "_horloge", lambda: horloge[0])
    monkeypatch.setattr(recherche_web, "_cache_sonde", None)
    assert recherche_web.recherche_joignable() and recherche_web.recherche_joignable()
    assert len(appels) == 1
    horloge[0] += recherche_web.DUREE_CACHE_SONDE_S + 1
    recherche_web.recherche_joignable()
    assert len(appels) == 2
