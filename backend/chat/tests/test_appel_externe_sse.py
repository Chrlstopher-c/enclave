"""Outil délégué de bout en bout : le flux reçoit `appel_externe`, le POST du résultat reprend le tour."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from backend.chat import generation, port_inference, routes
from backend.chat.adaptation_inference import normaliser_element
from backend.chat.modeles import DemandeGeneration, EvenementFlux, ResumeConversation
from backend.chat.port_inference import AppelExterneGeneration, ElementFlux, FragmentTexte, RequeteGeneration
from backend.inference import externes

APPEL = {"type": "appel_externe", "appel_id": "appel-e2e", "outil": "lire_fichier", "nom_public": "read_file",
         "arguments": {"path": "notes.md"}}


class MoteurAvecOutilDelegue:
    """Déclare un appel à Noctis, attend son résultat comme la boucle réelle, puis poursuit le tour."""

    def __init__(self, conversation_id: str) -> None:
        self._conversation_id = conversation_id

    def generer(self, requete: RequeteGeneration) -> AsyncIterator[ElementFlux]:
        return self._flux()

    async def _flux(self) -> AsyncIterator[ElementFlux]:
        futur = externes.ouvrir(self._conversation_id, "appel-e2e", "lire_fichier", "read_file", {"path": "notes.md"})
        yield AppelExterneGeneration(appel=APPEL)
        texte, _ = await externes.attendre(self._conversation_id, "appel-e2e", futur)
        yield FragmentTexte(texte=f"Résultat : {texte}")


@pytest.fixture
def moteur(conversation: ResumeConversation) -> Iterator[MoteurAvecOutilDelegue]:
    factice = MoteurAvecOutilDelegue(conversation.id)
    port_inference.definir_moteur(factice)
    yield factice
    port_inference.reinitialiser_moteur()


@asynccontextmanager
async def _client() -> AsyncIterator[httpx.AsyncClient]:
    application = FastAPI()
    application.include_router(routes.routeur)
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def test_appel_externe_part_au_flux_puis_le_resultat_poste_reprend_le_tour(
    conversation: ResumeConversation, moteur: MoteurAvecOutilDelegue,
) -> None:
    chemin = f"/chat/conversations/{conversation.id}/appels/appel-e2e"

    async def scenario() -> tuple[list[EvenementFlux], int]:
        evenements: list[EvenementFlux] = []
        statut = 0
        async with _client() as client:
            flux = generation.diffuser(generation.preparer(conversation.id, DemandeGeneration(contenu="lis notes.md")))
            async for evenement in flux:
                evenements.append(evenement)
                if evenement.type == "appel_externe":
                    reponse = await client.post(chemin, json={"etat": "ok", "sortie": "contenu lu"})
                    statut = reponse.status_code
        return evenements, statut

    evenements, statut = asyncio.run(asyncio.wait_for(scenario(), timeout=10))
    types = [e.type for e in evenements]
    appel = next(e for e in evenements if e.type == "appel_externe")
    assert (appel.appel_id, appel.outil, appel.nom_public) == ("appel-e2e", "lire_fichier", "read_file")
    assert statut == 200
    suite = "".join(e.texte for e in evenements if e.type == "fragment")
    assert "Résultat : contenu lu" in suite
    assert types.index("appel_externe") < types.index("fragment") and types[-1] == "fin"


def test_le_normaliseur_reconnait_un_appel_externe_du_moteur() -> None:
    element = normaliser_element({"appel_externe": APPEL})
    assert isinstance(element, AppelExterneGeneration)
    assert element.appel == APPEL
