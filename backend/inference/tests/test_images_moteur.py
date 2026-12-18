"""Les images d'un outil traversent `MoteurChat._flux` : la clé `images` n'est pas filtrée (chaîne vers le fil)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from backend.inference import consignes, moteur

PIECE = {"nom": "capture.png", "mime": "image/png", "base64": "iVBORw=="}


async def _boucle_avec_image(*_: object) -> Any:
    yield {"texte": "<outil>resultat</outil>", "succes": True, "nom": "mcp_appeler", "images": [PIECE]}
    yield {"images": [PIECE]}


@pytest.fixture
def faux_moteur(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(moteur, "messages_depuis", lambda *_: [])
    monkeypatch.setattr(moteur, "modele_servi", lambda: "modele")
    monkeypatch.setattr(moteur, "options_depuis", lambda *_: None)
    monkeypatch.setattr(moteur, "contexte_execution", lambda *_: SimpleNamespace(conversation_id="c1", hybride=False))
    monkeypatch.setattr(moteur, "outils_demandes", lambda *_: [])
    monkeypatch.setattr(moteur, "boucle_outils", _boucle_avec_image)
    monkeypatch.setattr("backend.outils.format_moteur", lambda *_, **__: [])
    monkeypatch.setattr(consignes, "jeter", lambda *_: None)


async def _sortie() -> list[dict[str, Any]]:
    return [etape async for etape in moteur.MoteurChat()._flux(SimpleNamespace())]


def test_flux_relaie_les_images_apres_le_texte_de_l_outil(faux_moteur: None) -> None:
    sortie = asyncio.run(_sortie())

    assert sortie[0] == {"texte": "<outil>resultat</outil>"}
    assert sortie[1] == {"images": [PIECE]}
