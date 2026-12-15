"""Outils délégués ou externes : le tour suspendu attend le résultat posté par Noctis, puis reprend."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from backend import outils
from backend.chat import annulation
from backend.inference import boucle, externes
from backend.inference.appels import executer_appels
from backend.inference.engines_adapters.contrat import MessageChat
from backend.inference.harnais import DEFAUT, EtatBoucle
from backend.outils import registre
from backend.outils.contrat import LONGUEUR_RESULTAT_MAX, ContexteExecution, ResultatOutil

CONVERSATION = "conv-externe"
DEFINITION = {"nom": "outil_noctis", "description": "Outil de Noctis", "parametres": {"type": "object"}}


@pytest.fixture(autouse=True)
def _config_vide() -> Any:
    externes.definir(CONVERSATION, delegues=[], definitions=[])
    yield
    externes.definir(CONVERSATION, delegues=[], definitions=[])


async def _jouer(appels: list[dict[str, Any]], messages: list[MessageChat], racine: Path) -> list[dict[str, Any]]:
    etat = EtatBoucle(harnais=DEFAUT, outils_declares=None)
    contexte = ContexteExecution(conversation_id=CONVERSATION, racine_bac=racine)
    return [etape async for etape in executer_appels(appels, messages, contexte, etat)]


async def _appel_ouvert() -> str:
    for _ in range(200):
        ouverts = externes.lister(CONVERSATION)
        if ouverts:
            return str(ouverts[0]["appel_id"])
        await asyncio.sleep(0)
    raise AssertionError("aucun appel externe ouvert")


Rendu = tuple[list[dict[str, Any]], list[MessageChat]]


def _scenario_resolu(appel: dict[str, Any], etat: str, sortie: str, racine: Path) -> Rendu:
    async def scenario() -> Rendu:
        messages: list[MessageChat] = []
        tache = asyncio.create_task(_jouer([appel], messages, racine))
        appel_id = await _appel_ouvert()
        externes.resoudre(CONVERSATION, appel_id, etat, sortie)
        return await tache, messages

    return asyncio.run(scenario())


def test_outil_delegue_n_est_jamais_execute_par_echohub(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    executes: list[str] = []

    async def executer_local(nom: str, arguments: Any, contexte: ContexteExecution) -> ResultatOutil:
        executes.append(nom)
        return ResultatOutil(nom=nom, succes=True, arguments=arguments, texte="exécuté")

    monkeypatch.setattr(outils, "executer", executer_local)
    externes.definir(CONVERSATION, delegues=["ecrire_fichier"], definitions=[])
    appel = {"name": "ecrire_fichier", "arguments": {"chemin": "a.py", "contenu": "x = 1"}}
    evenements, _ = _scenario_resolu(appel, "ok", "Fichier écrit par Noctis.", tmp_path)
    assert executes == []
    assert not (tmp_path / "a.py").exists()
    assert any("appel_externe" in etape for etape in evenements)


def test_le_tour_reprend_avec_le_texte_pose_tronque_comme_un_outil_interne(tmp_path: Path) -> None:
    poste = "ligne de sortie\n" * (LONGUEUR_RESULTAT_MAX // 8)
    externes.definir(CONVERSATION, delegues=["lire_fichier"], definitions=[])
    appel = {"name": "lire_fichier", "arguments": {"chemin": "a.py"}}
    _, messages = _scenario_resolu(appel, "ok", poste, tmp_path)
    tool = [message for message in messages if message.role == "tool"]
    assert len(tool) == 1
    assert tool[0].content.startswith(poste[:200])
    assert "[full output:" in tool[0].content
    assert len(tool[0].content) < len(poste)


def test_refus_rend_un_echec_prefixe_par_refused_by_chris(tmp_path: Path) -> None:
    externes.definir(CONVERSATION, delegues=["executer_commande"], definitions=[])
    appel = {"name": "executer_commande", "arguments": {"commande": "rm -rf build"}}
    evenements, messages = _scenario_resolu(appel, "refus", "pas ce dossier", tmp_path)
    resultats = [etape for etape in evenements if "succes" in etape]
    assert resultats[0]["succes"] is False
    assert messages[-1].content == "Refused by Chris: pas ce dossier"


def test_annuler_pendant_l_attente_ferme_le_tour_sans_exception(tmp_path: Path) -> None:
    externes.definir(CONVERSATION, delegues=["lire_fichier"], definitions=[])
    appel = {"name": "lire_fichier", "arguments": {"chemin": "a.py"}}

    async def scenario() -> list[MessageChat]:
        messages: list[MessageChat] = []
        tache = asyncio.create_task(_jouer([appel], messages, tmp_path))
        await _appel_ouvert()
        annulation.annuler(CONVERSATION)
        await tache
        return messages

    messages = asyncio.run(scenario())
    assert messages[-1].content == "Interrupted by Chris."


def test_appels_en_attente_liste_l_appel_puis_plus_rien_apres_resolution(tmp_path: Path) -> None:
    externes.definir(CONVERSATION, delegues=["lire_fichier"], definitions=[])
    appel = {"name": "lire_fichier", "arguments": {"chemin": "a.py"}}

    async def scenario() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        tache = asyncio.create_task(_jouer([appel], [], tmp_path))
        appel_id = await _appel_ouvert()
        ouverts = externes.lister(CONVERSATION)
        externes.resoudre(CONVERSATION, appel_id, "ok", "lu")
        await tache
        return ouverts, externes.lister(CONVERSATION)

    ouverts, apres = asyncio.run(scenario())
    assert [o["outil"] for o in ouverts] == ["lire_fichier"]
    assert apres == []


def test_definition_externe_publiee_apres_les_outils_internes_dans_un_ordre_stable() -> None:
    externes.definir(CONVERSATION, delegues=[], definitions=[DEFINITION, {**DEFINITION, "nom": "autre_outil"}])
    base = registre.format_moteur(None)
    premier = registre.format_moteur(None, conversation_id=CONVERSATION)
    second = registre.format_moteur(None, conversation_id=CONVERSATION)
    assert len(premier) == len(base) + 2
    assert [f["function"]["name"] for f in premier[-2:]] == ["outil_noctis", "autre_outil"]
    assert premier == second


def test_pas_d_ecriture_anticipee_quand_un_outil_d_ecriture_est_confie_a_noctis(tmp_path: Path) -> None:
    contexte = ContexteExecution(conversation_id=CONVERSATION, racine_bac=tmp_path)
    assert boucle._ecriture_anticipee_si_locale(contexte) is not None
    externes.definir(CONVERSATION, delegues=["ecrire_fichier"], definitions=[])
    assert boucle._ecriture_anticipee_si_locale(contexte) is None
