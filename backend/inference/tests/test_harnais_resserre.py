"""Preuves du harnais resserré : trois relances bornées, aucune relance après une fin voulue, un seul anti-boucle.

Trois relances seulement : tour vide (a), annonce sans appel (b), vérification avant conclusion en mode projet (c).
Une question à l'utilisateur ou `blocked: <raison>` ne relance jamais. L'anti-boucle note à la 3e occurrence
identique, retire les outils à la 5e, voit les cycles A-B-A-B, et repart de zéro après une écriture réussie.
"""

from __future__ import annotations

import asyncio
import sys
import types
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from backend.inference import anti_boucle, boucle, relances, voix
from backend.inference.appels import maj_verification
from backend.inference.engines_adapters.contrat import MessageChat, MorceauGeneration, OptionsGeneration
from backend.inference.harnais import DEFAUT, PRE_REMPLISSAGE, EtatBoucle
from backend.inference.tests.outillage import brancher_superviseur
from backend.outils.contrat import ContexteExecution

ANNONCE = "J'ai bien compris la demande, je vais écrire le fichier de configuration maintenant :"
BILAN = "Le projet est construit : l'application démarre et la page d'accueil répond sur le port 8000."
OUTIL = [{"type": "function", "function": {"name": "lire_fichier", "parameters": {}}}]


def _etat(*, projet: bool = False) -> EtatBoucle:
    return EtatBoucle(harnais=DEFAUT, outils_declares=OUTIL, mode_projet=projet)


# --- les trois relances -----------------------------------------------------------------------------


def test_une_annonce_est_relancee_deux_fois_au_plus() -> None:
    etat = _etat()
    assert relances.consigne_de_relance(ANNONCE, etat) == relances.CONSIGNE_ANNONCE
    assert relances.consigne_de_relance(ANNONCE, etat) == relances.CONSIGNE_ANNONCE
    assert relances.consigne_de_relance(ANNONCE, etat) is None


def test_apres_un_pre_remplissage_rate_la_voix_du_harnais_prend_le_relais() -> None:
    """2026-11-25 (agar-io) : « Corrigeons : » puis fin, malgré le pré-remplissage."""
    etat = _etat()
    etat.pre_remplissage_permis = True
    assert relances.consigne_de_relance(ANNONCE, etat) == PRE_REMPLISSAGE
    assert relances.consigne_de_relance(ANNONCE, etat) == relances.CONSIGNE_ANNONCE


def test_un_appel_joue_rearme_l_annonce() -> None:
    """Une longue tâche ne perd pas son droit à la relance à la première annonce ratée."""
    etat = _etat()
    relances.consigne_de_relance(ANNONCE, etat)
    relances.consigne_de_relance(ANNONCE, etat)
    relances.rearmer(etat)
    assert relances.consigne_de_relance(ANNONCE, etat) == relances.CONSIGNE_ANNONCE


def test_l_annonce_passe_par_le_pre_remplissage_quand_le_moteur_le_permet() -> None:
    etat = _etat()
    etat.pre_remplissage_permis = True
    assert relances.consigne_de_relance(ANNONCE, etat) == PRE_REMPLISSAGE


def test_un_tour_vide_est_relance_une_fois_puis_plus() -> None:
    etat = _etat()
    assert relances.consigne_de_relance("", etat) == relances.CONSIGNE_TOUR_MUET
    assert relances.consigne_de_relance("", etat) is None


def test_un_appel_joue_reamorce_le_tour_vide_seulement() -> None:
    etat = _etat()
    relances.consigne_de_relance("", etat)
    relances.rearmer(etat)
    assert relances.consigne_de_relance("", etat) == relances.CONSIGNE_TOUR_MUET


def test_la_reflexion_seule_compte_comme_un_tour_vide() -> None:
    etat = _etat()
    assert relances.consigne_de_relance(f"<think>{'réfléchis ' * 30}</think>", etat) == relances.CONSIGNE_TOUR_MUET


def test_verifier_avant_conclure_en_mode_projet_apres_une_modification_non_verifiee() -> None:
    etat = _etat(projet=True)
    maj_verification(etat, "ecrire_fichier", True)
    assert relances.consigne_de_relance(BILAN, etat) == relances.CONSIGNE_VERIFIER
    assert relances.consigne_de_relance(BILAN, etat) is None


