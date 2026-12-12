"""Session confinée : un outil hors de la sélection de la conversation ne s'exécute pas, différé ou non."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from backend.chat import depot
from backend.outils import registre
from backend.outils.contrat import ContexteExecution, Outil

SELECTION = ["write_file", "mcp_list_tools", "mcp_call_tool"]


@pytest.fixture
def appels(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Outils réellement exécutés : le faux remplace l'exécution, la liste dit ce qui est passé."""
    executes: list[str] = []

    async def faux(outil: Outil, arguments: dict[str, Any], contexte: ContexteExecution) -> tuple[bool, str]:
        executes.append(outil.nom)
        return True, "ok"

    monkeypatch.setattr(registre, "_executer_outil", faux)
    return executes


def _selection(monkeypatch: pytest.MonkeyPatch, actifs: list[str] | None) -> None:
    monkeypatch.setattr(depot, "lire_reglages", lambda _id: SimpleNamespace(outils_actifs=actifs))


def _contexte(confinee: bool) -> ContexteExecution:
    return ContexteExecution(conversation_id="c1", racine_bac=Path("/tmp/projet"), confinee=confinee)


def test_outil_hors_selection_refuse_en_session_confinee(monkeypatch: pytest.MonkeyPatch, appels: list[str]) -> None:
    _selection(monkeypatch, SELECTION)
    resultat = asyncio.run(registre.executer("executer_python", {"fichier": "a.py"}, _contexte(True)))
    assert resultat.succes is False
    assert resultat.texte == "Tool executer_python is not available in this session; use the listed tools."
    assert appels == []


def test_outil_differe_hors_selection_refuse(monkeypatch: pytest.MonkeyPatch, appels: list[str]) -> None:
    _selection(monkeypatch, SELECTION)
    resultat = asyncio.run(registre.executer("confier_a_haiku", {"tache": "x"}, _contexte(True)))
    assert resultat.succes is False
    assert appels == []


def test_outil_selectionne_s_execute_sous_nom_public_ou_interne(monkeypatch: pytest.MonkeyPatch,
                                                                 appels: list[str]) -> None:
    _selection(monkeypatch, SELECTION)
    asyncio.run(registre.executer("ecrire_fichier", {"chemin": "a.txt"}, _contexte(True)))
    asyncio.run(registre.executer("mcp_appeler", {"serveur": "playwright"}, _contexte(True)))
    assert appels == ["ecrire_fichier", "mcp_appeler"]


def test_selection_absente_refuse_tout_en_session_confinee(monkeypatch: pytest.MonkeyPatch, appels: list[str]) -> None:
    _selection(monkeypatch, None)
    resultat = asyncio.run(registre.executer("ecrire_fichier", {"chemin": "a.txt"}, _contexte(True)))
    assert resultat.succes is False
    assert appels == []


def test_session_non_confinee_garde_le_comportement_actuel(monkeypatch: pytest.MonkeyPatch,
                                                            appels: list[str]) -> None:
    _selection(monkeypatch, [])
    resultat = asyncio.run(registre.executer("confier_a_haiku", {"tache": "x"}, _contexte(False)))
    assert "is not available" not in resultat.texte
    assert appels == ["confier_a_haiku"]
