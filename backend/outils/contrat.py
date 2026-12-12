"""Contrat d'un outil — ce que le modèle voit, et ce que le harnais exécute.

Le format est celui d'OpenAI (`type: function`), parce que c'est celui que les gabarits de nos
modèles attendent : les templates Jinja des GGUF chargés ici itèrent sur `tools` en lisant
`function.name`, `function.description` et `function.parameters`. Vérifié le 2026-08-14 sur les six
modèles présents — tous portent `tools` et `tool_call` dans leur gabarit.

Un outil est une fonction pure du point de vue du harnais : il reçoit des arguments validés, il
rend un texte destiné à repartir dans le contexte du modèle. Il ne décide jamais de la suite de la
conversation, et il ne parle jamais à l'utilisateur directement.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# Le résultat d'un outil repart dans le contexte : sans borne, une page web de 200 Ko ferait sauter
# la fenêtre du modèle et supprimerait l'historique de la conversation. Tronquer est visible et
# réparable ; déborder ne l'est pas.
LONGUEUR_RESULTAT_MAX = 8_000

# Part du début conservée quand un texte dépasse sa limite ; le reste de la limite va à la fin. Les erreurs
# et les conclusions sont en fin de sortie, les en-têtes en début : on garde les deux.
PART_DEBUT = 0.4


def tronque_debut_fin(texte: str, limite: int) -> str:
    """40 % du début et 60 % de la fin de `texte`, le milieu remplacé par un marqueur. Sans effet s'il tient.

    Le marqueur dit combien de caractères ont été omis, pour que le modèle sache ce qui manque et puisse
    relire la sortie complète (son chemin est donné par l'appelant).
    """
    if len(texte) <= limite:
        return texte
    debut = int(limite * PART_DEBUT)
    fin = limite - debut
    omis = len(texte) - debut - fin
    return f"{texte[:debut]}\n[… {omis} chars omitted …]\n{texte[len(texte) - fin:]}"


class DescriptionOutil(BaseModel):
    """Déclaration d'un outil au format attendu par les gabarits de conversation."""

    nom: str = Field(min_length=1)
    description: str = Field(min_length=1)
    # Schéma JSON des arguments. Rendu tel quel au modèle : c'est lui qui contraint ce qu'il émet.
    parametres: dict[str, Any]
    # Synonymes acceptés pour un argument : `alias_reçu -> nom_canonique`. Voir `normaliser`.
    alias: dict[str, str] = Field(default_factory=dict)

    def vers_format_moteur(self) -> dict[str, Any]:
        """Forme exacte attendue dans `tools=` par `create_chat_completion`.

        Les alias ne sont PAS déclarés au modèle : le schéma doit rester une consigne unique, sinon
        on lui apprend qu'il existe plusieurs façons d'écrire la même chose. Ils ne servent qu'à
        rattraper ce qu'il émet malgré la consigne.
        """
        return {
            "type": "function",
            "function": {
                "name": self.nom,
                "description": self.description,
                "parameters": self.parametres,
            },
        }

    def normaliser(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Ramène les synonymes d'arguments à leur nom canonique, sans jamais écraser ce dernier.

        Constaté en conditions réelles le 2026-08-16, et c'est le gaspillage le plus cher relevé
        dans ce transcript : le modèle a émis `ecrire_fichier` avec le contenu ENTIER du fichier
        (12 173 caractères de HTML, corrects) et un argument `nom` au lieu de `chemin`. Le harnais a
        répondu « Aucun chemin fourni » et jeté le travail. Le modèle a alors réémis l'appel — vide
        cette fois — trois tours de suite.

        Refuser un appel pour un synonyme est un choix du harnais, pas une contrainte : l'intention
        est parfaitement lisible, il y a exactement un argument manquant et exactement un argument
        inconnu. Un alias déclaré est une correspondance EXPLICITE et testée, pas une devinette sur
        les arguments inattendus — un appariement automatique aurait pu placer un contenu dans un
        chemin.

        Le nom canonique déjà présent gagne toujours : si le modèle envoie `chemin` ET `nom`, c'est
        `chemin` qui compte, et l'alias est ignoré plutôt que de remplacer une valeur explicite.
        """
        if not self.alias:
            return arguments
        normalises = dict(arguments)
        for recu, canonique in self.alias.items():
            if recu not in normalises:
                continue
            valeur = normalises.pop(recu)
            # L'alias est toujours consommé, même quand le canonique est déjà là : le laisser
            # traînerait un doublon dans les arguments passés à l'outil, avec deux valeurs
            # concurrentes pour la même chose.
            if canonique not in normalises:
                normalises[canonique] = valeur
        return normalises


class ContexteExecution(BaseModel):
    """Identité de la conversation qui exécute l'outil, et racine du bac qui lui est propre.

    Immuable à dessein (plan d'exécution, section 2.5) : un outil confiné écrit dans le bac de SA
    conversation, jamais dans celui d'une autre. Porter un objet plutôt que l'identifiant nu évite
    à chaque outil de reconstruire le chemin du bac — une politique de nommage dupliquée à deux
    endroits finit toujours par diverger, et la première divergence écrit hors du bon bac.

    Construit une seule fois par tour, dans `MoteurChat._flux` (`backend/inference/__init__.py`) :
    ce n'est ni une variable globale, ni un contexte implicite, ni un attribut posé sur le module du
    registre. Le fait qu'une seule génération tourne à la fois aujourd'hui est une propriété du
    moteur, pas une garantie d'architecture — ce contexte ne s'appuie jamais dessus.
    """

    model_config = ConfigDict(frozen=True)

    conversation_id: str
    racine_bac: Path
    # Nom du projet confié à la conversation, `None` hors mode projet. En mode projet, `racine_bac`
    # pointe sur le dossier du projet, et les fichiers écrits ne sont PAS rattachés à la conversation :
    # une app de cinquante fichiers ne doit pas produire cinquante cartes.
    projet: str | None = None
    # Mode hybride choisi pour la conversation (projet seulement) : `mode_hybride` verrouille alors l'écriture.
    hybride: bool = False
    # Session locale confinée (Noctis) : `garde_fous` refuse les sorties réseau avant exécution.
    confinee: bool = False
    # Images produites par l'appel en cours (rendu, fichier montré, bac) : la boucle les rend au modèle, en
    # entrée visuelle, juste après le résultat texte. Liste mutable à dessein, vidée après chaque appel.
    images_produites: list[Path] = Field(default_factory=list)


class EchecOutil(Exception):
    """Échec attendu d'un outil, dont le message part TEL QUEL au modèle.

    Un outil signalait jusqu'ici son échec en rendant un texte commençant par « Échec : », et
    `ResultatOutil.succes` valait donc `True` même quand rien n'avait abouti. Personne ne s'en
    servait, jusqu'à ce que le harnais ait besoin de savoir si un tour avait produit quoi que ce
    soit — pour éviter d'annoncer un fichier inexistant (2026-08-16). Deviner l'échec en relisant
    le préfixe du texte aurait marché jusqu'au premier message reformulé ou traduit.

    Ce n'est pas une erreur de programme : c'est un résultat, et il est rendu au modèle sans
    enrobage. `registre.executer` l'attrape avant le filet à `Exception`, qui reste réservé aux
    pannes imprévues.
    """


class ResultatOutil(BaseModel):
    """Ce qui repart au modèle après l'exécution.

    Un échec est un résultat comme un autre : le modèle doit l'apprendre pour pouvoir corriger son
    tir ou l'annoncer à l'utilisateur. Masquer l'erreur produirait une invention à la place.
    """

    nom: str
    succes: bool
    texte: str
    # Conservé pour l'affichage : l'interface montre ce que le modèle a réellement demandé.
    arguments: dict[str, Any] = Field(default_factory=dict)

    def tronque(self) -> ResultatOutil:
        """Version bornée sans écriture sur disque. Le registre passe par `sorties` pour garder le texte complet."""
        if len(self.texte) <= LONGUEUR_RESULTAT_MAX:
            return self
        return self.model_copy(update={"texte": tronque_debut_fin(self.texte, LONGUEUR_RESULTAT_MAX)})


# Un outil s'exécute de façon asynchrone : le seul outil du MVP fait un appel réseau, et bloquer la
# boucle pendant une recherche gèlerait toutes les autres requêtes de l'application.
# Le second paramètre porte l'identité de la conversation : un outil qui touche le disque (lot L2)
# en a besoin pour écrire dans le bon bac. Un outil qui n'en a pas l'usage l'ignore simplement.
Execution = Callable[[dict[str, Any], ContexteExecution], Awaitable[str]]


class Outil(BaseModel):
    """Un outil disponible : sa déclaration et son exécution."""

    model_config = {"arbitrary_types_allowed": True}

    description: DescriptionOutil
    executer: Execution

    @property
    def nom(self) -> str:
        return self.description.nom
