"""GET /chat/socle/contexte : le poids du socle réel sans conversation (volet Configuration hors session)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from backend.chat import generation, port_inference, routes
from backend.outils import prompt_socle_a_vide


class _Moteur:
    def __init__(self) -> None:
        self.messages: list[Any] = []

    async def mesurer_detail(self, messages: list[Any]) -> dict[str, object]:
        self.messages = messages
        return {"mesurable": True, "tokens_mesures": 7, "contexte_total": 32768, "postes": []}


@pytest.fixture
def compte(monkeypatch: pytest.MonkeyPatch) -> None:
    async def compter(textes: list[str]) -> list[int | None]:
        return [len(t) // 4 + 1 for t in textes]

    monkeypatch.setattr(routes, "_compter_textes", compter)
    monkeypatch.setattr(generation, "_modele_charge", lambda: None)


def test_le_socle_se_mesure_sans_conversation_et_sans_historique(
    monkeypatch: pytest.MonkeyPatch, compte: None
) -> None:
    moteur = _Moteur()
    monkeypatch.setattr(port_inference, "obtenir_moteur", lambda: moteur)

    reponse = asyncio.run(routes.mesurer_socle())

    assert reponse["tokens_mesures"] == 7
    assert [m.role for m in moteur.messages] == ["system"]
    assert moteur.messages[0].contenu == prompt_socle_a_vide()


def test_les_blocs_du_socle_a_vide_somment_au_total_et_finissent_par_les_outils(
    monkeypatch: pytest.MonkeyPatch, compte: None
) -> None:
    monkeypatch.setattr(port_inference, "obtenir_moteur", lambda: _Moteur())

    reponse = asyncio.run(routes.mesurer_socle())

    assert [b["nom"] for b in reponse["blocs"]][-1] == "Définitions d'outils"
    assert reponse["blocs_total"] == sum(b["jetons"] for b in reponse["blocs"])


def test_le_socle_a_vide_n_a_ni_conversation_ni_environnement_de_conversation() -> None:
    socle = prompt_socle_a_vide()

    assert "Working directory:" in socle
    assert "## Conversation instructions" not in socle


def test_sans_mesure_du_moteur_le_socle_est_non_mesurable_sans_lever(
    monkeypatch: pytest.MonkeyPatch, compte: None
) -> None:
    monkeypatch.setattr(port_inference, "obtenir_moteur", lambda: object())

    reponse = asyncio.run(routes.mesurer_socle())

    assert reponse["mesurable"] is False
    assert reponse["postes"] == []
    assert isinstance(reponse["raison"], str)
