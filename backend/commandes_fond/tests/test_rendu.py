"""Compte rendu au modèle : contrat de résultat 2.3 (code d'abord, troncature 40/60, sens court)."""

from __future__ import annotations

from backend.commandes_fond.modeles import ResultatCommande
from backend.commandes_fond.rendu import LIMITE_FLUX, code_affiche, formater, formater_avis, sens_court


def _resultat(**changements: object) -> ResultatCommande:
    base: dict[str, object] = dict(commande_id="cmd_000000000000", etat="terminee", code_retour=0, motif=None,
                                   sortie="ok\n", erreur="", duree_s=1.5, fichier_sortie="/tmp/a.out",
                                   fichier_erreur="/tmp/a.err")
    base.update(changements)
    return ResultatCommande(**base)  # type: ignore[arg-type]


def test_le_code_de_retour_vient_en_tete_et_les_entetes_sont_en_anglais() -> None:
    texte = formater(_resultat())
    lignes = texte.splitlines()
    assert lignes[0] == "exit_code: 0 (ok)"
    assert lignes[1] == "duration: 1.50s"
    assert "stdout (3 chars, complete):" in texte and "stderr (0 chars, complete):" in texte
    assert "[full output: /tmp/a.out]" in texte and "[full output: /tmp/a.err]" in texte


def test_une_sortie_longue_est_tronquee_40_60() -> None:
    longue = "a" * (LIMITE_FLUX * 2)
    texte = formater(_resultat(sortie=longue))
    assert "showing first 40% + last 60%" in texte
    assert "chars omitted" in texte
    assert len(texte) < LIMITE_FLUX * 2


def test_sens_court_du_timeout_et_des_signaux() -> None:
    assert sens_court(-15, "timeout") == "timeout" and code_affiche(-15, "timeout") == 124
    assert sens_court(-15, "arret") == "killed by signal 15"
    assert sens_court(2, None) == "error"
    assert code_affiche(0, None) == 0


def test_avis_de_fin_commence_par_harness() -> None:
    avis = formater_avis(_resultat(sortie="fini\n"))
    assert avis.startswith("[harness] Background command cmd_000000000000 finished.")
    assert "exit_code: 0 (ok)" in avis
