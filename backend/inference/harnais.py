"""Conduite de la boucle d'outils : la conduite unique, l'état d'un tour, les outils qui modifient ou exécutent.

Le harnais ne pousse plus le modèle : il le laisse décider, vérifier, poser une question ou s'arrêter.
Trois relances (`relances.py`), un seul anti-boucle (`anti_boucle.py`), une seule voix `[harness]`
(`voix.py`). Ce module ne porte que la forme de l'état et les listes d'outils qui comptent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field

from backend.inference.activite import Ecriture, SuiviActivite
from backend.inference.anti_boucle import Repetition
from backend.inference.compaction_boucle import EtatCompaction
from backend.inference.engines_adapters.contrat import MessageChat, OptionsGeneration

# Rendu par `relances.consigne_de_relance` : la relance d'annonce passe par le pré-remplissage de l'appel.
PRE_REMPLISSAGE = "\x00pre-remplissage"

# Outils qui modifient le projet : après l'un d'eux, un test ou une commande doit suivre.
OUTILS_ECRITURE = frozenset({"ecrire_fichier", "ecrire_fichiers", "modifier_fichier", "confier_a_haiku",
                             "deleguer_code"})
# Outils qui exécutent : ils valent vérification, réussis ou non.
OUTILS_EXECUTION = frozenset({"executer_commande", "executer_python", "serveur_fond", "executer_blender"})


class Harnais(BaseModel):
    """Réglages de conduite. Une seule conduite existe ; la borne est un garde-fou, jamais un budget."""

    model_config = ConfigDict(frozen=True)

    nom: str
    # Tours d'outils joués dans une génération avant l'arrêt de sûreté. Volontairement très haut : l'atteindre
    # signale une boucle que l'anti-boucle n'a pas coupée, pas une tâche longue.
    tours_absolus_max: int = Field(default=200, ge=1, le=1000)


DEFAUT = Harnais(nom="forge")


def harnais_demande(options: OptionsGeneration) -> str | None:
    """Conduite demandée par l'appelant, si le contrat en porte une. Sans effet tant qu'aucun appelant n'en choisit."""
    valeur = getattr(options, "harnais", None)
    return valeur if isinstance(valeur, str) else None


@dataclass
class EtatBoucle:
    """État d'une génération. Porté par l'appel, jamais par le module."""

    harnais: Harnais
    outils_declares: list[dict[str, Any]] | None
    mode_projet: bool = False
    # Tours d'outils joués dans la génération, et appels réussis cumulés.
    tours_faits: int = 0
    aboutis: int = 0
    dernier_succes: bool = False
    # Fin de la génération sans relance : la boucle rend la main.
    termine: bool = False
    # Relances (`relances.py`). Muet : réarmée à chaque appel joué ; annonce et vérification : une fois par génération.
    relance_muet: bool = False
    relance_annonce: bool = False
    relance_annonce_voix: bool = False
    relance_verif: bool = False
    # Un fichier a été modifié et aucune commande n'a suivi (`appels.maj_verification`).
    code_non_verifie: bool = False
    # Longueur du contexte avant la première relance en cours : une relance ratée ne reste pas au contexte.
    base_relance: int | None = None
    pre_remplissage_permis: bool = False
    pre_rempli: bool = False
    texte_pre_rempli: str = ""
    # Anti-boucle (`anti_boucle.py`).
    repetition: Repetition = field(default_factory=Repetition)
    # Texte du dernier tour du moteur, rangé par `diffusion` ; passage répété en boucle (`boucle_texte`).
    texte_recu: str = ""
    boucle_texte: str | None = None
    coupures_boucle: int = 0
    # Issue du tour précédent (« debut », « succes », « echec », « relance ») : fixe son budget de réflexion.
    issue_tour: str = "debut"
    # Tâches ouvertes de `suivre_taches`, lues après chaque appel : elles fixent les fins d'étape de la compaction.
    taches_ouvertes: list[str] | None = None
    activite: SuiviActivite = field(default_factory=SuiviActivite)
    ecrire_tot: Ecriture | None = None
    compaction: EtatCompaction = field(default_factory=EtatCompaction)
    # Le tour a buté sur la fenêtre : la boucle compacte de force et reprend.
    fenetre_pleine: bool = False
    # Messages EXACTS envoyés au moteur pour le dernier appel (`diffusion.diffuser_tour`), et fiabilité de ce
    # relevé : faux dès qu'un tour a changé ce que le moteur a lu hors de son appel (compaction, reprise).
    envoi: list[MessageChat] | None = None
    modele_fiable: bool = True


def budget_epuise(etat: EtatBoucle) -> bool:
    """Garde-fou absolu : `tours_absolus_max` tours d'outils dans la génération. Journalisé, jamais annoncé."""
    if etat.tours_faits < etat.harnais.tours_absolus_max:
        return False
    logger.warning("Garde-fou de {} tours d'outils atteint : la boucle est arrêtée.", etat.harnais.tours_absolus_max)
    return True
