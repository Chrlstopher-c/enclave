"""Image produite par un outil : elle repart au modèle dans un message user juste après le résultat texte."""

from __future__ import annotations

from pathlib import Path

from backend.inference.appels import images_du_tour
from backend.inference.engines_adapters.contrat import PartieImageChemin, PartieTexte
from backend.outils.contrat import ContexteExecution


def _contexte(racine: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id="conv-test", racine_bac=racine)


def test_image_produite_repart_dans_un_message_user_apres_l_outil(tmp_path: Path) -> None:
    contexte = _contexte(tmp_path)
    contexte.images_produites.append(tmp_path / "rendu.png")

    messages = images_du_tour(contexte, "executer_python")

    assert len(messages) == 1
    message = messages[0]
    assert message.role == "user"
    assert isinstance(message.content, list)
    assert isinstance(message.content[0], PartieTexte)
    assert "executer_python" in message.content[0].text
    image = message.content[1]
    assert isinstance(image, PartieImageChemin)
    assert image.type_mime == "image/png"
    assert contexte.images_produites == []


def test_sans_image_produite_aucun_message_supplementaire(tmp_path: Path) -> None:
    assert images_du_tour(_contexte(tmp_path), "executer_python") == []
