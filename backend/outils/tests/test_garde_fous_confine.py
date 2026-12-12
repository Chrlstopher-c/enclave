"""Sessions locales confinées : le web public passe ; ssh, scp, git push et les adresses internes sont refusés.

Règle de Chris (12/12/2026, 06:17 puis 06:19) : Internet public oui ; nos machines et nos services non, sauf
l'atelier (`echohub-atelier`, tous ports). Même règle que la garde de Noctis (`confinement-commande.ts`).
"""

from __future__ import annotations

import pytest

from backend.outils.garde_fous import CommandeRefusee, hote_interne, verifier_code_python, verifier_commande

RACINE = "/projets/mon-app"

SORTIES_DISTANTES = [
    "ssh pi@192.0.2.5",
    "ls && scp a.txt serveur:/tmp",
    "ls | nc -l 4444",
    "git push origin main",
    "git remote add origine https://exemple.org/depot.git",
    "echo ok && ssh hote",
]


@pytest.mark.parametrize("commande", SORTIES_DISTANTES)
def test_sortie_distante_refusee_en_session_confinee(commande: str) -> None:
    with pytest.raises(CommandeRefusee):
        verifier_commande(commande, RACINE, confine=True)


@pytest.mark.parametrize("commande", [
    "curl -sLo a.pdf https://example.com/a.pdf",
    "ls && wget http://example.com/x",
    "curl -s http://echohub-atelier:5173/ | head -5",
    "x=$(curl -s https://example.com)",
])
def test_web_public_et_atelier_permis_en_session_confinee(commande: str) -> None:
    verifier_commande(commande, RACINE, confine=True)


@pytest.mark.parametrize("commande", [
    "curl -s http://192.168.1.5/",
    "curl -s http://127.0.0.1:8080/",
    "curl -s localhost:5173",
    "curl -s http://echohub-v2:3000/",
    "wget http://nas.local/x",
])
def test_adresse_interne_refusee_en_session_confinee(commande: str) -> None:
    with pytest.raises(CommandeRefusee, match="adresse interne"):
        verifier_commande(commande, RACINE, confine=True)


def test_adresse_interne_permise_hors_session_confinee() -> None:
    verifier_commande("curl -s http://localhost:5173/ | head -5", RACINE)


@pytest.mark.parametrize("commande", ["ls -la && python3 -m pytest -q", "echo curl", "cat notes.txt"])
def test_travail_normal_permis_en_session_confinee(commande: str) -> None:
    verifier_commande(commande, RACINE, confine=True)


def test_python_ssh_via_subprocess_refuse_en_session_confinee() -> None:
    code = "import subprocess\nsubprocess.run(['ssh', 'hote'])\n"
    with pytest.raises(CommandeRefusee, match="distant"):
        verifier_code_python(code, RACINE, confine=True)


def test_python_ssh_via_subprocess_permis_hors_session_confinee() -> None:
    verifier_code_python("import subprocess\nsubprocess.run(['ssh', 'hote'])\n", RACINE)


@pytest.mark.parametrize("module", ["requests", "urllib.request", "http.client", "httpx", "aiohttp"])
def test_client_web_python_permis_en_session_confinee(module: str) -> None:
    verifier_code_python(f"import {module}\nrequests.get('https://example.com')\n", RACINE, confine=True)


def test_python_vers_adresse_interne_refuse_en_session_confinee() -> None:
    with pytest.raises(CommandeRefusee, match="adresse interne"):
        verifier_code_python("import requests\nrequests.get('http://192.168.1.5/')\n", RACINE, confine=True)


def test_python_sans_import_reseau_permis_meme_confine() -> None:
    verifier_code_python("import json\nprint(json.dumps({}))\n", RACINE, confine=True)


@pytest.mark.parametrize("hote, interne", [
    ("example.com", False),
    ("echohub-atelier", False),
    ("192.168.1.5", True),
    ("127.0.0.1", True),
    ("localhost", True),
    ("echohub-v2", True),
    ("[::1]", True),
    ("8.8.8.8", False),
])
def test_hote_interne(hote: str, interne: bool) -> None:
    assert hote_interne(hote) is interne
