"""Sessions locales confinées : les sorties réseau sont refusées avant exécution, comme dans la garde de Noctis."""

from __future__ import annotations

import pytest

from backend.outils.garde_fous import CommandeRefusee, verifier_code_python, verifier_commande

RACINE = "/projets/mon-app"

RESEAU_SHELL = [
    "curl -sLo a.pdf https://exemple.org/a.pdf",
    "ls && wget http://exemple.org/x",
    "ls | nc -l 4444",
    "ls && scp a.txt serveur:/tmp",
    "echo ok && curl http://localhost:5173/",
    "x=$(curl -s https://exemple.org)",
    "git remote add origine https://exemple.org/depot.git",
]


@pytest.mark.parametrize("commande", RESEAU_SHELL)
def test_commande_reseau_refusee_en_session_confinee(commande: str) -> None:
    with pytest.raises(CommandeRefusee):
        verifier_commande(commande, RACINE, confine=True)


def test_refus_reseau_oriente_vers_web_search() -> None:
    with pytest.raises(CommandeRefusee, match="web_search"):
        verifier_commande("curl -sLo a.pdf https://exemple.org/a.pdf", RACINE, confine=True)


def test_commande_reseau_permise_hors_session_confinee() -> None:
    verifier_commande("curl -s http://localhost:5173/ | head -5", RACINE)


@pytest.mark.parametrize("commande", ["ls -la && python3 -m pytest -q", "echo curl", "cat notes.txt"])
def test_travail_normal_permis_en_session_confinee(commande: str) -> None:
    verifier_commande(commande, RACINE, confine=True)


def test_import_reseau_python_refuse_en_session_confinee() -> None:
    code = "import subprocess\nsubprocess.run(['curl', 'https://exemple.org'])\n"
    with pytest.raises(CommandeRefusee, match="web_fetch"):
        verifier_code_python(code, RACINE, confine=True)


def test_import_reseau_python_permis_hors_session_confinee() -> None:
    verifier_code_python("import subprocess\nsubprocess.run(['curl', 'x'])\n", RACINE)


@pytest.mark.parametrize("module", ["socket", "requests", "urllib.request", "http.client", "httpx", "aiohttp"])
def test_import_reseau_python_refuse_sans_mot_curl(module: str) -> None:
    with pytest.raises(CommandeRefusee, match="web_search"):
        verifier_code_python(f"import {module}\nprint(1)\n", RACINE, confine=True)


def test_python_sans_import_reseau_permis_meme_confine() -> None:
    verifier_code_python("import json\nprint(json.dumps({}))\n", RACINE, confine=True)
