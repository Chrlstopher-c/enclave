"""Liste d'outils d'une session réelle : ceux de Noctis et d'EchoHub utiles, jamais ceux du mode atelier."""

from __future__ import annotations

import pytest

from backend.inference import externes
from backend.outils import registre
from backend.outils.contrat import ContexteExecution

DELEGUES = ["lire_fichier", "executer_commande", "presenter_fichier"]
ATELIER = {"executer_python", "executer_blender", "mcp_outils", "mcp_appeler", "chercher_outil"}


@pytest.fixture
def reelle():
    externes.definir("c-liste", DELEGUES, [])
    yield "c-liste"
    externes.definir("c-liste", [], [])


def _noms(conversation_id: str | None) -> set[str]:
    return {t["function"]["name"] for t in registre.format_moteur(conversation_id=conversation_id)}


def test_une_session_reelle_n_annonce_aucun_outil_de_l_atelier(reelle: str) -> None:
    noms = _noms(reelle)
    assert not noms & ATELIER
    assert set(DELEGUES) <= noms


def test_le_mode_atelier_garde_ses_outils() -> None:
    assert ATELIER - {"chercher_outil"} <= _noms(None)


@pytest.mark.asyncio
async def test_un_outil_de_l_atelier_est_refuse_en_session_reelle_avec_la_liste_declaree(
    reelle: str, tmp_path
) -> None:
    contexte = ContexteExecution(conversation_id=reelle, racine_bac=tmp_path)
    resultat = await registre.executer("executer_python", {"code": "print(1)"}, contexte)
    assert not resultat.succes
    assert "Available tools:" in resultat.texte
    assert "run_python" not in resultat.texte
    assert "read_file" in resultat.texte
