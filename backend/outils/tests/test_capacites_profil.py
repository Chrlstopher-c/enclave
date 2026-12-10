"""Un profil restreint (Conversation) ne doit annoncer que ses outils : ni maison à lire, ni machine, ni shell."""

from __future__ import annotations

from backend.outils import prompt_socle

OUTILS_CONVERSATION = ["recherche_web", "recuperer_page", "executer_python", "creer_artefact", "presenter_fichier"]


def test_profil_conversation_borne_ses_capacites() -> None:
    socle = prompt_socle("modele", OUTILS_CONVERSATION)
    assert "THIS CONVERSATION'S ABILITIES" in socle
    assert "METHODS (read before the matching step)" not in socle
    assert "<env>" not in socle
    assert "no file tools" in socle


def test_tous_les_outils_gardent_la_maison_complete() -> None:
    socle = prompt_socle("modele", None)
    assert "THIS CONVERSATION'S ABILITIES" not in socle
    assert "YOUR HOME" in socle
