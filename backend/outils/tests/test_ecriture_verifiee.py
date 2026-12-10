"""Écriture en un coup (story 2.1) : relue, lintée si possible, liste `files_modified`.

Le lint réel passe par l'atelier ; ici on remplace seulement l'exécution de la commande de lint, pour
que le test soit déterministe. La preuve porte sur le texte renvoyé au modèle.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from backend.chat.modeles import ResumeConversation
from backend.outils import verification_ecriture
from backend.outils.contrat import ContexteExecution
from backend.outils.ecriture_groupee import OUTIL as OUTIL_GROUPE
from backend.outils.fichiers_bac import OUTIL_ECRIRE


@pytest.fixture
def contexte(conversation: ResumeConversation, racine_bac: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)


@pytest.fixture
def commandes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Commandes de lint demandées à l'atelier. Réponse par défaut : linter absent."""
    lancees: list[str] = []

    async def faux_lint(contexte: ContexteExecution, commande: str) -> tuple[int, str]:
        lancees.append(commande)
        return 0, "LINT_SKIPPED\n"

    monkeypatch.setattr(verification_ecriture, "_executer_lint", faux_lint)
    return lancees


def _ecrire(contexte: ContexteExecution, chemin: str, contenu: str) -> str:
    return asyncio.run(OUTIL_ECRIRE.executer({"chemin": chemin, "contenu": contenu}, contexte))


def test_retour_relu_et_lint_absent(contexte: ContexteExecution, commandes: list[str]) -> None:
    texte = _ecrire(contexte, "app.py", "print('a')\nprint('b')\n")
    assert "verified: re-read OK, 22 bytes, 2 lines" in texte
    assert "lint: skipped" in texte
    assert 'files_modified: ["app.py"]' in texte
    assert commandes and "ruff" in commandes[0]


def test_probleme_de_lint_rendu_au_modele(contexte: ContexteExecution, monkeypatch: pytest.MonkeyPatch) -> None:
    async def lint_en_echec(contexte: ContexteExecution, commande: str) -> tuple[int, str]:
        return 1, "app.py:1:1: F401 'os' imported but unused\n"

    monkeypatch.setattr(verification_ecriture, "_executer_lint", lint_en_echec)
    texte = _ecrire(contexte, "app.py", "import os\n")
    assert "lint: ruff reported problems" in texte
    assert "F401" in texte


def test_javascript_passe_par_node_check(contexte: ContexteExecution, commandes: list[str]) -> None:
    texte = _ecrire(contexte, "web/app.js", "console.log(1);\n")
    assert "node --check" in commandes[-1]
    assert "lint: skipped" in texte


def test_extension_sans_linter_est_ignoree(contexte: ContexteExecution, commandes: list[str]) -> None:
    texte = _ecrire(contexte, "notes.txt", "rien\n")
    assert commandes == []
    assert "lint: skipped (no linter for .txt)" in texte


def test_ecriture_groupee_liste_tous_les_fichiers(contexte: ContexteExecution, commandes: list[str]) -> None:
    fichiers = "=== FILE: a.py ===\nx = 1\n=== FILE: b.py ===\ny = 2\n"
    texte = asyncio.run(OUTIL_GROUPE.executer({"fichiers": fichiers}, contexte))
    assert 'files_modified: ["a.py", "b.py"]' in texte
    assert texte.count("verified: re-read OK") == 2
