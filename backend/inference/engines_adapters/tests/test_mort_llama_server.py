"""Un llama-server mort seul (OOM noyau, SIGKILL) ne doit plus rester affiché « prêt ».

Mesuré le 2026-12-17 : llama-server tué par le noyau à 18:51, resté zombie, et l'état exposé
(`/api/ia-locale/etat`) affichait toujours « pret ». Rien ne surveillait le processus servi : le
`Popen` n'était jamais interrogé après le chargement. `statut()` est le point que lisent toutes les
routes et tous les appels de génération, il interroge donc le processus à chaque lecture.

Faux enfant : `python -c 'import sys; sys.exit(137)'`, qui meurt tout de suite avec un code connu.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from backend.inference.engines_adapters.adaptateur_llama_server import AdaptateurLlamaServer
from backend.inference.engines_adapters.contrat import (
    CauseEchec,
    EtatChargement,
    EtatMoteur,
    MoteurSupporte,
)
from backend.inference.engines_adapters.superviseur import SuperviseurInference, StatutInference


def _superviseur_avec_enfant(enfant: subprocess.Popen[bytes]) -> tuple[SuperviseurInference, AdaptateurLlamaServer]:
    """Superviseur déjà « prêt » dont l'adaptateur sert le processus donné."""
    adaptateur = AdaptateurLlamaServer()
    adaptateur._processus = enfant
    adaptateur._etat = EtatMoteur(
        moteur=MoteurSupporte.LLAMA_CPP, modele="modele-test.gguf", pret=True, contexte=2048, couches_gpu=0,
    )
    superviseur = SuperviseurInference()
    superviseur._adaptateurs[MoteurSupporte.LLAMA_CPP] = adaptateur
    superviseur._actif = adaptateur
    superviseur._statut = StatutInference(
        etat=EtatChargement.PRET, moteur=MoteurSupporte.LLAMA_CPP, modele="modele-test.gguf",
    )
    return superviseur, adaptateur


def test_enfant_mort_fait_passer_letat_en_echec_et_decharge_le_modele() -> None:
    """Sans le correctif, `statut()` rend encore `pret` après la mort du processus."""
    enfant = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(137)"])
    enfant.wait(timeout=30)
    superviseur, adaptateur = _superviseur_avec_enfant(enfant)

    statut = superviseur.statut()

    assert statut.etat is EtatChargement.ECHOUE
    assert statut.cause is CauseEchec.INDETERMINEE
    assert statut.message == "llama-server arrêté (code 137)"
    assert superviseur._actif is None
    assert adaptateur.etat is None
    assert superviseur.statut().etat is EtatChargement.ECHOUE


def test_enfant_vivant_reste_pret() -> None:
    """Le contrôle ne doit pas déclasser un modèle dont le serveur tourne toujours."""
    enfant = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        superviseur, adaptateur = _superviseur_avec_enfant(enfant)

        statut = superviseur.statut()

        assert statut.etat is EtatChargement.PRET
        assert adaptateur.etat is not None
    finally:
        enfant.kill()
        enfant.wait(timeout=30)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
