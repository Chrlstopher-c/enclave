"""Liste des plans éprouvés : `GET /inference/plans-eprouves` lit le même magasin que la route par identifiant."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.inference import api as inference_api
from backend.inference import plans_eprouves
from backend.inference.engines_adapters.contrat import MoteurSupporte, PlanChargement


def _plan(identifiant: str) -> PlanChargement:
    return PlanChargement(moteur=MoteurSupporte.VLLM, chemin_modele="/m", identifiant_modele=identifiant,
                          couches_gpu=32, contexte=65536, batch=2048, fraction_vram=0.77)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    monkeypatch.setattr(plans_eprouves, "_fichier", lambda: tmp_path / "plans.json")
    application = FastAPI()
    application.include_router(inference_api.router)
    return TestClient(application)


def test_magasin_vide_donne_liste_vide(client: TestClient) -> None:
    reponse = client.get("/inference/plans-eprouves")
    assert reponse.status_code == 200
    assert reponse.json() == []


def test_liste_chaque_plan_avec_son_identifiant(client: TestClient) -> None:
    plans_eprouves.retenir(_plan("ornith"))
    plans_eprouves.retenir(_plan("qwen"))
    reponse = client.get("/inference/plans-eprouves")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert sorted(entree["identifiant"] for entree in corps) == ["ornith", "qwen"]
    entree = next(e for e in corps if e["identifiant"] == "ornith")
    assert set(entree) == {"identifiant", "plan", "enregistre_le"}
    assert entree["enregistre_le"] is None
    assert entree["plan"]["contexte"] == 65536 and entree["plan"]["fraction_vram"] == 0.77


def test_entree_invalide_ignoree_sans_casser_la_liste(client: TestClient, tmp_path: Path) -> None:
    plans_eprouves.retenir(_plan("ornith"))
    fichier = tmp_path / "plans.json"
    contenu = json.loads(fichier.read_text(encoding="utf-8"))
    contenu["casse"] = {"sans": "champs"}
    fichier.write_text(json.dumps(contenu), encoding="utf-8")
    corps = client.get("/inference/plans-eprouves").json()
    assert [entree["identifiant"] for entree in corps] == ["ornith"]


def test_route_par_identifiant_reste_joignable(client: TestClient) -> None:
    plans_eprouves.retenir(_plan("ornith"))
    assert client.get("/inference/plans-eprouves/ornith").status_code == 200
    assert client.get("/inference/plans-eprouves/absent").status_code == 404
