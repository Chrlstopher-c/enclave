"""GET /contexte rend le détail par bloc, dont la somme est le total annoncé (E4.1)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from backend.chat import port_inference, routes
from backend.chat.generation import _ContexteConstruit
from backend.outils.socle_reel import construire_reel


class _Moteur:
    async def mesurer_detail(self, messages: list[Any]) -> dict[str, object]:
        return {"mesurable": True, "tokens_mesures": 7}


def test_le_contexte_porte_les_blocs_et_leur_somme(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(port_inference, "obtenir_moteur", lambda: _Moteur())
    monkeypatch.setattr(routes.depot, "exiger_conversation", lambda _id: None)
    monkeypatch.setattr(routes.depot, "feuille_active", lambda _id: None)
    monkeypatch.setattr(routes.depot, "lire_compaction_active", lambda _id, _ids: None)

    async def compter(textes: list[str]) -> list[int | None]:
        return [len(t) // 4 + 1 for t in textes]

    monkeypatch.setattr(routes, "_compter_textes", compter)
    entete = construire_reel(("lire_fichier",), "qwen-test", dossier="/nulle/part")
    contexte = _ContexteConstruit(entete=entete, ancres=[], messages=[], outils_actifs=["lire_fichier"], projet=None)
    monkeypatch.setattr("backend.chat.generation.contexte_de_branche", lambda _id, _f: contexte)
    reponse = asyncio.run(routes.mesurer_contexte("c1"))
    noms = [b["nom"] for b in reponse["blocs"]]
    assert reponse["tokens_mesures"] == 7
    assert "Système" in noms and "Prudence" in noms and noms[-2:] == ["Environnement", "Définitions d'outils"]
    assert reponse["blocs_total"] == sum(b["jetons"] for b in reponse["blocs"])
