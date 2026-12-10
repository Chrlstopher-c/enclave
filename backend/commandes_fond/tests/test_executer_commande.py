"""Outil `run_command` (executer_commande) : compte rendu au contrat, passage en fond, code non nul, délai."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from backend.commandes_fond import atelier, suivi
from backend.commandes_fond import registre
from backend.commandes_fond.tests.faux_atelier import FauxAtelier
from backend.outils import executer_commande as outil
from backend.outils.contrat import ContexteExecution, EchecOutil


@pytest.fixture
def faux(monkeypatch: pytest.MonkeyPatch) -> FauxAtelier:
    f = FauxAtelier()
    monkeypatch.setattr(atelier, "lancer", f.lancer)
    monkeypatch.setattr(atelier, "lire", f.lire)
    monkeypatch.setattr(atelier, "arreter", f.arreter)
    monkeypatch.setattr(suivi, "POLL_S", 0.01)
    monkeypatch.setattr(outil, "emplacement_atelier", lambda racine: ("workspace", "conv-outil"))
    monkeypatch.setattr(outil, "preparer_bac", lambda racine: None)
    return f


def _contexte(tmp_path: Path) -> ContexteExecution:
    # Mode projet : pas de balayage du bac, donc pas de base de données dans ce test.
    return ContexteExecution(conversation_id="conv-outil", racine_bac=tmp_path, projet="demo")


def _appel(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    return asyncio.run(outil.executer(arguments, contexte))


def test_schema_expose_timeout_s_avec_son_plafond() -> None:
    proprietes = outil.DESCRIPTION.parametres["properties"]
    assert "timeout_s" in proprietes and "1800" in proprietes["timeout_s"]["description"]


def test_delai_est_borne_et_transmis(faux: FauxAtelier, tmp_path: Path) -> None:
    faux.vivant = False
    _appel({"commande": "ls", "timeout_s": 99999}, _contexte(tmp_path))
    assert faux.timeouts == [1800]
    assert outil._delai({}) == 120 and outil._delai({"timeout_s": "x"}) == 120 and outil._delai({"timeout_s": 0}) == 1


def test_succes_rend_le_code_en_tete(faux: FauxAtelier, tmp_path: Path) -> None:
    faux.morceaux = ["ok\n"]
    faux.vivant = False
    texte = _appel({"commande": "echo ok"}, _contexte(tmp_path))
    assert texte.splitlines()[0] == "exit_code: 0 (ok)"
    assert "ok" in texte


def test_code_non_nul_leve_echec_avec_le_compte_rendu_complet(faux: FauxAtelier, tmp_path: Path) -> None:
    faux.vivant, faux.code = False, 1
    with pytest.raises(EchecOutil) as erreur:
        _appel({"commande": "false"}, _contexte(tmp_path))
    assert str(erreur.value).splitlines()[0] == "exit_code: 1 (error)"


def test_commande_qui_depasse_le_seuil_rend_exit_none(faux: FauxAtelier, tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(suivi, "FOND_AUTO_S", 0.05)
    texte = _appel({"commande": "sleep 9"}, _contexte(tmp_path))
    assert texte.startswith("exit_code: none (moved to background, id cmd_")
    faux.vivant = False
    registre.vider()


def test_atelier_injoignable_devient_un_echec_lisible(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from backend.commandes_fond.atelier import AtelierCommandeInjoignable

    def panne(*_: object) -> None:
        raise AtelierCommandeInjoignable("The workshop is unavailable (down). No command was run.")

    monkeypatch.setattr(atelier, "lancer", panne)
    monkeypatch.setattr(outil, "emplacement_atelier", lambda racine: ("workspace", "conv-outil"))
    monkeypatch.setattr(outil, "preparer_bac", lambda racine: None)
    with pytest.raises(EchecOutil, match="No command was run"):
        _appel({"commande": "ls"}, _contexte(tmp_path))


def test_en_fond_rend_la_main_tout_de_suite(faux: FauxAtelier, tmp_path: Path) -> None:
    """Banc du 25/11/2026 (T4) : un `sleep 300` connu pour être long bloquait 60 s avant le passage en fond."""
    faux.vivant = True
    texte = _appel({"commande": "sleep 300", "en_fond": True}, _contexte(tmp_path))
    assert texte.startswith("exit_code: none (moved to background")
