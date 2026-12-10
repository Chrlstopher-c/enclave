"""Raisonnement sans `<think>` ouvrant mais fermé par un `</think>` orphelin : retiré du visible."""

from __future__ import annotations

from backend.inference.harnais_outils import visible


def test_fermeture_orpheline_retire_le_raisonnement_qui_precede() -> None:
    assert visible("Je cherche la faille.\n</think>\n\nVoici la réponse.") == "Voici la réponse."


def test_raisonnement_ouvert_et_ferme_retire_comme_avant() -> None:
    assert visible("<think>raison</think>Réponse") == "Réponse"


def test_raisonnement_ouvert_sans_fin_retire_tout() -> None:
    assert visible("<think>raison sans fin") == ""
