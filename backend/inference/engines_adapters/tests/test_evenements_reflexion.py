"""Les balises de réflexion de Mistral (`[THINK]`) sont rendues sous la forme lue partout (`<think>`)."""

from __future__ import annotations

import json

from backend.inference.engines_adapters.evenements_llama_server import _decoder_evenement


def _ligne(contenu: str) -> str:
    return "data: " + json.dumps({"choices": [{"delta": {"content": contenu}}]})


def test_balises_mistral_traduites() -> None:
    assert _decoder_evenement(_ligne("[THINK]")).contenu == "<think>"  # type: ignore[union-attr]
    assert _decoder_evenement(_ligne("fin[/THINK]Bonjour")).contenu == "fin</think>Bonjour"  # type: ignore[union-attr]


def test_contenu_ordinaire_intact() -> None:
    assert _decoder_evenement(_ligne("<think>a</think>b")).contenu == "<think>a</think>b"  # type: ignore[union-attr]
