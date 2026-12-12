"""Le préfixe envoyé au tour N+1 reprend celui que le modèle a en cache à la fin du tour N.

Sans cela, llama.cpp relit toute la fin de conversation à chaque nouveau message de l'utilisateur.
"""

from types import SimpleNamespace

from backend.inference.engines_adapters.contrat import MessageChat
from backend.inference.entree import messages_depuis
from backend.inference.harnais_outils import reflexion_passee_du_modele
from backend.inference.hygiene_historique import pour_le_modele
from backend.inference.memoire_travail import deplier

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
