"""VRAM réservée au projecteur de vision (`mmproj`), retirée du budget avant toute répartition.

Le projecteur charge ses poids sur le GPU, puis un tampon de calcul pour l'encodeur visuel au premier usage
d'une image. Les deux échappent aux couches et aux experts : le planificateur les retire donc du budget.
Poids = taille réelle du fichier. Tampon = 4769 Mio, mesuré le 2026-08-15 sur Qwen3-VL-8B + mmproj F16
(RTX 3060, chemin bindings) : seule mesure disponible, gardée telle quelle par prudence.
"""

from __future__ import annotations

import math

MIO = 1024 * 1024
TAMPON_ENCODAGE_IMAGE_OCTETS = 512 * MIO  # pic mesuré 12/12 : +266 Mio pour une capture 1920x1080 (2076 jetons)


def octets_reserves_vision(octets_projecteur: int) -> int:
    """VRAM à retirer du budget pour un projecteur de cette taille ; 0 sans projecteur."""
    if octets_projecteur <= 0:
        return 0
    return octets_projecteur + TAMPON_ENCODAGE_IMAGE_OCTETS


def moe_cache_ajuste(moe_cache_mib: int | None, octets_projecteur: int) -> int | None:
    """Cache d'experts d'un plan éprouvé, diminué de la réserve vision. Inchangé sans cache ni projecteur.

    Le plancher de 1 Mio évite un plan invalide (`gt=0`) ; un cache si petit ne tient pas dans le
    budget, ce que le chargement signalera comme un échec de VRAM, donc une dégradation.
    """
    reserve = octets_reserves_vision(octets_projecteur)
    if moe_cache_mib is None or reserve == 0:
        return moe_cache_mib
    return max(1, moe_cache_mib - math.ceil(reserve / MIO))
