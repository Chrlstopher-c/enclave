"""La liste de conversations expose le projet et le profil lus dans `chat_reglages`."""

from __future__ import annotations

from backend.chat import depot
from backend.chat.modeles import ResumeConversation


def _listee(conversation_id: str) -> ResumeConversation:
    """Retrouve la conversation dans la liste active, comme le fait la route GET /conversations."""
    return next(c for c in depot.lister_conversations() if c.id == conversation_id)


def test_conversation_fraiche_sans_projet_ni_profil(conversation: ResumeConversation) -> None:
    listee = _listee(conversation.id)

    assert listee.projet is None
    assert listee.profil_id is None


def test_projet_et_profil_remontent_dans_la_liste(conversation: ResumeConversation) -> None:
    reglages = depot.lire_reglages(conversation.id).model_copy(update={"projet": "mon-app", "profil_id": "coding"})
    depot.ecrire_reglages(conversation.id, reglages)

    listee = _listee(conversation.id)

    assert listee.projet == "mon-app"
    assert listee.profil_id == "coding"
