"""Résultats de commande (story 2.3) : début 40 % + fin 60 %, sortie complète écrite dans `.echohub/sorties/`."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

from backend.chat.modeles import ResumeConversation
from backend.outils import executer_python, registre, sorties
from backend.outils.contrat import ContexteExecution, LONGUEUR_RESULTAT_MAX, tronque_debut_fin


@pytest.fixture
def contexte(conversation: ResumeConversation, racine_bac: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)


def test_troncature_quarante_soixante() -> None:
    texte = "a" * 100 + "b" * 100
    rendu = tronque_debut_fin(texte, 50)
    debut, _, reste = rendu.partition("\n[… 150 chars omitted …]\n")
    assert debut == "a" * 20
    assert reste == "b" * 30


def test_texte_court_inchange() -> None:
    assert tronque_debut_fin("court", 50) == "court"


def test_executer_python_donne_code_et_sortie_complete(contexte: ContexteExecution) -> None:
    code = "print('x' * 20000)\n"
    texte = asyncio.run(executer_python.executer({"code": code}, contexte))
    assert texte.startswith("exit_code: 0 (ok)")
    assert "duration:" in texte
    assert re.search(r"stdout \(20001 chars, showing first 40% \+ last 60%\):", texte)
    assert "chars omitted" in texte
    chemin = re.search(r"\[full output: (\S+)\]", texte)
    assert chemin, texte
    assert chemin.group(1).startswith("/workspace/") and "/.echohub/sorties/" in chemin.group(1)
    fichiers = list((contexte.racine_bac / ".echohub" / "sorties").glob("*.txt"))
    assert len(fichiers) == 1 and fichiers[0].read_text(encoding="utf-8").count("x") == 20000


def test_code_de_sortie_non_nul_nomme_son_sens(contexte: ContexteExecution) -> None:
    texte = asyncio.run(executer_python.executer({"code": "import sys\nsys.exit(3)\n"}, contexte))
    assert texte.startswith("exit_code: 3 (error)")


def test_resultat_generique_long_ecrit_sur_disque(contexte: ContexteExecution, monkeypatch: pytest.MonkeyPatch) -> None:
    async def sortie_longue(arguments: dict, contexte: ContexteExecution) -> str:
        return "z" * (LONGUEUR_RESULTAT_MAX * 2)

    monkeypatch.setattr(registre._OUTILS["recuperer_page"], "executer", sortie_longue)
    rendu = asyncio.run(registre.executer("recuperer_page", {"url": "https://exemple.test"}, contexte))
    assert rendu.succes and "chars omitted" in rendu.texte
    assert "[full output: " in rendu.texte
    assert len(rendu.texte) < LONGUEUR_RESULTAT_MAX + 200


def test_sortie_ecrite_sans_racine_utilisable_ne_leve_pas(tmp_path: Path) -> None:
    fichier = tmp_path / "pas-un-dossier"
    fichier.write_text("bloque le dossier", encoding="utf-8")
    assert sorties.ecrire_sortie(fichier, "texte") is None


def test_lecture_de_la_sortie_autorisee(contexte: ContexteExecution) -> None:
    texte = asyncio.run(executer_python.executer({"code": "print('y' * 9000)\n"}, contexte))
    chemin = re.search(r"\[full output: \S*\.echohub/sorties/([^\]]+)\]", texte)
    assert chemin
    assert sorties.chemin_sortie_lisible(f".echohub/sorties/{chemin.group(1)}")
    assert not sorties.chemin_sortie_lisible(".echohub/instantanes.git/HEAD")
