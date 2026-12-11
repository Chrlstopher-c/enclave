"""Effort de raisonnement (Qwen 4) : réglé par conversation, transmis à llama-server dans le gabarit.

Aucun serveur n'est lancé : la charge utile est construite par l'adaptateur, puis comparée.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.chat.modeles import MajParametres, ParametresEchantillonnage, fusionner_parametres
from backend.inference.engines_adapters.adaptateur_llama_server import AdaptateurLlamaServer
from backend.inference.engines_adapters.contrat import OptionsGeneration
from backend.inference.entree import options_depuis


def _charge(effort: str | None, sans_reflexion: bool = False) -> dict[str, object]:
    options = OptionsGeneration(effort=effort, sans_reflexion=sans_reflexion)
    return AdaptateurLlamaServer()._charge_utile([], options, None)


def test_effort_transmis_dans_le_gabarit_de_llama_server() -> None:
    assert _charge("xhigh")["chat_template_kwargs"] == {"reasoning_effort": "xhigh"}


def test_sans_effort_le_gabarit_n_est_pas_touche() -> None:
    assert "chat_template_kwargs" not in _charge(None)


def test_effort_et_reflexion_coupee_coexistent() -> None:
    assert _charge("low", sans_reflexion=True)["chat_template_kwargs"] == {
        "reasoning_effort": "low",
        "enable_thinking": False,
    }


def test_valeur_hors_qwen4_refusee() -> None:
    with pytest.raises(ValidationError):
        ParametresEchantillonnage(effort="medium")


def test_reglage_de_conversation_arrive_aux_options_du_moteur() -> None:
    assert options_depuis(ParametresEchantillonnage(effort="off")).effort == "off"


def test_patch_null_remet_le_defaut_et_absence_garde_la_valeur() -> None:
    actuels = ParametresEchantillonnage(effort="low")
    assert fusionner_parametres(actuels, MajParametres(temperature=0.5)).effort == "low"
    assert fusionner_parametres(actuels, MajParametres(effort=None)).effort is None