def test_une_commande_apres_la_modification_leve_la_verification() -> None:
    etat = _etat(projet=True)
    maj_verification(etat, "ecrire_fichier", True)
    maj_verification(etat, "executer_commande", False)
    assert relances.consigne_de_relance(BILAN, etat) is None


def test_la_verification_ne_vaut_pas_hors_mode_projet() -> None:
    etat = _etat(projet=False)
    maj_verification(etat, "ecrire_fichier", True)
    assert relances.consigne_de_relance(BILAN, etat) is None


def test_sans_outils_declares_aucune_relance() -> None:
    etat = EtatBoucle(harnais=DEFAUT, outils_declares=None)
    assert relances.consigne_de_relance("", etat) is None
    assert relances.consigne_de_relance(ANNONCE, etat) is None


# --- fin voulue : jamais relancée --------------------------------------------------------------------


@pytest.mark.parametrize("texte", [
    "Veux-tu que je regarde le journal avant de continuer, ou préfères-tu garder la version actuelle ?",
    "J'ai essayé les trois méthodes et aucune ne passe.\nblocked: il me faut la clé d'accès du service",
    "**blocked:** le dépôt distant refuse toute écriture sans jeton",
])
def test_une_question_ou_un_blocage_ne_sont_jamais_relances(texte: str) -> None:
    etat = _etat(projet=True)
    maj_verification(etat, "ecrire_fichier", True)
    assert relances.fin_voulue(texte)
    assert relances.consigne_de_relance(texte, etat) is None


def test_une_annonce_ne_se_confond_pas_avec_une_question() -> None:
    assert not relances.fin_voulue(ANNONCE)


# --- un seul anti-boucle -----------------------------------------------------------------------------


def test_la_troisieme_occurrence_identique_donne_une_note_de_changement() -> None:
    rep = anti_boucle.Repetition()
    notes = [anti_boucle.observer(rep, "lire_fichier", {"chemin": "a.py"}, "contenu", True, False)
             for _ in range(3)]
    assert notes[0] is None and notes[1] is None
    assert notes[2] is not None and "Change approach" in notes[2]


def test_la_cinquieme_occurrence_retire_les_outils() -> None:
    rep = anti_boucle.Repetition()
    retraits = []
    for _ in range(5):
        anti_boucle.observer(rep, "lire_fichier", {"chemin": "a.py"}, "contenu", True, False)
        retraits.append(rep.retrait)
    assert retraits == [False, False, False, False, True]


def test_les_arguments_sont_compares_normalises() -> None:
    rep = anti_boucle.Repetition()
    anti_boucle.observer(rep, "lire_fichier", '{"chemin": "a.py", "ligne": 1}', "x", True, False)
    anti_boucle.observer(rep, "lire_fichier", {"ligne": 1, "chemin": "a.py"}, "x", True, False)
    note = anti_boucle.observer(rep, "lire_fichier", {"chemin": "a.py", "ligne": 1}, "x", True, False)
    assert note is not None


def test_une_erreur_identique_repetee_donne_une_note() -> None:
    rep = anti_boucle.Repetition()
    notes = [anti_boucle.observer(rep, "executer_commande", {"commande": f"essai {i}"}, "Command not found: rtk",
                                  False, False) for i in range(3)]
    assert notes[2] is not None and "failed the same way" in notes[2]


def test_un_cycle_a_b_a_b_est_detecte() -> None:
    rep = anti_boucle.Repetition()
    notes = []
    for i in range(10):
        nom = "lire_fichier" if i % 2 == 0 else "chercher_dans_fichiers"
        notes.append(anti_boucle.observer(rep, nom, {"x": 1}, f"r{i}", True, False))
    assert any(note is not None and "going back and forth" in note for note in notes)


def test_une_ecriture_reussie_remet_les_compteurs_a_zero() -> None:
    rep = anti_boucle.Repetition()
    for _ in range(2):
        anti_boucle.observer(rep, "lire_fichier", {"chemin": "a.py"}, "x", True, False)
    anti_boucle.observer(rep, "ecrire_fichier", {"chemin": "a.py"}, "écrit", True, True)
    assert anti_boucle.observer(rep, "lire_fichier", {"chemin": "a.py"}, "y", True, False) is None
    assert rep.compteurs == {("appel", "lire_fichier", '{"chemin": "a.py"}'): 1}


