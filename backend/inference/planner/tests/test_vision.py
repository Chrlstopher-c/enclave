"""Projecteur de vision : réserve de VRAM retirée du budget, et cache d'experts d'un plan éprouvé.

Aucun GPU ici : le planificateur est pur, et les fonctions de réserve ne touchent à rien.
"""

from __future__ import annotations

from backend.inference.planner import DemandeDeChargement, planifier
from backend.inference.planner.tests.conftest import profil_5080
from backend.inference.planner.vision import MIO, TAMPON_ENCODAGE_IMAGE_OCTETS, moe_cache_ajuste, octets_reserves_vision
from backend.inference.planner.entrees import MetadonneesModele, PreferencesUtilisateur

PROJECTEUR_QWEN4 = 902_822_144


def test_reserve_vision_additionne_poids_et_tampon_d_encodage() -> None:
    assert octets_reserves_vision(PROJECTEUR_QWEN4) == PROJECTEUR_QWEN4 + TAMPON_ENCODAGE_IMAGE_OCTETS


def test_sans_projecteur_aucune_reserve() -> None:
    assert octets_reserves_vision(0) == 0


def test_cache_experts_du_plan_eprouve_diminue_de_la_reserve() -> None:
    reserve_mib = -(-octets_reserves_vision(PROJECTEUR_QWEN4) // MIO)
    assert moe_cache_ajuste(6800, PROJECTEUR_QWEN4) == 6800 - reserve_mib


def test_cache_experts_inchange_sans_projecteur_ou_sans_cache() -> None:
    assert moe_cache_ajuste(6800, 0) == 6800
    assert moe_cache_ajuste(None, PROJECTEUR_QWEN4) is None


def test_planification_retire_la_reserve_du_budget_vram(modele_grand: MetadonneesModele) -> None:
    """Le projecteur réduit les couches tenables : le planificateur doit l'avoir retiré de son budget."""
    sans = planifier(DemandeDeChargement(metadonnees=modele_grand, profil=profil_5080(),
                                         preferences=PreferencesUtilisateur()))
    avec = planifier(DemandeDeChargement(metadonnees=modele_grand, profil=profil_5080(),
                                         preferences=PreferencesUtilisateur(),
                                         octets_projecteur=6 * 1024 * MIO))

    assert avec.couches_gpu.valeur < sans.couches_gpu.valeur
