"""Registre des commandes : état, passage en fond, avis de fin consommés une seule fois."""

from __future__ import annotations


from backend.commandes_fond import registre
from backend.commandes_fond.modeles import Cible


def _cible() -> Cible:
    return Cible(racine="workspace", sous_dossier="conv-1")


def test_creer_donne_un_identifiant_de_commande_et_le_retrouve() -> None:
    suivi = registre.creer("conv-1", "app-1", "ls", _cible())
    assert suivi.commande_id.startswith("cmd_") and len(suivi.commande_id) == 16
    assert registre.obtenir(suivi.commande_id) is suivi
    assert [s.commande_id for s in registre.lister("conv-1")] == [suivi.commande_id]
    assert registre.lister("autre") == []


def test_passer_en_fond_change_l_etat_et_leve_l_attente() -> None:
    suivi = registre.creer("conv-1", "app-1", "sleep 9", _cible())
    assert not suivi.fond.is_set()
    registre.passer_en_fond(suivi)
    assert suivi.etat == "en_fond" and suivi.fond.is_set()
    registre.passer_en_fond(suivi)
    assert suivi.etat == "en_fond", "idempotent"


def test_avis_en_attente_est_rendu_une_fois_puis_vide() -> None:
    registre.ajouter_avis("conv-1", "[harness] fini")
    registre.ajouter_avis("conv-1", "[harness] encore")
    assert registre.avis_en_attente("conv-1") == ["[harness] fini", "[harness] encore"]
    assert registre.avis_en_attente("conv-1") == []
    assert registre.avis_en_attente("autre") == []


def test_oublier_retire_la_commande() -> None:
    suivi = registre.creer("conv-1", "app-1", "ls", _cible())
    registre.oublier(suivi.commande_id)
    assert registre.obtenir(suivi.commande_id) is None
