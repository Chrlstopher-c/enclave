"""Routes `/commandes` montées sur une application jetable : paramètre obligatoire, 404, 409, liste par conversation."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.commandes_fond import registre
from backend.commandes_fond.modeles import Cible
from backend.commandes_fond.routes import routeur


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(routeur)
    return TestClient(app)


def test_liste_exige_la_conversation_et_filtre_sur_elle() -> None:
    client = _client()
    assert client.get("/commandes").status_code == 422
    registre.creer("conv-1", "app-1", "ls", Cible("workspace", "conv-1"))
    registre.creer("conv-2", "app-2", "pwd", Cible("workspace", "conv-2"))
    reponse = client.get("/commandes", params={"conversation_id": "conv-1"})
    assert reponse.status_code == 200
    corps = reponse.json()
    assert [c["conversation_id"] for c in corps] == ["conv-1"]
    assert corps[0]["etat"] == "en_cours" and corps[0]["commande"] == "ls"


def test_inconnue_repond_404_partout() -> None:
    client = _client()
    assert client.post("/commandes/cmd_absente00000/fond").status_code == 404
    assert client.post("/commandes/cmd_absente00000/arreter").status_code == 404


def test_passer_en_fond_une_commande_finie_repond_409() -> None:
    suivi = registre.creer("conv-1", "app-1", "ls", Cible("workspace", "conv-1"))
    suivi.etat = "terminee"
    assert _client().post(f"/commandes/{suivi.commande_id}/fond").status_code == 409
