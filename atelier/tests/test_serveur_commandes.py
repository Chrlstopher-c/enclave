"""Routes `/commandes/*` de l'atelier, vues comme le client backend les appelle (chemins, charge, jeton)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import processus
import serveur

JETON = "jeton-de-test"
ID = "cmd_0123456789ab"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    monkeypatch.setattr(serveur, "_JETON", JETON)
    monkeypatch.setattr(serveur, "WORKSPACE", tmp_path)
    monkeypatch.setattr(serveur, "PROPRIETAIRE", "")
    yield TestClient(serveur.app)
    for p in list(processus._PROCESSUS.values()):
        if p.vivant():
            processus.tuer_groupe(p, 1.0)


ENTETES = {"X-Atelier-Jeton": JETON}


def test_sans_jeton_la_commande_est_refusee(client: TestClient) -> None:
    corps = {"identifiant": ID, "sous_dossier": "conv-1", "commande": "true", "timeout_s": 30}
    assert client.post("/commandes/lancer", json=corps).status_code == 401


def test_lancer_lire_puis_arreter_une_commande(client: TestClient) -> None:
    corps = {"identifiant": ID, "sous_dossier": "conv-1", "commande": "echo bonjour; sleep 600", "timeout_s": 900}
    lance = client.post("/commandes/lancer", json=corps, headers=ENTETES)
    assert lance.status_code == 200 and lance.json()["vivant"] is True

    sortie = ""
    for _ in range(100):
        lecture = client.post(f"/commandes/{ID}/sortie", json={"sous_dossier": "conv-1", "pos_out": 0, "pos_err": 0},
                              headers=ENTETES)
        assert lecture.status_code == 200
        sortie = str(lecture.json()["sortie"])
        if "bonjour" in sortie:
            break
        time.sleep(0.05)
    assert "bonjour" in sortie

    arret = client.post(f"/commandes/{ID}/arreter", json={"sous_dossier": "conv-1"}, headers=ENTETES)
    assert arret.status_code == 200
    assert arret.json()["vivant"] is False and arret.json()["motif"] == "arret"


def test_identifiant_hors_format_et_commande_inconnue(client: TestClient) -> None:
    mauvais = {"identifiant": "pas-un-id", "sous_dossier": "conv-1", "commande": "true", "timeout_s": 30}
    assert client.post("/commandes/lancer", json=mauvais, headers=ENTETES).status_code == 422
    inconnue = client.post("/commandes/cmd_absente00000/sortie", json={"sous_dossier": "conv-1"}, headers=ENTETES)
    assert inconnue.status_code == 404


def test_nom_reserve_aux_commandes_refuse_a_serveur_fond(client: TestClient) -> None:
    corps = {"sous_dossier": "conv-1", "nom": ID, "commande": "sleep 600"}
    assert client.post("/processus/lancer", json=corps, headers=ENTETES).status_code == 409
