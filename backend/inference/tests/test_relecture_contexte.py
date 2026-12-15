"""La relecture du prompt se voit : `prompt_progress` de llama-server devient la phase `lecture` (2026-11-11)."""

from __future__ import annotations

import asyncio
import json

from backend.inference.activite import SuiviActivite, progression
from backend.inference.engines_adapters.adaptateur_llama_server import _decoder_evenement
from backend.inference.engines_adapters.processus_llama_server import ARGUMENTS_POINTS_DE_REPRISE


def test_prompt_progress_est_decode() -> None:
    ligne = "data: " + json.dumps({"choices": [{"delta": {}}],
                                   "prompt_progress": {"total": 20000, "cache": 8000, "processed": 14000}})
    delta = _decoder_evenement(ligne)
    assert delta is not None and delta.lecture == {"total": 20000, "cache": 8000, "processed": 14000}


def test_la_phase_lecture_compte_hors_cache() -> None:
    suivi = SuiviActivite()
    asyncio.run(progression(suivi, {"lecture": {"total": 20000, "cache": 8000, "processed": 14000}}, None))
    etat = suivi.instantane(force=True) or {}
    assert etat["phase"] == "lecture" and etat["lecture"] == {"faits": 6000, "total": 12000}
    assert suivi.jetons == 0
    suivi.texte("Je ")
    assert (suivi.instantane(force=True) or {})["lecture"] is None


def test_un_point_de_reprise_par_tour() -> None:
    assert ARGUMENTS_POINTS_DE_REPRISE[:2] == ("--checkpoint-min-step", "256")


class _Reponse:
    def __init__(self, lignes: list[str]) -> None:
        self._lignes = lignes

    async def aiter_lines(self):  # type: ignore[no-untyped-def]
        for ligne in self._lignes:
            yield ligne


def test_le_think_ouvrant_porte_par_prompt_progress_n_est_pas_perdu() -> None:
    """Le premier événement de contenu porte `<think>` ET `prompt_progress` : le texte doit passer."""
    from backend.inference.engines_adapters.adaptateur_llama_server import _Accumulateur, _lire_flux

    def ligne(delta: dict, **extra: object) -> str:
        return "data: " + json.dumps({"choices": [{"delta": delta}], **extra})

    lignes = [
        ligne({"role": "assistant", "content": None}),
        ligne({"content": "<think>"}, prompt_progress={"total": 205, "cache": 201, "processed": 201}),
        ligne({"content": "Let me read"}),
        ligne({"content": "</think>"}),
        "data: [DONE]",
    ]

    async def lire() -> list:
        return [m async for m, _ in _lire_flux(_Reponse(lignes), _Accumulateur(), 0) if m is not None]

    morceaux = asyncio.run(lire())
    texte = "".join(m.contenu for m in morceaux if m.type == "token")
    assert texte == "<think>Let me read</think>"
    assert any(m.type == "progression" for m in morceaux)
