"""Tête MTP : `draft-mtp` à deux jetons, seulement pour une architecture mesurée qui en porte une."""

from __future__ import annotations

from pathlib import Path

from backend.inference.engines_adapters import processus_llama_server as serveur
from backend.models.tests.fabrique_gguf import ecrire_gguf


def _gguf(dossier: Path, architecture: str, tetes_mtp: int | None) -> str:
    cles: dict[str, object] = {"general.architecture": architecture, f"{architecture}.block_count": 2}
    if tetes_mtp is not None:
        cles[f"{architecture}.nextn_predict_layers"] = tetes_mtp
    return str(ecrire_gguf(dossier / "modele.gguf", cles, []))  # type: ignore[arg-type]


def test_qwen4_avec_tete_mtp_active_le_speculatif_a_deux_jetons(tmp_path: Path) -> None:
    assert serveur._arguments_mtp(_gguf(tmp_path, "qwen4exp", 1)) == [
        "--spec-type", "draft-mtp", "--spec-draft-n-max", "2",
    ]


def test_sans_tete_mtp_rien(tmp_path: Path) -> None:
    assert serveur._arguments_mtp(_gguf(tmp_path, "qwen4exp", None)) == []
    assert serveur._arguments_mtp(_gguf(tmp_path, "qwen4exp", 0)) == []


def test_architecture_non_mesuree_rien(tmp_path: Path) -> None:
    assert serveur._arguments_mtp(_gguf(tmp_path, "glm4moe", 1)) == []


def test_fichier_absent_rien() -> None:
    assert serveur._arguments_mtp("/inexistant/modele.gguf") == []
