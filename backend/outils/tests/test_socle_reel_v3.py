"""Prompt-socle v3 (E2.1) : planifier, avancer seul, prouver, demander par ask_user ; budget ; préfixe stable."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from backend.outils import descriptions as descriptions_registre
from backend.outils.descriptions_reel import DESCRIPTIONS, appliquer
from backend.outils.noms_publics import PUBLIC, publier_outils
from backend.outils.socle_reel import FRONTIERE, construire_reel, decouper

_OUTILS_REELS = (*DESCRIPTIONS, "chercher_outil", "suivre_taches", "recuperer_page", "mcp_appeler")
_TOUS = (*_OUTILS_REELS, "ask_user")
BUDGET_JETONS = 7800
# Mesure GET /chat/socle/contexte (tokenizer Qwen, 2026-12-15) du texte de 81186c3 : 8 468 jetons, dont 2 228
# pour le bloc « Maison de l'agent » (skills de la machine, hors de ce test). Ce texte pèse 16 670 caractères.
MAISON_JETONS = 2228
CARACTERES_AVANT = 16670
_CARACTERES_PAR_JETON = CARACTERES_AVANT / (8468 - MAISON_JETONS)


def _definitions() -> list[dict[str, Any]]:
    retenues = [o.vers_format_moteur() for o in appliquer(descriptions_registre()) if o.nom in _OUTILS_REELS]
    return publier_outils(retenues) or []


def _bloc(prompt: str, nom: str) -> str:
    return next(texte for titre, texte in decouper(prompt) if titre == nom)


def test_le_socle_dit_de_planifier_avancer_prouver_et_demander() -> None:
    prompt = construire_reel(_TOUS, "qwen-test")
    for attendu in ("in_progress", "Never stop to ask", "two themes", "ask_user", "2-4 short",
                    "Explore with the tools first", "Before concluding", "Only the tools declared",
                    "Never `find /`", "whole disk"):
        assert attendu in prompt, attendu


def test_le_bloc_qualite_couvre_code_design_et_one_shot() -> None:
    qualite = _bloc(construire_reel(_TOUS, "qwen-test"), "Qualité")
    for attendu in ("500 lines", "35 lines", "two themes", "README", "runnable"):
        assert attendu in qualite, attendu


def test_ask_user_suivre_taches_et_navigateur_cites_seulement_s_ils_sont_declares() -> None:
    retires = ("suivre_taches", "mcp_appeler", "ask_user")
    sans = construire_reel(tuple(n for n in _TOUS if n not in retires), "qwen-test")
    assert "suivre_taches" not in sans and "browser" not in sans and "ask_user" not in sans
    avec = construire_reel(_TOUS, "qwen-test")
    assert "suivre_taches" in avec and "mcp_appeler" in avec and "ask_user" in avec


def test_le_socle_a_vide_tient_sous_le_budget_de_8_k_jetons() -> None:
    prompt = construire_reel(_TOUS, "qwen-test")
    definitions = json.dumps(_definitions(), ensure_ascii=False)
    assert len(_definitions()) == len(_OUTILS_REELS)
    assert (len(prompt) + len(definitions)) / _CARACTERES_PAR_JETON + MAISON_JETONS <= BUDGET_JETONS


def test_le_prefixe_avant_la_frontiere_ne_change_pas_d_un_tour_a_l_autre() -> None:
    premier = construire_reel(_TOUS, "qwen-test", dossier="/tmp/a", aujourdhui=date(2026, 12, 15))
    second = construire_reel(_TOUS, "qwen-test", dossier="/tmp/b", aujourdhui=date(2026, 12, 16))
    assert premier.split(FRONTIERE)[0] == second.split(FRONTIERE)[0]


def test_chaque_outil_delegue_a_un_exemple_d_appel_public_et_valide() -> None:
    definitions = {d["function"]["name"]: d["function"]["parameters"] for d in _definitions()}
    for nom, texte in DESCRIPTIONS.items():
        public = PUBLIC[nom]
        exemple = re.search(r"Example: (\w+) (\{.*\})$", texte)
        assert exemple is not None, nom
        assert exemple.group(1) == public, nom
        arguments = json.loads(exemple.group(2))
        schema = definitions[public]
        assert set(arguments) <= set(schema["properties"]), nom
        assert set(schema.get("required", [])) <= set(arguments), nom


def test_la_prudence_pose_ask_user_et_jamais_la_question_libre_avec_ask_user_declare() -> None:
    prompt = construire_reel(_TOUS, "qwen-test")
    prudence = _bloc(prompt, "Prudence")
    assert "Ask first" not in prompt and "in one short question, before" not in prompt
    assert "`ask_user`" in prudence and "2-4" in prudence and "in text" not in prudence
    assert "one short question" not in prudence


def test_la_prudence_sans_ask_user_demande_une_question_courte_en_texte() -> None:
    sans = tuple(n for n in _TOUS if n != "ask_user")
    prudence = _bloc(construire_reel(sans, "qwen-test"), "Prudence")
    assert "ask_user" not in prudence and "in text" in prudence and "one short question" in prudence
