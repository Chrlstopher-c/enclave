"""Le préfixe envoyé au tour N+1 reprend celui que le modèle a en cache à la fin du tour N.

Sans cela, llama.cpp relit toute la fin de conversation à chaque nouveau message de l'utilisateur.
"""

import asyncio
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from backend.inference import appels, boucle, entree
from backend.inference.engines_adapters.contrat import MessageChat, MorceauGeneration, OptionsGeneration
from backend.inference.entree import messages_depuis
from backend.inference.forme_messages import un_seul_systeme
from backend.inference.harnais_outils import reflexion_passee_du_modele
from backend.inference.hygiene_historique import pour_le_modele
from backend.inference.memoire_travail import deplier
from backend.inference.tests.outillage import brancher_superviseur
from backend.outils.contrat import ContexteExecution
from backend.outils.noms_publics import publier_messages

QWEN4 = "Qwen4-35B-A3B-Uncensored-Heretic-v3"
AUTRE = "Ornith-35B-A3B"
HISTORIQUE = [
    SimpleNamespace(role="user", contenu="Bonjour"),
    SimpleNamespace(role="assistant", contenu="<think>\nSalut.\n</think>\nBonjour, je suis là."),
]
REPONSE = "<think>\nJe réponds.\n</think>\nTrès bien."


def _normalise(messages: list[MessageChat]) -> list[tuple[str, object]]:
    return [(message.role, message.content) for message in messages]


def test_qwen4_le_tour_suivant_reprend_le_prefixe_en_cache() -> None:
    question = SimpleNamespace(role="user", contenu="Et toi ?")
    envoi = messages_depuis([*HISTORIQUE, question], QWEN4)
    cache = [*envoi, MessageChat(role="assistant", content=pour_le_modele(REPONSE))]
    suite = messages_depuis([*HISTORIQUE, question, SimpleNamespace(role="assistant", contenu=REPONSE),
                             SimpleNamespace(role="user", contenu="Et la suite ?")], QWEN4)
    assert _normalise(suite[:len(cache)]) == _normalise(cache)


def test_qwen4_garde_la_reflexion_passee_et_les_autres_non() -> None:
    liste = [MessageChat(role="assistant", content=REPONSE)]
    assert reflexion_passee_du_modele(liste, QWEN4) is liste
    retires = reflexion_passee_du_modele(liste, AUTRE)
    assert retires[0].content == "Très bien."


def test_autre_modele_ne_recoit_aucune_reflexion_passee() -> None:
    suite = messages_depuis([*HISTORIQUE, SimpleNamespace(role="assistant", contenu=REPONSE),
                             SimpleNamespace(role="user", contenu="Et la suite ?")], AUTRE)
    assert not any("<think>" in str(message.content) for message in suite)


def test_chaque_bloc_de_reflexion_garde_sa_balise() -> None:
    texte = ("<think>\nPlan.\n</think>\nJe lis.<etape-fin/><outil><entree>lire_fichier(chemin : a.py)</entree>"
             "<sortie>def f():\n    return 1</sortie></outil><etape-fin/><think>\nSuite.\n</think>\nFait.")
    assert deplier(texte)[-1].contenu == "<think>\nSuite.\n</think>\nFait."


# --- Tour réel joué dans la boucle (moteur scripté, aucune génération) : le préfixe stocké ---

CONVERSATION = "conv-prefixe"
OUTIL = {"type": "function", "function": {"name": "lire_fichier", "parameters": {"type": "object"}}}
APPEL_LIRE = '<tool_call>{"name": "lire_fichier", "arguments": {"chemin": "app.py"}}</tool_call>'
REPONSE_FINALE = ("<think>\nJe corrige f.\n</think>\nCorrigé : la fonction f renvoie désormais 2, "
                  "comme demandé, et le fichier est à jour.")
SCENARIO = ["Je lis le fichier." + APPEL_LIRE, REPONSE_FINALE]


class SuperviseurScenario:
    """Rend, tour après tour, les textes du scénario, et garde ce que le moteur a reçu à chaque appel."""

    def __init__(self, textes: list[str]) -> None:
        self.textes = textes
        self.recus: list[list[MessageChat]] = []

    def statut(self) -> Any:
        return SimpleNamespace(modele=QWEN4)

    async def compter_contexte(self, socle: str, messages: Sequence[MessageChat]) -> Any:
        return SimpleNamespace(mesurable=False, tokens_mesures=None, tokens_libres=None, contexte_total=None)

    def generer(self, messages: Sequence[MessageChat], options: OptionsGeneration,
                outils: Sequence[dict[str, Any]] | None = None) -> AsyncIterator[MorceauGeneration]:
        self.recus.append([message.model_copy(deep=True) for message in messages])
        return self._flux(self.textes[len(self.recus) - 1])

    async def _flux(self, texte: str) -> AsyncIterator[MorceauGeneration]:
        yield MorceauGeneration(type="token", contenu=texte)


def _jouer_tour(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[SuperviseurScenario, list[dict[str, Any]]]:
    """Un tour complet : appel d'outil, puis réponse finale. Rend le scénario et les messages du tour."""
    scenario = SuperviseurScenario(SCENARIO)
    brancher_superviseur(monkeypatch, scenario)
    monkeypatch.setattr(entree, "superviseur", scenario)
    monkeypatch.setattr(appels, "executer_un", _executer_factice)
    contexte = ContexteExecution(conversation_id=CONVERSATION, racine_bac=tmp_path)
    historique = [MessageChat(role="user", content="Lis app.py et corrige f.")]
    etapes: list[dict[str, Any]] = []

    async def lire() -> None:
        async for etape in boucle.boucle_outils(historique, OptionsGeneration(), [OUTIL], contexte):
            etapes.append(etape)

    asyncio.run(lire())
    return scenario, [etape["modele_tour"] for etape in etapes if "modele_tour" in etape][-1]


async def _executer_factice(nom: str, arguments: Any, contexte: ContexteExecution) -> tuple[str, bool]:
    return "def f():\n    return 1", True


def _normalise_envoi(messages: list[MessageChat]) -> list[tuple[object, ...]]:
    """Forme comparable de ce qui part au moteur : rôle, contenu, appels et identifiants d'appel."""
    return [(m.role, m.content, m.tool_calls, m.tool_call_id) for m in un_seul_systeme(publier_messages(messages))]


def test_qwen4_premier_appel_du_tour_suivant_commence_par_le_dernier_appel_et_sa_reponse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    scenario, precedent = _jouer_tour(monkeypatch, tmp_path)
    cache = [*scenario.recus[-1], MessageChat(role="assistant", content=REPONSE_FINALE)]
    suite = messages_depuis([SimpleNamespace(role="user", contenu="Et la suite ?")], QWEN4, precedent)
    assert _normalise_envoi(suite)[:len(cache)] == _normalise_envoi(cache)