def test_un_resultat_identique_long_est_remplace_par_un_renvoi() -> None:
    rep = anti_boucle.Repetition()
    texte = "ligne de code\n" * 60
    assert anti_boucle.renvoi_resultat(rep, "lire_fichier", texte) == texte
    renvoi = anti_boucle.renvoi_resultat(rep, "lire_fichier", texte)
    assert renvoi.startswith("Same output as your earlier `lire_fichier` call above")
    assert len(renvoi) < 200


def test_un_resultat_court_repete_n_est_pas_remplace() -> None:
    rep = anti_boucle.Repetition()
    anti_boucle.renvoi_resultat(rep, "lire_fichier", "court")
    assert anti_boucle.renvoi_resultat(rep, "lire_fichier", "court") == "court"


# --- la voix du harnais ------------------------------------------------------------------------------


def test_la_voix_du_harnais_est_un_system_prefixe_une_seule_fois() -> None:
    message = voix.message("Reste sur ta tâche.")
    assert message.role == "system"
    assert message.content == "[harness] Reste sur ta tâche."
    assert voix.message("[harness] déjà là").content == "[harness] déjà là"


def test_les_avis_de_fond_entrent_en_voix_du_harnais(monkeypatch: pytest.MonkeyPatch) -> None:
    module = types.ModuleType("backend.commandes_fond.registre")
    module.avis_en_attente = lambda cid: [f"commande de {cid} terminée"]  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "backend.commandes_fond.registre", module)
    avis = voix.avis_fond("conv-1")
    assert [m.content for m in avis] == ["[harness] commande de conv-1 terminée"]


def test_sans_module_de_fond_aucun_avis_et_aucun_echec(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "backend.commandes_fond.registre", None)
    assert voix.avis_fond("conv-1") == []


# --- la boucle, de bout en bout ----------------------------------------------------------------------


class _Stub:
    """Une réponse fixe à chaque tour, sans appel d'outil."""

    def __init__(self, texte: str) -> None:
        self.texte = texte
        self.appels: list[list[MessageChat]] = []

    def generer(self, messages: Sequence[MessageChat], options: OptionsGeneration,
                outils: Sequence[dict[str, Any]] | None = None) -> AsyncIterator[MorceauGeneration]:
        self.appels.append(list(messages))
        return self._flux()

    async def _flux(self) -> AsyncIterator[MorceauGeneration]:
        yield MorceauGeneration(type="token", contenu=self.texte)
        yield MorceauGeneration(type="fin", raison_arret="stop")


async def _tour(texte: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Stub:
    stub = _Stub(texte)
    brancher_superviseur(monkeypatch, stub)
    contexte = ContexteExecution(conversation_id="conv-test", racine_bac=tmp_path)
    async for _ in boucle.boucle_outils([MessageChat(role="user", content="fais-le")], OptionsGeneration(),
                                        OUTIL, contexte):
        pass
    return stub


def test_une_annonce_sans_appel_donne_deux_relances_au_plus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub = asyncio.run(_tour(ANNONCE, tmp_path, monkeypatch))
    assert len(stub.appels) == 3
    assert str(stub.appels[1][-1].content).startswith("[harness]")


def test_une_question_finale_n_est_jamais_relancee(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    texte = "Veux-tu que je regarde le journal du serveur avant de continuer la mise en place ?"
    stub = asyncio.run(_tour(texte, tmp_path, monkeypatch))
    assert len(stub.appels) == 1


def test_un_blocage_declare_n_est_jamais_relance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    texte = "J'ai essayé les trois sources publiques, aucune ne répond.\nblocked: aucune source joignable"
    stub = asyncio.run(_tour(texte, tmp_path, monkeypatch))
    assert len(stub.appels) == 1


def test_le_contenu_d_un_fichier_en_cours_d_ecriture_n_est_pas_diffuse() -> None:
    from backend.inference.activite import SuiviActivite

    suivi = SuiviActivite()
    suivi.appel("ecrire_fichier", '{"chemin": "a.py", "contenu": "print(1)')
    assert "print(1)" not in str(suivi.instantane(force=True))


def test_une_question_suivie_d_une_politesse_reste_une_question() -> None:
    """Banc du 25/11/2026 (T5) : la phrase « je vais ajouter… » après la question déclenchait une relance."""
    texte = ("Le dossier est vide. Où se trouve l'API ?\n\n- Un chemin dans le projet ?\n- Quel framework ?\n\n"
             "Une fois que tu m'indiques l'emplacement, je vais ajouter l'authentification.")
    assert relances.fin_voulue(texte)
