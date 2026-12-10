"""État des services : chaque sonde répond, ou tombe en « hors » sans jamais lever d'exception."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.inference.engines_adapters.contrat import EtatChargement
from backend.inference.engines_adapters.superviseur import StatutInference
from backend.system import api as system_api
from backend.system import etat_services

ATTENDU_NOMS = ["Moteur", "Atelier", "Navigateur de test", "Recherche web", "Relais Claude Haiku"]


class _Reponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


class _ClientFactice:
    """Remplace httpx.AsyncClient : répond selon l'URL, sans réseau."""

    reponses: dict[str, Any] = {}
    appels: list[str] = []

    def __init__(self, **_: Any) -> None:
        pass

    async def __aenter__(self) -> _ClientFactice:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def get(self, url: str) -> _Reponse:
        _ClientFactice.appels.append(url)
        resultat = _ClientFactice.reponses.get(url, _Reponse(200))
        if isinstance(resultat, Exception):
            raise resultat
        return resultat


@pytest.fixture(autouse=True)
def _environnement(monkeypatch: pytest.MonkeyPatch) -> None:
    _ClientFactice.reponses = {}
    _ClientFactice.appels = []
    monkeypatch.setattr(etat_services.httpx, "AsyncClient", _ClientFactice)
    monkeypatch.setenv("RESUMEUR_URL", "http://relais.test")
    monkeypatch.setattr(etat_services, "_url_navigateur", lambda: "http://nav.test/mcp")
    monkeypatch.setattr(etat_services, "lire_etat", lambda: StatutInference(
        etat=EtatChargement.PRET, modele="/modeles/ornith-1.5.gguf"))


def _par_nom(entrees: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {entree["nom"]: entree for entree in entrees}


def test_structure_et_ok_quand_tout_repond() -> None:
    client = TestClient(_application())
    corps = client.get("/system/services").json()
    assert [entree["nom"] for entree in corps] == ATTENDU_NOMS
    for entree in corps:
        assert set(entree) == {"nom", "role", "etat", "detail"}
        assert entree["etat"] in {"ok", "degrade", "hors"}
    par_nom = _par_nom(corps)
    assert par_nom["Moteur"]["etat"] == "ok" and par_nom["Moteur"]["detail"] == "ornith-1.5"
    assert par_nom["Moteur"]["role"] == "Génère les réponses"
    assert par_nom["Atelier"]["role"] == "Bac isolé : code, tests, serveurs"
    assert par_nom["Navigateur de test"]["role"] == "Tests de bout en bout"
    assert par_nom["Recherche web"]["role"] == "Recherche web locale"
    assert par_nom["Relais Claude Haiku"]["role"] == "Compaction et code délégué (abonnement)"
    assert all(entree["etat"] == "ok" for entree in corps)
    assert "http://relais.test/sante" in _ClientFactice.appels


def test_moteur_en_cours_est_degrade_et_aucun_modele_hors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(etat_services, "lire_etat", lambda: StatutInference(etat=EtatChargement.EN_COURS))
    moteur = _par_nom(TestClient(_application()).get("/system/services").json())["Moteur"]
    assert moteur["etat"] == "degrade" and moteur["detail"] == "chargement"
    monkeypatch.setattr(etat_services, "lire_etat", lambda: StatutInference())
    moteur = _par_nom(TestClient(_application()).get("/system/services").json())["Moteur"]
    assert moteur["etat"] == "hors" and moteur["detail"] == "aucun modèle"


def test_exception_donne_hors_sans_planter_les_autres() -> None:
    _ClientFactice.reponses = {"http://relais.test/sante": RuntimeError("refusé")}
    reponse = TestClient(_application()).get("/system/services")
    assert reponse.status_code == 200
    par_nom = _par_nom(reponse.json())
    assert par_nom["Relais Claude Haiku"]["etat"] == "hors" and par_nom["Relais Claude Haiku"]["detail"]
    assert par_nom["Recherche web"]["etat"] == "ok"


def test_erreur_serveur_donne_degrade() -> None:
    _ClientFactice.reponses = {"http://nav.test/mcp": _Reponse(503)}
    par_nom = _par_nom(TestClient(_application()).get("/system/services").json())
    assert par_nom["Navigateur de test"]["etat"] == "degrade"


def test_relais_non_configure_est_hors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RESUMEUR_URL")
    relais = _par_nom(TestClient(_application()).get("/system/services").json())["Relais Claude Haiku"]
    assert relais == {"nom": "Relais Claude Haiku", "role": "Compaction et code délégué (abonnement)",
                      "etat": "hors", "detail": "non configuré"}


def test_navigateur_non_resolu_est_omis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(etat_services, "_url_navigateur", lambda: "")
    noms = [entree["nom"] for entree in TestClient(_application()).get("/system/services").json()]
    assert "Navigateur de test" not in noms and len(noms) == 4


def _application() -> FastAPI:
    application = FastAPI()
    application.include_router(system_api.routeur)
    return application
