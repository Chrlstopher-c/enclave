"""Preuves de l'outil `presenter_fichier` — la fonction que le registre appelle réellement.

`executer()` est appelée directement ici, la même fonction que celle enregistrée dans
`registre._OUTILS` (voir `test_registre_presenter_fichier.py` pour la preuve depuis le registre
lui-même).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.chat.depot import creer_conversation
from backend.chat.modeles import ReglagesConversation, ResumeConversation
from backend.fichiers import deposer_fichier
from backend.outils import presenter_fichier
from backend.outils.contrat import ContexteExecution, EchecOutil


def _refus(arguments: dict, contexte: ContexteExecution) -> str:
    """Message d'un refus attendu : `presenter_fichier` lève `EchecOutil` depuis le 2026-08-16.

    C'est le type qui porte l'échec, plus le préfixe du texte. Le harnais sait ainsi qu'un tour n'a
    rien produit, et cesse de laisser le modèle annoncer une carte qui n'existe pas.
    """
    with pytest.raises(EchecOutil) as capture:
        asyncio.run(presenter_fichier.executer(arguments, contexte))
    return str(capture.value)


def _deposer(conversation_id: str) -> str:
    fichier = deposer_fichier(
        conversation_id,
        nom_fourni="rapport.html",
        type_mime_declare="text/html",
        octets=b"<html><body>ok</body></html>",
        origine="modele",
    )
    return fichier.id


def test_presenter_rend_une_reference_json_du_fichier(conversation: ResumeConversation, racine_bac: Path) -> None:
    fichier_id = _deposer(conversation.id)
    contexte = ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)

    texte = asyncio.run(presenter_fichier.executer({"fichier_id": fichier_id}, contexte))

    donnees = json.loads(texte)
    assert donnees["fichier_id"] == fichier_id
    assert donnees["nom_affiche"] == "rapport.html"
    assert donnees["type_mime"] == "text/html"
    assert donnees["taille_octets"] > 0
    assert donnees["origine"] == "modele"


def test_presenter_refuse_un_identifiant_inconnu(conversation: ResumeConversation, racine_bac: Path) -> None:
    contexte = ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)

    assert "Failed" in _refus({"fichier_id": "inexistant"}, contexte)


def test_presenter_refuse_labsence_didentifiant(conversation: ResumeConversation, racine_bac: Path) -> None:
    contexte = ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)

    refus = _refus({}, contexte)

    assert "fichier_id" in refus and "SAME call" in refus


def test_presenter_refuse_un_fichier_dune_autre_conversation(
    conversation: ResumeConversation, racine_bac: Path
) -> None:
    """Validation dans les deux sens : un identifiant réel, mais d'une autre conversation, doit
    être refusé comme s'il n'existait pas — jamais rendu visible."""
    autre = creer_conversation("Autre conversation", None, ReglagesConversation())
    fichier_id = _deposer(autre.id)
    contexte = ContexteExecution(conversation_id=conversation.id, racine_bac=racine_bac)

    texte = _refus({"fichier_id": fichier_id}, contexte)

    # L'identifiant redonné n'est pas une fuite : c'est celui que l'appelant a lui-même fourni.
    # Ce qui doit rester absent, c'est le CONTENU du fichier d'autrui — son nom, son type MIME.
    assert "Failed" in texte
    assert "rapport.html" not in texte
    assert "text/html" not in texte


def _projet(conversation: ResumeConversation, tmp_path: Path) -> ContexteExecution:
    dossier = tmp_path / "parite"
    dossier.mkdir()
    (dossier / "artefact-bonjour.html").write_text("<h1>Bonjour</h1>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("hors projet", encoding="utf-8")
    (dossier / "lien.txt").symlink_to(tmp_path / "secret.txt")
    return ContexteExecution(conversation_id=conversation.id, racine_bac=dossier, projet="parite")


def test_fichier_du_projet_relatif_est_depose_et_presente(conversation: ResumeConversation, tmp_path: Path) -> None:
    contexte = _projet(conversation, tmp_path)

    donnees = json.loads(asyncio.run(presenter_fichier.executer({"fichier_id": "artefact-bonjour.html"}, contexte)))

    assert donnees["nom_affiche"] == "artefact-bonjour.html"
    assert donnees["type_mime"] == "text/html"
    assert donnees["origine"] == "modele"


def test_fichier_du_projet_chemin_atelier_est_ramene_au_dossier(conversation: ResumeConversation, tmp_path: Path) -> None:
    contexte = _projet(conversation, tmp_path)

    donnees = json.loads(
        asyncio.run(presenter_fichier.executer({"fichier_id": "/projets/parite/artefact-bonjour.html"}, contexte))
    )

    assert donnees["nom_affiche"] == "artefact-bonjour.html"


def test_fichier_du_projet_sortant_par_dotdot_est_refuse(conversation: ResumeConversation, tmp_path: Path) -> None:
    contexte = _projet(conversation, tmp_path)

    assert "Failed" in _refus({"fichier_id": "../secret.txt"}, contexte)
    assert "Failed" in _refus({"fichier_id": "/projets/parite/../secret.txt"}, contexte)


def test_fichier_du_projet_autre_projet_ou_lien_sortant_est_refuse(conversation: ResumeConversation, tmp_path: Path) -> None:
    contexte = _projet(conversation, tmp_path)

    assert "Failed" in _refus({"fichier_id": "/projets/autre/artefact-bonjour.html"}, contexte)
    assert "Failed" in _refus({"fichier_id": "lien.txt"}, contexte)
