"""Le préfixe stocké du tour précédent n'est repris que s'il vaut pour le tour suivant ; sinon, reconstruction."""

from __future__ import annotations

from backend.chat import depot, generation, prefixe_modele
from backend.chat.adaptation_inference import normaliser_element
from backend.chat.modeles import ResumeConversation
from backend.chat.port_inference import ModeleTour

ENTETE = "Tu es un assistant."
TOUR = [
    {"role": "system", "content": ENTETE},
    {"role": "user", "content": "Bonjour"},
    {"role": "assistant", "content": "<think>\nSalut.\n</think>\nBonjour."},
]


def _conversation_a_trois_messages(conversation: ResumeConversation) -> str:
    """Racine u1 → assistant a1 → utilisateur u2 : u2 est le message à envoyer au moteur."""
    depot.ajouter_message(conversation.id, role="user", contenu="Bonjour", identifiant="u1", parent_id=None)
    depot.ajouter_message(conversation.id, role="assistant", contenu="Bonjour.", identifiant="a1", parent_id="u1")
    depot.ajouter_message(conversation.id, role="user", contenu="Et la suite ?", identifiant="u2", parent_id="a1")
    return conversation.id


def test_le_tour_precedent_stocke_est_repris_et_seule_la_suite_reconstruite(conversation: ResumeConversation) -> None:
    conversation_id = _conversation_a_trois_messages(conversation)
    prefixe_modele.enregistrer(conversation_id, "a1", TOUR)
    historique = depot.chemin_jusqua(conversation_id, "u2")
    precedent, suite = prefixe_modele.prefixe_stocke(conversation_id, historique, ENTETE)
    assert precedent == TOUR
    assert [message.id for message in suite] == ["u2"]


def test_sans_ligne_stockee_la_reconstruction_reprend_comme_avant(conversation: ResumeConversation) -> None:
    conversation_id = _conversation_a_trois_messages(conversation)
    historique = depot.chemin_jusqua(conversation_id, "u2")
    assert prefixe_modele.prefixe_stocke(conversation_id, historique, ENTETE) == (None, historique)


def test_un_systeme_different_ou_une_branche_tronquee_ne_reprennent_pas_le_prefixe(
    conversation: ResumeConversation,
) -> None:
    conversation_id = _conversation_a_trois_messages(conversation)
    prefixe_modele.enregistrer(conversation_id, "a1", TOUR)
    historique = depot.chemin_jusqua(conversation_id, "u2")
    assert prefixe_modele.prefixe_stocke(conversation_id, historique, "Autre système.")[0] is None
    tronque = historique[1:]
    assert prefixe_modele.prefixe_stocke(conversation_id, tronque, ENTETE) == (None, tronque)


def test_la_requete_ne_porte_que_la_suite_quand_le_prefixe_vaut(conversation: ResumeConversation) -> None:
    conversation_id = _conversation_a_trois_messages(conversation)
    reglages = depot.lire_reglages(conversation_id)
    entete = generation._socle_outils(reglages)
    prefixe_modele.enregistrer(conversation_id, "a1", [{"role": "system", "content": entete}, *TOUR[1:]])
    contexte = generation._construire_contexte(conversation_id, reglages, "u2")
    assert contexte.precedent is not None
    assert [message.contenu for message in contexte.messages] == ["Et la suite ?"]


def test_une_reponse_normalisee_porte_ses_messages_sans_les_interpreter() -> None:
    assert normaliser_element({"modele_tour": TOUR}) == ModeleTour(messages=TOUR)
