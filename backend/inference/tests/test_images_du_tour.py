"""Image produite par un outil : elle repart au modèle dans un message user juste après le résultat texte."""

from __future__ import annotations

from pathlib import Path

from backend.inference.appels import TAILLE_IMAGE_MAX, images_du_tour, images_pour_fil
from backend.inference.engines_adapters.contrat import PartieImageChemin, PartieTexte
from backend.outils.contrat import ContexteExecution


def _contexte(racine: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id="conv-test", racine_bac=racine)


def test_image_produite_repart_dans_un_message_user_apres_l_outil(tmp_path: Path) -> None:
    contexte = _contexte(tmp_path)
    (tmp_path / "rendu.png").write_bytes(b"png")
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


def test_image_trop_grosse_ni_fil_ni_modele(tmp_path: Path) -> None:
    contexte = _contexte(tmp_path)
    (tmp_path / "grosse.png").write_bytes(b"0" * (TAILLE_IMAGE_MAX + 1))
    contexte.images_produites.append(tmp_path / "grosse.png")

    assert images_pour_fil(contexte) == []
    assert images_du_tour(contexte, "executer_commande") == []


def test_images_pour_fil_donnent_nom_mime_et_base64(tmp_path: Path) -> None:
    contexte = _contexte(tmp_path)
    (tmp_path / "capture.png").write_bytes(b"\x89PNG")
    contexte.images_produites.append(tmp_path / "capture.png")

    assert images_pour_fil(contexte) == [{"nom": "capture.png", "mime": "image/png", "base64": "iVBORw=="}]
