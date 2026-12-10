"""Une réponse qui se termine par une question à l'utilisateur n'est pas une promesse non tenue."""

from __future__ import annotations

from backend.inference.reprise import promesse_non_tenue


def test_offre_finale_en_question_nest_pas_une_annonce() -> None:
    assert not promesse_non_tenue("Voici qui je suis.\n\nVeux-tu que je vérifie sur le web le sens de GSQ ?")
    assert not promesse_non_tenue("Je réponds en français.\n\nTu veux qu'on démarre sur un projet précis ?")
    assert not promesse_non_tenue("Résumé fait.\n**Je lance les tests maintenant ?**")


def test_une_vraie_annonce_reste_detectee() -> None:
    assert promesse_non_tenue("Le fichier est prêt.\nJe lance les tests maintenant.")
    assert promesse_non_tenue("Je vais vérifier le code :")
