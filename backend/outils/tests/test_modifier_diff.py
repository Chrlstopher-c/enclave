"""Correction par remplacement exact (story 2.2) : un seul `old`, et le diff renvoyé (≤ 40 lignes)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from backend.chat.modeles import ResumeConversation
from backend.outils.contrat import ContexteExecution, EchecOutil
from backend.outils.diff_fichier import LIGNES_DIFF_MAX, diff_borne
from backend.outils.fichiers_bac import OUTIL_ECRIRE, OUTIL_MODIFIER


@pytest.fixture
def contexte(conversation: ResumeConversation, racine_bac: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)


def _executer(outil, arguments: dict, contexte: ContexteExecution) -> str:
    return asyncio.run(outil.executer(arguments, contexte))


def _echec(outil, arguments: dict, contexte: ContexteExecution) -> str:
    with pytest.raises(EchecOutil) as info:
        _executer(outil, arguments, contexte)
    return str(info.value)


def test_remplacement_unique_renvoie_le_diff(contexte: ContexteExecution) -> None:
    _executer(OUTIL_ECRIRE, {"chemin": "page.html", "contenu": "<p>un</p>\n<p>deux</p>\n"}, contexte)
    texte = _executer(OUTIL_MODIFIER, {"chemin": "page.html", "ancien": "<p>deux</p>", "nouveau": "<p>trois</p>"},
                      contexte)
    assert "@@" in texte
    assert "-<p>deux</p>" in texte and "+<p>trois</p>" in texte
    assert 'files_modified: ["page.html"]' in texte


def test_zero_occurrence_dit_quoi_faire(contexte: ContexteExecution) -> None:
    _executer(OUTIL_ECRIRE, {"chemin": "a.txt", "contenu": "alpha\nbeta\n"}, contexte)
    message = _echec(OUTIL_MODIFIER, {"chemin": "a.txt", "ancien": "gamma", "nouveau": "x"}, contexte)
    assert "0 occurrences" in message
    assert "read_file" in message


def test_plusieurs_occurrences_donnent_les_lignes(contexte: ContexteExecution) -> None:
    _executer(OUTIL_ECRIRE, {"chemin": "b.txt", "contenu": "x\nfoo\ny\nfoo\nz\nfoo\n"}, contexte)
    message = _echec(OUTIL_MODIFIER, {"chemin": "b.txt", "ancien": "foo", "nouveau": "bar"}, contexte)
    assert "3 occurrences" in message
    assert "lines 2, 4, 6" in message


def test_diff_borne_a_quarante_lignes() -> None:
    avant = "".join(f"ligne {i}\n" for i in range(300))
    apres = avant.replace("ligne 5\n", "ligne cinq\n").replace("ligne 250\n", "ligne deux cent cinquante\n")
    diff = diff_borne(avant, apres, "grand.txt")
    assert len(diff.splitlines()) <= LIGNES_DIFF_MAX
    assert "+ligne cinq" in diff


def test_diff_vide_quand_rien_ne_change() -> None:
    assert diff_borne("a\n", "a\n", "a.txt") == "(no change)"


def test_un_remplacement_sans_effet_est_un_echec(contexte: ContexteExecution) -> None:
    """Banc du 25/11/2026 : 155 remplacements d'un texte par lui-même rendus « edited », boucle invisible."""
    _executer(OUTIL_ECRIRE, {"chemin": "db.py", "contenu": "from typing import Optional\n"}, contexte)
    texte = _echec(OUTIL_MODIFIER, {"chemin": "db.py", "ancien": "from typing import Optional",
                                    "nouveau": "from typing import Optional"}, contexte)
    assert "nothing changed" in texte and "Do not repeat" in texte
