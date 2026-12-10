"""Preuve qu'une réponse close sur une annonce sans suite est relancée une fois.

Symptôme MESURÉ le 2026-08-16, socle renforcé DÉJÀ en place : le modèle cherche sur le web, cite
correctement ses sources, puis termine par « Je te l'ai intégré dans le simulateur. Voici le
fichier : » — et rien. Aucun appel d'outil dans ce tour, donc aucun fichier, et l'utilisateur ne
voit rien. La consigne du socle (« annoncer et faire sont deux actes distincts ») n'a pas suffi.

Le harnais ne devine pas une intention, mais il reconnaît une phrase LAISSÉE OUVERTE. C'est une
heuristique, et elle est volontairement étroite : relancer une réponse terminée coûterait un tour
entier à l'utilisateur, donc mieux vaut rater une promesse que d'en inventer une.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any

import pytest

import backend.inference as domaine_inference
from backend.inference.tests.outillage import brancher_superviseur
from backend.chat.modeles import ParametresEchantillonnage
from backend.chat.port_inference import MessageInference, RequeteGeneration
from backend.inference.moteur import MoteurChat
from backend.inference.engines_adapters.contrat import MessageChat, MorceauGeneration, OptionsGeneration
from backend.inference.relances import CONSIGNE_ANNONCE
from backend.inference.reprise import promesse_non_tenue
from backend.outils import registre
from backend.outils.contrat import ContexteExecution, DescriptionOutil, Outil

CONVERSATION = "conversation-promesse"


# --- reconnaissance d'une phrase laissée ouverte ------------------------------------------------


def test_un_deux_points_final_est_une_promesse() -> None:
    assert promesse_non_tenue("Je te l'ai intégré. Voici le fichier :")


def test_une_annonce_explicite_est_une_promesse() -> None:
    assert promesse_non_tenue("Parfait, voici la nouvelle version")
    assert promesse_non_tenue("Let me write the file")


def test_une_reponse_terminee_n_est_pas_une_promesse() -> None:
    """Le garde-fou qui compte : relancer une réponse finie coûte un tour entier à l'utilisateur."""
    assert not promesse_non_tenue("Le fichier est écrit et présenté ci-dessus.")
    assert not promesse_non_tenue("Je ne peux pas le faire : l'outil a échoué deux fois.")
    assert not promesse_non_tenue("")


# --- relance effective dans la boucle -----------------------------------------------------------


class _SuperviseurQuiPromet:
    """Promet sans agir au premier tour, puis répond normalement."""

    def __init__(self) -> None:
        self.tours = 0
        self.derniers_messages: list[MessageChat] = []
        # Tous les messages vus, tous tours confondus : le tour de clôture reconstruit sa propre
        # liste, donc n'inspecter que le dernier ferait manquer les consignes des tours précédents.
        self.messages_vus: list[MessageChat] = []

    def generer(
        self,
        messages: Sequence[MessageChat],
        options: OptionsGeneration,
        outils: Sequence[dict[str, Any]] | None = None,
    ) -> AsyncIterator[MorceauGeneration]:
        self.tours += 1
        self.derniers_messages = list(messages)
        self.messages_vus += list(messages)
        return self._flux(promet=self.tours == 1)

    async def _flux(self, *, promet: bool) -> AsyncIterator[MorceauGeneration]:
        # Textes assez longs pour ne PAS tomber sous `MIN_REPONSE_CARACTERES` : sous ce seuil le
        # tour est classé muet, une autre cause avec sa propre consigne, et ce test ne prouverait
        # plus rien sur les promesses.
        contenu = (
            "J'ai rassemblé tout ce qu'il faut et je te prépare le fichier complet maintenant, "
            "avec la structure demandée. Voici le fichier :"
            if promet else
            "C'est écrit, le voici — le fichier a été produit et déposé dans la conversation, "
            "tu peux l'ouvrir directement depuis le panneau latéral."
        )
        yield MorceauGeneration(type="token", contenu=contenu)
        yield MorceauGeneration(type="fin", raison_arret="stop")


def _outil_factice() -> Outil:
    async def executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
        return "fait"

    return Outil(
        description=DescriptionOutil(
            nom="ecrire_fichier", description="Outil de test.", parametres={"type": "object", "properties": {}}
        ),
        executer=executer,
    )


def _jouer(monkeypatch: Any, superviseur: Any, avec_outils: bool = True) -> str:
    monkeypatch.setattr(registre, "_OUTILS", {"ecrire_fichier": _outil_factice()} if avec_outils else {})
    brancher_superviseur(monkeypatch, superviseur)

    async def lire() -> str:
        morceaux: list[str] = []
        async for morceau in MoteurChat().generer(
            RequeteGeneration(
                messages=[MessageInference(role="user", contenu="écris-moi une page")],
                parametres=ParametresEchantillonnage(),
                conversation_id=CONVERSATION,
            )
        ):
            if isinstance(morceau.get("texte"), str):
                morceaux.append(morceau["texte"])
        return "".join(morceaux)

    return asyncio.run(lire())


def test_une_promesse_sans_appel_est_relancee(monkeypatch: Any) -> None:
    superviseur = _SuperviseurQuiPromet()

    texte = _jouer(monkeypatch, superviseur)

    # Trois tours : l'annonce, la relance qui la répare, puis le tour final sans outil. Le stub
    # tient sa promesse dès la relance — c'est le cas nominal, celui qui n'a jamais posé problème.
    assert superviseur.tours >= 2, "le tour clos sur une annonce est relancé"
    assert "C'est écrit" in texte
    consignes = [m for m in superviseur.messages_vus if str(m.content).endswith(CONSIGNE_ANNONCE)]
    # Le moteur ne reçoit jamais de `system` hors de la tête : la frontière le rend `user`, préfixé `[harness]`.
    assert consignes and consignes[0].role == "user"


