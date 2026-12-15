"""Routes des appels externes : répondre à un appel ouvert, 404 pour un appel inconnu, 409 pour un appel déjà résolu."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from backend.chat import depot
from backend.chat.modeles import ResumeConversation
from backend.chat.routes_externes import routeur
from backend.inference import externes

CHEMIN = "/chat/conversations/conv-routes/appels"
DEFINITION = {"nom": "outil_noctis", "description": "Outil de Noctis", "parametres": {"type": "object"}}


@asynccontextmanager
async def _client() -> AsyncIterator[httpx.AsyncClient]:
    application = FastAPI()
    application.include_router(routeur, prefix="/chat")
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture(autouse=True)
def _nettoyage() -> None:
    externes.annuler_tout("conv-routes")


def test_reponse_a_un_appel_inconnu_donne_404() -> None:
    async def scenario() -> int:
        async with _client() as client:
            reponse = await client.post(f"{CHEMIN}/inconnu", json={"etat": "ok", "sortie": "x"})
        return reponse.status_code

    assert asyncio.run(scenario()) == 404


def test_seconde_reponse_au_meme_appel_donne_409_et_la_premiere_debloque_le_tour() -> None:
    async def scenario() -> tuple[int, int, tuple[str, bool]]:
        tache = asyncio.create_task(externes.suspendre("conv-routes", "a1", "lire_fichier", "read_file", {}))
        await asyncio.sleep(0)
        async with _client() as client:
            premiere = await client.post(f"{CHEMIN}/a1", json={"etat": "ok", "sortie": "fait"})
            seconde = await client.post(f"{CHEMIN}/a1", json={"etat": "ok", "sortie": "encore"})
        return premiere.status_code, seconde.status_code, await tache

    premier, second, resultat = asyncio.run(scenario())
    assert (premier, second) == (200, 409)
    assert resultat == ("fait", True)


def test_patch_persiste_les_outils_externes_et_les_relit_apres_rechargement(conversation: ResumeConversation) -> None:
    chemin = f"/chat/conversations/{conversation.id}/outils_externes"
    corps = {"version": 1, "delegues": ["lire_fichier"], "definitions": [DEFINITION]}

    async def scenario() -> tuple[int, object]:
        async with _client() as client:
            patch = await client.patch(chemin, json=corps)
        externes.definir(conversation.id, [], [])  # le registre en mémoire repart de zéro, comme après un redémarrage
        async with _client() as client:
            lecture = await client.get(chemin)
        return patch.status_code, lecture.json()

    statut, relu = asyncio.run(scenario())
    assert statut == 200
    assert relu == {"delegues": ["lire_fichier"], "definitions": [DEFINITION]}
    assert depot.lire_outils_externes(conversation.id) == {"delegues": ["lire_fichier"], "definitions": [DEFINITION]}


def test_patch_persiste_l_environnement_declare(conversation: ResumeConversation) -> None:
    chemin = f"/chat/conversations/{conversation.id}/outils_externes"
    environnement = {"dossier": "/home/chris/projet", "git": "main, clean"}

    async def scenario() -> int:
        async with _client() as client:
            return (await client.patch(chemin, json={"version": 1, "environnement": environnement})).status_code

    assert asyncio.run(scenario()) == 200
    assert depot.lire_outils_externes(conversation.id)["environnement"] == environnement


def test_patch_refuse_un_environnement_sans_etat_git(conversation: ResumeConversation) -> None:
    chemin = f"/chat/conversations/{conversation.id}/outils_externes"

    corps = {"version": 1, "environnement": {"dossier": "/x", "git": ""}}

    async def scenario() -> int:
        async with _client() as client:
            return (await client.patch(chemin, json=corps)).status_code

    assert asyncio.run(scenario()) == 422
