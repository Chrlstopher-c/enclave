"""Contrat que `chat` attend du domaine `inference` — défini ici, côté consommateur.

C'est le seul point de contact entre les deux domaines. `chat` n'importe aucun interne
d'`inference` : il déclare la forme minimale dont il a besoin (un itérateur asynchrone de
fragments) et la couche d'assemblage y branche l'implémentation réelle via `definir_moteur`.

Deux conséquences voulues :
- `chat` est testable sans GPU ni moteur — un faux moteur de dix lignes suffit ;
- un changement interne d'`inference` ne casse `chat` que s'il casse ce contrat, qui tient en un
  fichier lisible.

Contrat attendu de l'implémentation :

    class MonMoteur:
        def generer(self, requete: RequeteGeneration) -> AsyncIterator[ElementFlux]: ...

`generer` retourne l'itérateur SANS être une coroutine (pas d'`await` pour l'obtenir), et rend des
`FragmentTexte` au fil de la génération, éventuellement suivis d'un `StatistiquesGeneration`.
Fermer l'itérateur (`aclose`) doit interrompre la génération côté moteur : c'est ainsi que `chat`
annule proprement.
"""

from __future__ import annotations


from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field

from backend.core import MoteurIndisponible
from backend.chat.modeles import ParametresEchantillonnage, RoleMessage


class PieceJointe(BaseModel):
    """Référence à un fichier de conversation, telle qu'elle traverse le port `chat` → `inference`.

    Transporte un CHEMIN, jamais des octets ni du base64 (plan d'exécution, section 2.2.2) : ce
    port est traversé à chaque tour de génération, y faire voyager des mégaoctets encodés serait
    payé à chaque tour. L'encodage en data URI n'a lieu qu'au tout dernier moment, dans l'adaptateur
    moteur, juste avant l'appel réel au moteur.
    """

    model_config = ConfigDict(extra="forbid")

    chemin: Path
    type_mime: str
    nom_affiche: str


class MessageInference(BaseModel):
    """Message tel qu'il part au moteur : ni identifiant, ni horodatage, ni statistiques."""

    model_config = ConfigDict(extra="forbid")

    role: RoleMessage
    contenu: str
    pieces: list[PieceJointe] = Field(default_factory=list)


class RequeteGeneration(BaseModel):
    """Tout ce dont le moteur a besoin pour produire un tour, et rien de plus.

    `modele_id` est indicatif : le chargement des modèles appartient à `inference`. `chat` dit sur
    quel modèle la conversation travaille, il ne décide pas comment le charger.

    `conversation_id` est obligatoire : c'est l'identité qui doit atteindre l'exécution d'un outil
    (plan d'exécution, section 2.5). Sans elle, un outil confiné ne saurait dans quel bac écrire.
    """

    model_config = ConfigDict(extra="forbid")

    messages: list[MessageInference] = Field(min_length=1)
    parametres: ParametresEchantillonnage
    modele_id: str | None = None
    conversation_id: str = Field(min_length=1)
    # Sélection d'outils de la conversation (`None` = tous) : sans elle, le moteur déclarait TOUS les
    # outils au modèle quelle que soit la sélection, seul le socle la respectait.
    outils_actifs: list[str] | None = None
    # Projet confié : l'exécution des outils se fait dans son dossier.
    projet: str | None = None
    # Mode hybride de la conversation : verrou d'écriture du modèle local, code confié à Haiku.
    hybride: bool = False
    # Session locale confinée : la garde réseau des outils s'applique à cette génération.
    confinee: bool = False
    # Messages EXACTS du tour précédent (`chat.prefixe_modele`), opaques pour `chat` : `messages` ne porte alors
    # que la suite. `None` = historique reconstruit depuis le texte, comme avant.
    modele_precedent: list[dict[str, Any]] | None = None


class OccupationContexte(BaseModel):
    """Ce que `chat` a besoin de savoir de l'occupation de la fenêtre, côté consommateur.

    Forme minimale — un sous-ensemble de ce que le domaine `inference` mesure : `chat` n'a besoin
    ici que du taux d'occupation, jamais de la décomposition par poste. `mesurable` faux n'est pas
    une erreur : c'est l'absence de tokenizer (aucun modèle prêt, moteur occupé), et les champs
    chiffrés restent alors à `None` — un zéro se lirait comme une fenêtre libre et déciderait à tort
    de compacter, ou de ne pas le faire.
    """

    model_config = ConfigDict(extra="forbid")

    mesurable: bool
    contexte_total: int | None = None
    tokens_mesures: int | None = None
    tokens_libres: int | None = None


class FragmentTexte(BaseModel):
    """Morceau de texte produit par le moteur."""

    model_config = ConfigDict(extra="forbid")

    texte: str


class StatistiquesGeneration(BaseModel):
    """Mesures rapportées par le moteur en fin de génération.

    Les deux champs sont facultatifs : un moteur qui ne compte pas ses tokens laisse `None`, et
    `chat` persiste `None`. Aucune estimation de substitution — c'est le défaut central de la v1.
    """

    model_config = ConfigDict(extra="forbid")

    tokens_generes: int | None = Field(default=None, ge=0)
    tokens_par_seconde: float | None = Field(default=None, ge=0)


