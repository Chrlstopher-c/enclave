"""Une seule langue pour les outils (story 1.2) : noms, valeurs d'énumération et sorties en anglais.

Les messages destinés à Chris (interface) restent en français ; tout ce qui repart au modèle ne doit
contenir aucune valeur française. Le test parcourt les schémas publics et les sorties réelles.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

from backend.chat.modeles import ResumeConversation
from backend.outils import registre
from backend.outils.contrat import ContexteExecution, EchecOutil
from backend.outils.fichiers_bac import OUTIL_LIRE, OUTIL_MODIFIER
from backend.outils.garde_fous import CommandeRefusee, verifier_commande
from backend.outils.noms_publics import publier_outils
from backend.outils.suivre_taches import EtatTache, OUTIL as OUTIL_TACHES

MARQUEURS_FRANCAIS = re.compile(
    r"\b(fichiers?|octets?|lignes?|n'existe|refus|sortie|durée|bloqués?|tronqué|abandonne|dans le|"
    r"Relire|fait|Échec|Écrit|Modifié|Outils disponibles|Serveurs déclarés|Code de retour)\b"
    r"|en_cours|a_faire"
)
ACCENTS = re.compile(r"[éèêàçùôîëï«»]")


def _francais(texte: str) -> list[str]:
    return MARQUEURS_FRANCAIS.findall(texte) + ACCENTS.findall(texte)


@pytest.fixture
def contexte(conversation: ResumeConversation, racine_bac: Path) -> ContexteExecution:
    return ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)


def _executer(nom: str, arguments: dict, contexte: ContexteExecution) -> str:
    return asyncio.run(registre.executer(nom, arguments, contexte)).texte


def test_etats_des_taches_en_anglais() -> None:
    assert {e.value for e in EtatTache} == {"todo", "in_progress", "done", "blocked", "abandoned"}


def test_schemas_publics_sans_mot_francais() -> None:
    publies = publier_outils([outil.description.vers_format_moteur() for outil in registre.disponibles()]) or []
    brut = json.dumps(publies, ensure_ascii=False)
    assert _francais(brut) == [], "un schéma public contient du français"


def test_sorties_des_outils_sans_mot_francais(contexte: ContexteExecution) -> None:
    rendus = [
        _executer("suivre_taches", {"taches": [{"titre": "API", "etat": "in_progress"}]}, contexte),
        _executer("ecrire_fichiers", {"fichiers": "pas d'en-tete"}, contexte),
        _executer("inconnu_du_tout", {}, contexte),
    ]
    echecs = [
        _echec(OUTIL_LIRE, {"chemin": "absent.py"}, contexte),
        _echec(OUTIL_MODIFIER, {"chemin": "absent.py", "ancien": "x", "nouveau": "y"}, contexte),
        _echec(OUTIL_TACHES, {"taches": [{"titre": "A", "etat": "bloque"}]}, contexte),
    ]
    for texte in [*rendus, *echecs]:
        assert _francais(texte) == [], f"sortie française : {texte!r}"


def test_refus_de_garde_fous_en_anglais_et_actionnable() -> None:
    with pytest.raises(CommandeRefusee) as info:
        verifier_commande("rm -rf /", "/workspace/x")
    message = str(info.value)
    assert _francais(message) == []
    assert "Refused" in message and "instead" in message


def _echec(outil, arguments: dict, contexte: ContexteExecution) -> str:
    try:
        return asyncio.run(outil.executer(arguments, contexte))
    except EchecOutil as exc:
        return str(exc)
