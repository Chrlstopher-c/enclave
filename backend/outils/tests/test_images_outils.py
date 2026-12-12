"""Images produites par un outil : détection dans le bac, et bloc de conscience visuelle de l'invite."""

from __future__ import annotations

from pathlib import Path

from backend.outils import avec_bloc_vision
from backend.outils.balayage_bac import images_nouvelles


def test_images_nouvelles_ne_rend_que_les_images_apparues(tmp_path: Path) -> None:
    (tmp_path / "ancienne.png").write_bytes(b"ancienne")
    avant = frozenset({"ancienne.png"})
    (tmp_path / "rendu.png").write_bytes(b"rendu")
    (tmp_path / "rapport.txt").write_text("texte", encoding="utf-8")

    trouvees = images_nouvelles(tmp_path, avant)

    assert trouvees == [tmp_path / "rendu.png"]


def test_bloc_vision_present_seulement_si_le_projecteur_est_charge() -> None:
    socle = "SOCLE"

    assert avec_bloc_vision(socle, vision=False) == socle
    avec = avec_bloc_vision(socle, vision=True)
    assert avec.startswith(socle)
    assert "images" in avec.lower()
    assert "Image produite par l'outil" in avec
