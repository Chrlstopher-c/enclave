"""Domaine `inference` — décider d'un plan de chargement, l'appliquer, générer.

Interface publique du domaine. Deux surfaces distinctes :

- le **planificateur** (`planifier`, `degrader`) est pur : il décide à partir de mesures qu'on lui donne, ne
  touche ni GPU ni disque, et se teste sans matériel ;
- le **superviseur** applique : il charge, sonde, génère, décharge.

`creer_moteur_chat` est la fabrique que le domaine `chat` cherche à l'exécution. La boucle d'outils vit dans
`boucle.py`, découpée par responsabilité (appels, diffusion, relances, anti-boucle, voix du harnais).

Aucun import de `backend.chat` dans ce domaine : la dépendance ne va que dans un sens.
"""

from backend.inference.engines_adapters import MessageChat, OptionsGeneration, superviseur
from backend.inference.moteur import MoteurChat, creer_moteur_chat
from backend.inference.planner import (
    DemandeDeChargement,
    MetadonneesModele,
    PlanDeChargement,
    PreferencesUtilisateur,
    ProfilMachine,
    degrader,
    planifier,
)

__all__ = [
    # Planification — pure, testable sans GPU
    "DemandeDeChargement",
    "MetadonneesModele",
    "PlanDeChargement",
    "PreferencesUtilisateur",
    "ProfilMachine",
    "planifier",
    "degrader",
    # Exécution
    "superviseur",
    "MessageChat",
    "OptionsGeneration",
    # Pont vers le domaine chat
    "MoteurChat",
    "creer_moteur_chat",
]
