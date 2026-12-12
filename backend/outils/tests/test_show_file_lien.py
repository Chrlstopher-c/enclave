"""`show_file` avec un argument `url` : un lien web présentable, jamais un schéma dangereux."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.chat.modeles import ResumeConversation
from backend.outils import presenter_fichier
from backend.outils.contrat import ContexteExecution, EchecOutil


def test_lien_https_rend_un_json_de_lien(conversation: ResumeConversation, racine_bac: Path) -> None:
    contexte = ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)

    texte = asyncio.run(presenter_fichier.executer({"url": "https://exemple.org/page"}, contexte))

    assert json.loads(texte) == {"url": "https://exemple.org/page", "lien": True}


@pytest.mark.parametrize("lien", ["javascript:alert(1)", "file:///etc/passwd", "https://"])
def test_lien_non_web_est_refuse(conversation: ResumeConversation, racine_bac: Path, lien: str) -> None:
    contexte = ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)

    with pytest.raises(EchecOutil):
        asyncio.run(presenter_fichier.executer({"url": lien}, contexte))
