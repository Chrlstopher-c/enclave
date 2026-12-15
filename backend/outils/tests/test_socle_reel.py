"""Socle du mode réel (E4.1) : condensé, sans faux sur l'hôte, frontière statique/dynamique, détail par bloc."""

from __future__ import annotations

import asyncio
import os
import subprocess
from datetime import date
from pathlib import Path

import pytest

from backend.agent import socle_agent
from backend.core.config import reset_settings_cache
from backend.outils import descriptions as descriptions_registre
from backend.outils.descriptions_reel import DESCRIPTIONS, MOTS_MAX, appliquer
from backend.outils.socle import construire
from backend.outils.socle_detail import NOM_DEFINITIONS, detail_par_bloc
from backend.outils.socle_reel import FRONTIERE, construire_reel, decouper

_NOMS = ("lire_fichier", "ecrire_fichier", "modifier_fichier", "executer_commande", "suivre_taches")
_DELEGUES = ("lire_fichier", "ecrire_fichier", "ecrire_fichiers", "modifier_fichier", "lister_fichiers",
             "chercher_dans_fichiers", "plan_fichier", "executer_commande", "serveur_fond", "presenter_fichier")


@pytest.fixture
def depot_git(tmp_path: Path) -> Path:
    dossier = tmp_path / "essai-reel"
    dossier.mkdir()
    subprocess.run(["git", "-C", str(dossier), "init", "-q", "-b", "mabranche"], check=True)
    (dossier / "a.txt").write_text("a")
    return dossier


def test_le_socle_atelier_garde_son_texte() -> None:
    atelier = construire(tuple(d for d in descriptions_registre() if d.nom == "executer_commande"))
    assert "isolated container" in atelier and "without asking" not in atelier
    assert FRONTIERE not in atelier and "## System" not in atelier


def test_le_prompt_reel_n_annonce_ni_conteneur_ni_permission_donnee(depot_git: Path) -> None:
    prompt = construire_reel(_NOMS, "qwen-test", dossier=str(depot_git))
    assert "container" not in prompt.lower()
    assert "without asking" not in prompt
    assert "Acting with care" in prompt and "Using tools" in prompt


def test_rien_de_dynamique_avant_la_frontiere_et_le_mode_n_y_est_jamais(depot_git: Path) -> None:
    prompt = construire_reel(_NOMS, "qwen-test", maison="SKILLS available: x", dossier=str(depot_git),
                             prompt_conversation="Sois bref.", aujourdhui=date(2026, 12, 15))
    stable, dynamique = prompt.split(FRONTIERE)
    for valeur in (str(depot_git), "mabranche", "2026-12-15", "Git:", "Today:"):
        assert valeur not in stable
        assert valeur in dynamique
    assert "Sois bref." in stable and prompt.endswith(dynamique)
    for mode in ("acceptEdits", "bypassPermissions", "Plan mode", "Auto mode", "Current mode"):
        assert mode not in prompt


def test_la_somme_des_blocs_egale_le_total(depot_git: Path) -> None:
    prompt = construire_reel(_NOMS, "qwen-test", maison="x", dossier=str(depot_git))

    async def compter(textes: list[str]) -> list[int | None]:
        return [len(t.split()) for t in textes]

    detail = asyncio.run(detail_par_bloc(prompt, ['{"name": "lire_fichier"}'], compter))
    blocs = detail["blocs"]
    assert [b["nom"] for b in blocs][-2:] == ["Environnement", NOM_DEFINITIONS]
    assert len(blocs) == len(decouper(prompt)) + 1
    assert all(b["jetons"] > 0 for b in blocs)
    assert detail["blocs_total"] == sum(b["jetons"] for b in blocs)


def test_sans_tokenizer_le_total_reste_vide_et_non_nul() -> None:
    async def impossible(textes: list[str]) -> list[int | None]:
        return [None] * len(textes)

    detail = asyncio.run(detail_par_bloc("## System\nx", [], impossible))
    assert detail["blocs_total"] is None and all(b["jetons"] is None for b in detail["blocs"])


def test_chaque_outil_delegue_a_une_description_courte_en_forme_cc() -> None:
    assert set(DESCRIPTIONS) == set(_DELEGUES)
    for nom, texte in DESCRIPTIONS.items():
        assert len(texte.split()) <= MOTS_MAX, nom
        assert "container" not in texte.lower() and "sandbox" not in texte.lower(), nom
    originales = {d.nom: d for d in descriptions_registre()}
    decrites = {d.nom: d for d in appliquer(originales.values())}
    assert decrites["lire_fichier"].description == DESCRIPTIONS["lire_fichier"]
    assert decrites["suivre_taches"].description == originales["suivre_taches"].description