class ActiviteGeneration(BaseModel):
    """Instantané de l'activité du moteur pendant la génération : diffusé, jamais persisté.

    Sa forme appartient au domaine `inference` (`activite.py`) ; `chat` la relaie telle quelle à
    l'interface, sans l'interpréter. Le recevoir réarme aussi le délai d'inactivité : un moteur qui
    écrit un long appel d'outil n'est plus pris pour un moteur muet.
    """

    model_config = ConfigDict(extra="forbid")

    activite: dict[str, Any]


class ModeleTour(BaseModel):
    """Messages exacts d'un tour (dernier appel et sa réponse), sérialisés par `inference` et stockés par `chat`.

    Opaques pour `chat` : il les persiste et les rend tels quels au tour suivant, sans les interpréter.
    """

    model_config = ConfigDict(extra="forbid")

    messages: list[dict[str, Any]]


class AppelExterneGeneration(BaseModel):
    """Appel confié à Noctis, tel que `chat` le relaie au flux : la charge de l'événement `appel_externe`.

    Forme appartenant au contrat `controle/contrat/outils-externes.md` ; `chat` ne l'interprète pas.
    """

    model_config = ConfigDict(extra="forbid")

    appel: dict[str, Any]


class ImagesGeneration(BaseModel):
    """Images produites par un outil pendant le tour, en pièces `{nom, mime, base64}` : relayées au flux, jamais persistées.

    Les octets sont ceux de `inference` (images de 3 Mo au plus) ; `chat` ne les interprète pas.
    """

    model_config = ConfigDict(extra="forbid")

    images: list[dict[str, str]]


ElementFlux = (
    FragmentTexte | StatistiquesGeneration | ActiviteGeneration | ModeleTour | AppelExterneGeneration | ImagesGeneration
)


@runtime_checkable
class MoteurGeneration(Protocol):
    """Interface minimale consommée par `chat`."""

    def generer(self, requete: RequeteGeneration) -> AsyncIterator[ElementFlux]:
        """Ouvre un flux de génération. L'itérateur rendu est fermé par `chat` à l'annulation."""
        ...

    async def mesurer_occupation(self, messages: Sequence[MessageInference]) -> OccupationContexte:
        """Occupation de la fenêtre pour CES messages tels qu'ils partiraient au moteur.

        Sert la décision de compaction : `chat` construit ce qui irait au moteur et demande combien
        de tokens il pèse, sans lancer de génération. Une mesure absente (`mesurable=False`) ne
        déclenche rien — c'est la même discipline que partout, une absence ne décide de rien.
        """
        ...

    async def resumer(
        self, a_resumer: str, resume_precedent: str, langue: str, max_tokens: int, consigne: str = "",
        suivi: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> str | None:
        """Résumé cumulatif orienté agent des tours anciens, produit par le modèle chargé.

        `consigne` : instructions de l'utilisateur pour CE résumé (compaction manuelle), prioritaires.
        `suivi` : progression facultative (résumeur utilisé, jetons, débit), affichée pendant la compaction.

        `resume_precedent` est le résumé d'une compaction antérieure, à ENGLOBER et non à oublier.
        Rend `None` si le résumé ne peut pas être produit (aucun modèle prêt, échec moteur) : la
        compaction est alors abandonnée plutôt que de tronquer sans filet.
        """
        ...


# Moteur courant du processus. État partagé assumé et confiné : le flux HTTP est sans état, mais
# le moteur, lui, est unique pour toute l'application (le GPU est une ressource exclusive).
_moteur: MoteurGeneration | None = None


def definir_moteur(moteur: MoteurGeneration) -> None:
    """Branche l'implémentation réelle. Appelé une fois au démarrage, ou par un test."""
    global _moteur
    _moteur = moteur
    logger.info("Moteur de génération branché sur le domaine chat : {}", type(moteur).__name__)


def reinitialiser_moteur() -> None:
    """Débranche le moteur — réservé aux tests, qui ne doivent pas hériter du cas précédent."""
    global _moteur
    _moteur = None


def obtenir_moteur() -> MoteurGeneration:
    """Retourne le moteur branché, ou tente de le résoudre depuis le domaine `inference`."""
    global _moteur
    if _moteur is not None:
        return _moteur

    # Import tardif : `adaptation_inference` dépend des types définis ci-dessus, l'importer en tête
    # de module créerait un cycle.
    from backend.chat.adaptation_inference import resoudre_moteur

    resolu = resoudre_moteur()
    if resolu is None:
        raise MoteurIndisponible(
            "Aucun moteur de génération n'est branché sur le domaine chat.",
            remediation=(
                "Appeler chat.definir_moteur(...) au démarrage, ou exposer creer_moteur_chat() "
                "dans l'interface publique du domaine inference."
            ),
        )
    _moteur = resolu
    return resolu
