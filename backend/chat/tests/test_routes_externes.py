"""Routes des appels externes : répondre à un appel ouvert, 404 pour un appel inconnu, 409 pour un appel déjà résolu."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from backend.chat.routes_externes import routeur
from backend.inference import externes

CHEMIN = "/chat/conversations/conv-routes/appels"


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
