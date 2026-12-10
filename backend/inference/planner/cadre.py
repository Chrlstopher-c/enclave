"""Cadre et répartition d'un calcul de plan : ce que la résolution reçoit, ce qu'elle rend.

Sorti de `reglages.py` pour tenir sous la taille d'un module ; `reglages` les réexporte.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from backend.inference.planner.entrees import MetadonneesModele, Moteur, PreferencesUtilisateur, TypeCacheKV
from backend.inference.planner.paliers import Palier
from backend.inference.planner.plan import ValeurJustifiee


class CadreCalcul(BaseModel):
    """Tout ce dont la résolution a besoin, réuni pour éviter des signatures à huit paramètres."""

    model_config = ConfigDict(frozen=True)

    metadonnees: MetadonneesModele
    preferences: PreferencesUtilisateur
    palier: Palier
    moteur: Moteur
    type_kv: TypeCacheKV
    flash_attention: bool
    vram_disponible_octets: int

    # Plafond hérité d'un plan qui vient d'échouer. Sans lui, un palier qui compresse le cache KV
    # libère de la VRAM et se met à proposer PLUS de couches que le plan échoué : le garde-fou de
    # `est_plus_conservateur_que` l'écarterait, et la dégradation sauterait des paliers utiles.
    plafond_couches_externe: int | None = None

    # Même garde-fou sur l'autre axe de placement : nombre maximal de blocs dont les experts peuvent
    # résider en VRAM. Il vaut pour les deux stratégies — dans la coupe par couches, une couche sur
    # GPU emporte ses experts, donc ce plafond borne aussi le nombre de couches.
    plafond_experts_gpu_externe: int | None = None

    # Faux quand le moteur a déclaré ne pas savoir rappeler des tenseurs en mémoire hôte : la
    # stratégie elle-même est disqualifiée, la redimensionner ne servirait à rien.
    deport_experts_autorise: bool = True


class Repartition(BaseModel):
    """Triplet cohérent contexte / batch / couches, chacun avec sa justification."""

    model_config = ConfigDict(frozen=True)

    contexte: ValeurJustifiee[int]
    batch: ValeurJustifiee[int]
    couches_gpu: ValeurJustifiee[int]

    # Blocs dont les tenseurs d'experts partent en mémoire hôte. `None` = axe sans objet (modèle
    # dense, vLLM, ou stratégie écartée) ; tuple vide = MoE dont tous les experts tiennent en VRAM.
    experts_deportes: ValeurJustifiee[tuple[int, ...]] | None = None
    octets_experts_hote: int = 0

    # vLLM uniquement : la capture de graphes CUDA a-t-elle dû être abandonnée faute de VRAM ? Décidé
    # ici parce que c'est la répartition qui arbitre contexte contre place laissée aux graphes.
    mode_eager: bool = False
