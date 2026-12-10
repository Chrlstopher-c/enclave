"""Profils de conversation — un style réutilisable : consigne, outils, réglages du modèle, mode projet, Haiku.

Demande de Chris (2026-11-13) : choisir, créer, modifier et supprimer des profils ; deux par défaut, « Coding »
(mode projet, tous les outils) et « Conversation » (outils de base : web, artefacts, calcul).

Lien VIVANT pour le style, les outils et les réglages du modèle : une conversation liée lit ces champs dans son
profil à chaque tour, donc modifier le profil change toutes ses conversations. Le mode projet et Haiku ne sont que
des valeurs de départ, posées au moment où le profil est choisi : ils restent des interrupteurs par conversation.
Les réglages stockés dans la conversation gardent une copie du profil au moment du choix : si le profil disparaît,
la conversation garde ce qu'elle avait.
"""

from __future__ import annotations

import json
import sqlite3
import uuid

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field

from backend.chat.modeles import ParametresEchantillonnage, ReglagesConversation
from backend.core import ErreurPersistance, execute, fetch_all, fetch_one, maintenant, transaction

PROFIL_CODING = "coding"
PROFIL_CONVERSATION = "conversation"
# Outils de base du profil Conversation : chercher, lire une page, calculer, montrer. Ni fichiers ni commandes.
OUTILS_CONVERSATION = ["recherche_web", "recuperer_page", "executer_python", "creer_artefact", "presenter_fichier"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chat_profils (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL,
    style       TEXT NOT NULL DEFAULT '',
    outils      TEXT,
    parametres  TEXT NOT NULL,
    mode_projet INTEGER NOT NULL DEFAULT 0,
    hybride     INTEGER NOT NULL DEFAULT 0,
    cree_le     TEXT NOT NULL,
    maj_le      TEXT NOT NULL
)
"""


class Profil(BaseModel):
    """Un profil tel que l'interface le liste et l'édite."""

    model_config = ConfigDict(extra="forbid")

    id: str
    nom: str = Field(min_length=1, max_length=60)
    style: str = ""
    # `None` = tous les outils, `[]` = aucun : même convention que les réglages de conversation.
    outils: list[str] | None = None
    parametres: ParametresEchantillonnage = Field(default_factory=ParametresEchantillonnage)
    mode_projet: bool = False
    hybride: bool = False


class EditionProfil(BaseModel):
    """Corps de création et de modification : le profil entier, sans identifiant."""

    model_config = ConfigDict(extra="forbid")

    nom: str = Field(min_length=1, max_length=60)
    style: str = ""
    outils: list[str] | None = None
    parametres: ParametresEchantillonnage = Field(default_factory=ParametresEchantillonnage)
    mode_projet: bool = False
    hybride: bool = False


class LiaisonProfil(BaseModel):
    """Profil choisi pour une conversation, `None` = réglages propres à la conversation."""

    model_config = ConfigDict(extra="forbid")

    profil_id: str | None = None


class _Ligne(BaseModel):
    id: str
    nom: str
    style: str
    outils: str | None
    parametres: str
    mode_projet: int
    hybride: int


def _defauts() -> list[Profil]:
    coding = Profil(
        id=PROFIL_CODING, nom="Coding", mode_projet=True,
        style=("Tu es un ingénieur logiciel senior. Tu livres du code qui marche : tu le testes avant de dire que "
               "c'est fini. Réponses courtes et techniques, sans remplissage."),
    )
    conversation = Profil(
        id=PROFIL_CONVERSATION, nom="Conversation", outils=list(OUTILS_CONVERSATION),
        parametres=ParametresEchantillonnage(temperature=0.7, top_p=0.8, top_k=20),
        style=("Tu es un interlocuteur clair et direct. Tu réponds en français naturel et tu vas à l'essentiel. "
               "Quand la réponse dépend de faits récents ou vérifiables, tu cherches sur le web et tu cites tes "
               "sources."),
    )
    return [coding, conversation]


def assurer_schema() -> None:
    """Crée la table ; les profils par défaut ne sont posés qu'à sa création (un profil supprimé ne revient pas)."""
    try:
        with transaction() as conn:
            existait = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'chat_profils'").fetchone()
            conn.execute(_SCHEMA)
            if existait is None:
                for profil in _defauts():
                    conn.execute(_INSERTION, _valeurs(profil))
                logger.info("Profils par défaut créés : Coding, Conversation.")
    except sqlite3.Error as exc:
        logger.error("Table des profils non initialisable : {}", exc)
        raise ErreurPersistance("Profils non initialisables.", details={"cause": str(exc)}) from exc


_INSERTION = ("INSERT INTO chat_profils (id, nom, style, outils, parametres, mode_projet, hybride, cree_le, maj_le) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")


def _valeurs(profil: Profil) -> tuple[object, ...]:
    instant = maintenant()
    outils = None if profil.outils is None else json.dumps(profil.outils)
    return (profil.id, profil.nom, profil.style, outils, profil.parametres.model_dump_json(),
            int(profil.mode_projet), int(profil.hybride), instant, instant)


def _depuis(ligne: _Ligne) -> Profil:
    return Profil(id=ligne.id, nom=ligne.nom, style=ligne.style,
                  outils=None if ligne.outils is None else [str(n) for n in json.loads(ligne.outils)],
                  parametres=ParametresEchantillonnage.model_validate(json.loads(ligne.parametres)),
                  mode_projet=bool(ligne.mode_projet), hybride=bool(ligne.hybride))


_COLONNES = "id, nom, style, outils, parametres, mode_projet, hybride"


def lister() -> list[Profil]:
    assurer_schema()
    return [_depuis(ligne) for ligne in fetch_all(_Ligne, f"SELECT {_COLONNES} FROM chat_profils ORDER BY cree_le")]


def lire(profil_id: str) -> Profil | None:
    assurer_schema()
    ligne = fetch_one(_Ligne, f"SELECT {_COLONNES} FROM chat_profils WHERE id = ?", (profil_id,))
    return None if ligne is None else _depuis(ligne)


def creer(edition: EditionProfil) -> Profil:
    assurer_schema()
    profil = Profil(id=str(uuid.uuid4()), **edition.model_dump())
    execute(_INSERTION, _valeurs(profil))
    logger.info("Profil créé : {} ({})", profil.nom, profil.id)
    return profil


def modifier(profil_id: str, edition: EditionProfil) -> Profil | None:
    assurer_schema()
    profil = Profil(id=profil_id, **edition.model_dump())
    _, nom, style, outils, parametres, mode_projet, hybride, _, instant = _valeurs(profil)
    lignes = execute("UPDATE chat_profils SET nom = ?, style = ?, outils = ?, parametres = ?, mode_projet = ?, "
                     "hybride = ?, maj_le = ? WHERE id = ?",
                     (nom, style, outils, parametres, mode_projet, hybride, instant, profil_id))
    if not lignes:
        return None
    logger.info("Profil modifié : {} ({})", profil.nom, profil_id)
    return profil


def supprimer(profil_id: str) -> bool:
    assurer_schema()
    supprime = execute("DELETE FROM chat_profils WHERE id = ?", (profil_id,)) > 0
    if supprime:
        logger.info("Profil supprimé : {}", profil_id)
    return supprime


def appliquer(reglages: ReglagesConversation) -> ReglagesConversation:
    """Réglages effectifs : style, outils et réglages du modèle viennent du profil lié, s'il existe encore."""
    if reglages.profil_id is None:
        return reglages
    profil = lire(reglages.profil_id)
    if profil is None:
        return reglages
    return reglages.model_copy(update={"prompt_systeme": profil.style, "outils_actifs": profil.outils,
                                       "parametres": profil.parametres})


def outils_de_generation(reglages: ReglagesConversation) -> list[str] | None:
    """Outils déclarés au modèle : ceux du profil, ou TOUS si un projet est lié.

    Le harnais du mode projet exige du travail fait sur le disque ; un profil sans outils de fichier
    (« Conversation ») laissait le modèle bricoler l'écriture par `executer_python` (constaté le 2026-11-25,
    Qwen 3.8, projet lié à une conversation au profil Conversation). Calculé à la génération seulement :
    les réglages enregistrés gardent le choix de l'utilisateur.
    """
    return None if reglages.projet else reglages.outils_actifs


def lier(reglages: ReglagesConversation, profil: Profil | None) -> ReglagesConversation:
    """Réglages d'une conversation à qui l'on choisit ce profil (`None` = la détacher en gardant ses valeurs).

    Le choix pose aussi les valeurs de départ : Haiku, et le retrait du projet pour un profil sans mode projet.
    """
    if profil is None:
        return reglages.model_copy(update={"profil_id": None})
    depart = {"profil_id": profil.id, "prompt_systeme": profil.style, "outils_actifs": profil.outils,
              "parametres": profil.parametres, "hybride": profil.hybride}
    if not profil.mode_projet:
        depart["projet"] = None
    return reglages.model_copy(update=depart)
