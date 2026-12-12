"""Preuves de l'outil `blender` — la commande construite, le délai, les fichiers balayés, les refus.

L'atelier est simulé à la frontière de `bac_a_sable` (`_executer_commande_atelier`) : aucun conteneur,
aucun Blender réel. Le fake écrit un « rendu » dans le bac, comme le ferait Blender, pour prouver que
le balayage le rattache à la conversation.
"""

from __future__ import annotations

import asyncio
import shlex
from pathlib import Path
from typing import Any

import pytest

from backend.chat.modeles import ResumeConversation
from backend.core import get_settings
from backend.outils import atelier, bac_a_sable, blender
from backend.outils.contrat import ContexteExecution, EchecOutil


@pytest.fixture
def commandes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Enregistre chaque commande reçue de l'atelier ; rend un succès sans sortie."""
    recus: list[dict[str, Any]] = []

    def _faux(commande: str, sous_dossier: str, timeout_s: int, racine: str = "workspace") -> atelier.ReponseAtelier:
        recus.append({"commande": commande, "timeout_s": timeout_s, "sous_dossier": sous_dossier})
        return atelier.ReponseAtelier(code_retour=0, sortie="Blender 5.3.1", erreur="", duree_s=2.0, tue=False)

    monkeypatch.setattr(bac_a_sable, "_executer_commande_atelier", _faux)
    return recus


def _contexte(conversation: ResumeConversation, racine_bac: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)


def test_commande_cite_chaque_argument_et_garde_le_script_intact(
    conversation: ResumeConversation, racine_bac: Path, commandes: list[dict[str, Any]]
) -> None:
    script = "import bpy\nbpy.ops.mesh.primitive_cube_add()\nprint('ok \"quoted\" $HOME')"

    asyncio.run(blender.executer({"script": script}, _contexte(conversation, racine_bac)))

    argv = shlex.split(commandes[0]["commande"])
    assert argv[:2] == ["blender", "-b"]
    assert argv[argv.index("--python-exit-code") + 1] == "1"
    assert argv[argv.index("--python-expr") + 1] == script, "le script doit arriver tel quel, sans interpolation"


def test_blend_fourni_passe_avant_le_script(
    conversation: ResumeConversation, racine_bac: Path, commandes: list[dict[str, Any]]
) -> None:
    racine_bac.mkdir(parents=True, exist_ok=True)
    (racine_bac / "scene.blend").write_bytes(b"BLENDER")

    asyncio.run(blender.executer({"script": "print(1)", "blend_file": "scene.blend"},
                                 _contexte(conversation, racine_bac)))

    argv = shlex.split(commandes[0]["commande"])
    assert argv[:3] == ["blender", "-b", "scene.blend"]


def test_delai_par_defaut_puis_borne(
    conversation: ResumeConversation, racine_bac: Path, commandes: list[dict[str, Any]]
) -> None:
    contexte = _contexte(conversation, racine_bac)
    for demande, attendu in [({}, 600), ({"timeout_s": 99_999}, 3600), ({"timeout_s": 0}, 1),
                             ({"timeout_s": "abc"}, 600), ({"timeout_s": 120}, 120)]:
        asyncio.run(blender.executer({"script": "print(1)", **demande}, contexte))
        assert commandes[-1]["timeout_s"] == attendu, demande


def test_fichiers_produits_sont_balayes_et_deposes(
    conversation: ResumeConversation, racine_bac: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _rendu(commande: str, sous_dossier: str, timeout_s: int, racine: str = "workspace") -> atelier.ReponseAtelier:
        (get_settings().atelier_workspace / sous_dossier / "rendu.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        return atelier.ReponseAtelier(code_retour=0, sortie="Saved: rendu.png", erreur="", duree_s=3.0, tue=False)

    monkeypatch.setattr(bac_a_sable, "_executer_commande_atelier", _rendu)

    texte = asyncio.run(blender.executer({"script": "render"}, _contexte(conversation, racine_bac)))

    assert "exit_code: 0" in texte
    assert "files_produced: rendu.png (id " in texte


def test_fichier_blend_produit_est_depose(
    conversation: ResumeConversation, racine_bac: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _sauve(commande: str, sous_dossier: str, timeout_s: int, racine: str = "workspace") -> atelier.ReponseAtelier:
        (get_settings().atelier_workspace / sous_dossier / "scene.blend").write_bytes(b"BLENDER-v500")
        return atelier.ReponseAtelier(code_retour=0, sortie="", erreur="", duree_s=1.0, tue=False)

    monkeypatch.setattr(bac_a_sable, "_executer_commande_atelier", _sauve)

    texte = asyncio.run(blender.executer({"script": "save"}, _contexte(conversation, racine_bac)))

    assert "files_produced: scene.blend (id " in texte


def test_atelier_injoignable_rend_un_echec_actionnable(
    conversation: ResumeConversation, racine_bac: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _coupe(commande: str, sous_dossier: str, timeout_s: int, racine: str = "workspace") -> atelier.ReponseAtelier:
        raise atelier.AtelierInjoignable(atelier._message_repli("service non joignable"))

    monkeypatch.setattr(bac_a_sable, "_executer_commande_atelier", _coupe)

    texte = asyncio.run(blender.executer({"script": "print(1)"}, _contexte(conversation, racine_bac)))

    assert "exit_code: -1" in texte
    assert "the workshop is not available" in texte


def test_script_absent_leve_un_echec(conversation: ResumeConversation, racine_bac: Path,
                                     commandes: list[dict[str, Any]]) -> None:
    with pytest.raises(EchecOutil):
        asyncio.run(blender.executer({"script": "  "}, _contexte(conversation, racine_bac)))
    assert commandes == [], "rien ne doit partir vers l'atelier sans script"


def test_blend_inexistant_leve_un_echec(conversation: ResumeConversation, racine_bac: Path,
                                        commandes: list[dict[str, Any]]) -> None:
    with pytest.raises(EchecOutil):
        asyncio.run(blender.executer({"script": "print(1)", "blend_file": "absent.blend"},
                                     _contexte(conversation, racine_bac)))
    assert commandes == []