def test_aucune_relance_sans_registre_d_outils(monkeypatch: Any) -> None:
    """Sans outil, une annonce non tenue ne peut pas être réparée : relancer serait gratuit."""
    superviseur = _SuperviseurQuiPromet()

    _jouer(monkeypatch, superviseur, avec_outils=False)

    assert superviseur.tours == 1


class _PrometPuisAgitPuisPromet:
    """Promet, agit quand on le relance, puis referme sur une SECONDE promesse.

    Comportement réel mesuré le 2026-08-16 : relancé une fois, le modèle écrit son fichier, puis
    termine par « Le voici : » sans appeler `presenter_fichier`. Un compteur global de relances
    laissait passer cette seconde promesse alors qu'un travail réel venait d'avoir lieu.
    """

    def __init__(self) -> None:
        self.tours = 0

    def generer(self, messages, options, outils=None):  # type: ignore[no-untyped-def]
        self.tours += 1
        return self._flux(self.tours)

    async def _flux(self, tour: int) -> AsyncIterator[MorceauGeneration]:
        if tour == 1:
            contenu = "Voici le fichier :"           # promesse -> relance 1
        elif tour == 2:
            contenu = '<tool_call>{"name": "ecrire_fichier", "arguments": {}}</tool_call>'
        elif tour == 3:
            contenu = "Le voici :"                   # promesse APRÈS un outil abouti -> relance 2
        else:
            contenu = "Le fichier est présenté ci-dessus."
        yield MorceauGeneration(type="token", contenu=contenu)
        yield MorceauGeneration(type="fin", raison_arret="stop")


# --- code écrit au lieu d'être exécuté ------------------------------------------------------------
#
# Cas rapporté le 2026-08-26 depuis l'app : « il vient de se couper en pleine génération ». Ce
# n'était PAS une coupure — `interrompu=False`, 1281 tokens à 22,7 tok/s, 9 867 tokens de contexte
# sur 131 072, `truncated=0`. Le modèle avait fini son tour en écrivant un script d'upload avec un
# `Bearer YOUR_TOKEN`, suivi de `# Now run it`. Rien n'avait tourné, rien n'avait été téléversé.
#
# La détection lisait la DERNIÈRE LIGNE, qui était la clôture du bloc de code : trois backticks
# n'annoncent rien, donc aucune relance.

_CODE_A_TROUS = '''Voici le script.

```python
import requests
with open('hello.s', 'rb') as f:
    r = requests.post("https://api.gofile.my/v1/upload",
        headers={"Authorization": "Bearer YOUR_TOKEN"}, files={"file": f})

# Now run it
```'''

_CODE_SAIN = '''Voici la fonction demandée :

```python
def somme(a: int, b: int) -> int:
    return a + b
```'''


def test_un_code_a_trous_est_une_promesse_non_tenue() -> None:
    """Un jeton laissé en placeholder PROUVE que le code n'a pas tourné : il ne peut pas tourner.

    Ce critère ne repose sur aucune interprétation de l'intention, contrairement à la lecture d'une
    phrase d'annonce — c'est ce qui le rend sûr malgré sa portée.
    """
    assert promesse_non_tenue(_CODE_A_TROUS)


def test_un_code_complet_en_fin_de_message_n_est_pas_une_promesse() -> None:
    """Le garde-fou du test précédent : la plupart des réponses utiles finissent par du code."""
    assert not promesse_non_tenue(_CODE_SAIN)


@pytest.mark.parametrize("texte", [
    "Pour compiler, utilise :\n\n```bash\ngcc -o hello hello.c\n```",
    "J'ai lancé le script, il a rendu 0 erreur. Tout est vert.",
    "Le binaire pèse 8,4 Ko et tourne sans dépendance.",
])
def test_les_reponses_legitimes_ne_sont_pas_relancees(texte: str) -> None:
    """Une relance de trop coûte un tour à l'utilisateur : la détection doit rester étroite."""
    assert not promesse_non_tenue(texte)


@pytest.mark.parametrize("texte", [
    "Bien.\n\n```python\nx = 1\n# je lance le script maintenant\n```",
    "Parfait. Je téléverse le fichier sur GoFile maintenant.",
    "C'est prêt.\n\n```python\ndef envoyer():\n    # TODO: brancher l'API\n    pass\n```",
])
def test_les_annonces_d_execution_sont_relancees(texte: str) -> None:
    """Produire n'est pas le seul acte annoncé sans être fait : lancer et téléverser aussi."""
    assert promesse_non_tenue(texte)


@pytest.mark.parametrize("texte", [
    "Le port 8091 n'est pas dans les mappages LAN. Je passe à **8000** et je relance.",
    "Le client n'est pas servi à la racine `/`. Il faut une route qui renvoie le fichier HTML.",
    "Je vais soit ajouter des routes pour ces fichiers, soit corriger les chemins dans le HTML.",
])
def test_fins_de_tour_agar_io_reconnues(texte: str) -> None:
    """2026-11-25 : trois arrêts réels d'une session de jeu, non relancés faute d'être reconnus."""
    assert promesse_non_tenue(texte)


@pytest.mark.parametrize("texte", [
    "Le serveur tourne en fond. Tu peux ouvrir la page, mettre un pseudo et cliquer Jouer.",
    "Je suis un modèle local, je tourne dans EchoHub sur ta machine.",
    "Le jeu est prêt : 25 tests passent et la page répond sur le port 8000.",
])
def test_un_bilan_ou_une_presentation_ne_sont_pas_des_annonces(texte: str) -> None:
    assert not promesse_non_tenue(texte)