def test_le_socle_envoye_est_reel_avec_outils_externes_et_atelier_sans(tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.inference import externes
    from backend.outils import prompt_systeme

    monkeypatch.setenv("ECHOHUB_AGENT_DIR", str(tmp_path / "agent"))
    reset_settings_cache()
    externes.definir("c-reelle", ["lire_fichier", "executer_commande"], [])
    try:
        reel = prompt_systeme("Sois bref.", "qwen-test", None, None, False, False, "c-reelle")
        atelier = prompt_systeme("Sois bref.", "qwen-test", None, None, False, False, "c-atelier")
        sans_id = prompt_systeme("Sois bref.", "qwen-test")
        decrit = {d.nom: d.description for d in descriptions_registre(conversation_id="c-reelle")}
        decrit_atelier = {d.nom: d.description for d in descriptions_registre(conversation_id="c-atelier")}
    finally:
        reset_settings_cache()
    assert FRONTIERE in reel and "Acting with care" in reel and "Sois bref." in reel.split(FRONTIERE)[0]
    assert FRONTIERE not in atelier and "Acting with care" not in atelier and atelier == sans_id
    assert decrit["lire_fichier"] == DESCRIPTIONS["lire_fichier"]
    assert decrit_atelier["lire_fichier"] != DESCRIPTIONS["lire_fichier"]


def test_l_environnement_declare_par_noctis_atteint_le_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.inference import externes
    from backend.outils import prompt_systeme

    monkeypatch.setenv("ECHOHUB_AGENT_DIR", str(tmp_path / "agent"))
    reset_settings_cache()
    externes.definir("c-env", ["lire_fichier"], [], {"dossier": "/mnt/projects/essai-hote", "git": "branche main, propre"})
    try:
        reel = prompt_systeme("", "qwen-test", None, None, False, False, "c-env")
    finally:
        reset_settings_cache()
    environnement = reel.split(FRONTIERE)[1]
    assert "/mnt/projects/essai-hote" in environnement and "branche main, propre" in environnement
    assert "/data/" not in environnement


def test_les_skills_du_mode_reel_suivent_l_usage_recent_et_le_budget(tmp_path: Path,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECHOHUB_AGENT_DIR", str(tmp_path / "agent"))
    reset_settings_cache()
    racine = tmp_path / "agent" / "skills"
    for i in range(50):
        dossier = racine / f"skill-{i:02d}"
        dossier.mkdir(parents=True)
        fichier = dossier / "SKILL.md"
        fichier.write_text(f"---\nname: skill-{i:02d}\ndescription: {'d' * 200}\n---\ncorps\n")
        os.utime(fichier, (1_000_000 + i, 1_000_000 + i))
    try:
        liste = socle_agent._skills_recents(contexte_tokens=20_000)
    finally:
        reset_settings_cache()
    lignes = [ligne for ligne in liste.splitlines() if ligne.startswith("- ")]
    assert 2 <= len(lignes) < 40
    assert lignes[0].startswith("- skill-49") and lignes[1].startswith("- skill-48")
    assert all(len(ligne.split(" — ")[1].split(" (")[0]) <= 120 for ligne in lignes)
    assert f"{50 - len(lignes)} more" in liste


def test_environnement_declare_donne_le_dossier_hote_et_le_git_sans_chemin_de_conteneur(depot_git: Path) -> None:
    environnement = {"dossier": str(depot_git), "git": "mabranche, 1 changed file(s)"}
    prompt = construire_reel(_NOMS, "qwen-test", dossier="/data/projets/conteneur", environnement=environnement,
                             aujourdhui=date(2026, 12, 15))
    dynamique = prompt.split(FRONTIERE)[1]
    assert f"Working directory: {depot_git} " in dynamique
    assert "Git: mabranche, 1 changed file(s)" in dynamique
    assert "/data/" not in prompt


def test_environnement_declare_hors_depot_git_est_affiche_tel_quel() -> None:
    environnement = {"dossier": "/home/chris/essai", "git": "not a git repository"}
    prompt = construire_reel(_NOMS, "qwen-test", environnement=environnement, aujourdhui=date(2026, 12, 15))
    assert "Working directory: /home/chris/essai " in prompt
    assert "Git: not a git repository\nToday: 2026-12-15" in prompt
