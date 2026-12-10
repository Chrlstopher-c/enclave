"""`suivre_taches` : liste remplacée en entier, raison exigée pour bloquer ou abandonner."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from backend.outils.contrat import ContexteExecution, EchecOutil
from backend.outils.suivre_taches import OUTIL, taches_ouvertes


def _contexte(tmp_path: Path, conversation: str = "conv-taches") -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation, racine_bac=tmp_path)


def _appeler(arguments: dict, contexte: ContexteExecution) -> str:
    return asyncio.run(OUTIL.executer(arguments, contexte))


def test_liste_rendue_et_taches_ouvertes(tmp_path: Path) -> None:
    contexte = _contexte(tmp_path)
    sortie = _appeler({"taches": [{"titre": "Squelette", "etat": "done", "preuve": "ls : 4 fichiers"},
                                  {"titre": "API", "etat": "in_progress"},
                                  {"titre": "Tests", "etat": "todo"}]}, contexte)
    assert sortie.startswith("Tasks (1/3 done)") and "[x] Squelette" in sortie and "[>] API" in sortie
    assert taches_ouvertes("conv-taches") == ["API", "Tests"]
    _appeler({"todos": [{"titre": "API", "etat": "done", "preuve": "curl → 200"},
                                  {"titre": "Tests", "etat": "abandoned",
                                                            "raison": "hors périmètre"}]}, contexte)
    assert taches_ouvertes("conv-taches") == []


def test_bloque_sans_raison_refuse_et_etat_inconnu_refuse(tmp_path: Path) -> None:
    with pytest.raises(EchecOutil):
        _appeler({"taches": [{"titre": "Clé Stripe", "etat": "blocked"}]}, _contexte(tmp_path, "c2"))
    with pytest.raises(EchecOutil):
        _appeler({"taches": [{"titre": "X", "etat": "presque"}]}, _contexte(tmp_path, "c2"))
    assert taches_ouvertes("c2") == []


def test_fait_exige_une_preuve_et_liste_inchangee_refusee(tmp_path: Path) -> None:
    contexte = _contexte(tmp_path, "c3")
    _appeler({"taches": [{"titre": "API", "etat": "in_progress"}]}, contexte)
    with pytest.raises(EchecOutil, match="without `evidence`"):
        _appeler({"taches": [{"titre": "API", "etat": "done"}]}, contexte)
    sortie = _appeler({"taches": [{"titre": "API", "etat": "done", "preuve": "pytest -q : 9 passed"}]}, contexte)
    assert "evidence: pytest -q : 9 passed" in sortie
    with pytest.raises(EchecOutil, match="list is unchanged"):
        _appeler({"taches": [{"titre": "API", "etat": "done", "preuve": "pytest -q : 9 passed"}]}, contexte)
