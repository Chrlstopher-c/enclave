"""Commandes de l'atelier : processus RÉELS lancés par ces tests, arrêtés par leur propre route `arreter`.

Aucun PID n'est tué à la main : chaque commande est arrêtée par `commandes.arreter_commande`, qui tue
le groupe qu'elle a créé. Les délais sont mesurés en secondes réelles.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import commandes
import processus

ID = "cmd_0123456789ab"


@pytest.fixture
def dossier(tmp_path: Path) -> Iterator[Path]:
    yield tmp_path
    for p in list(processus._PROCESSUS.values()):
        if p.vivant():
            processus.tuer_groupe(p, 1.0)


def _attendre(condition: Callable[[], bool], delai_s: float) -> bool:
    fin = time.monotonic() + delai_s
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


def _termine(dossier: Path, identifiant: str) -> dict[str, object]:
    return commandes.lire(dossier, identifiant, 0, 0)


def test_sortie_et_erreur_restent_separees(dossier: Path) -> None:
    commandes.lancer_commande(dossier, ID, "echo oui; echo souci >&2; exit 3", 30)
    assert _attendre(lambda: not commandes.lire(dossier, ID, 0, 0)["vivant"], 10)
    etat = _termine(dossier, ID)
    assert etat["code_retour"] == 3
    assert etat["sortie"] == "oui\n" and etat["erreur"] == "souci\n"
    assert etat["motif"] is None


def test_sortie_lue_en_flux_a_partir_de_la_position(dossier: Path) -> None:
    commandes.lancer_commande(dossier, ID, "for i in 1 2 3; do echo ligne$i; sleep 0.4; done", 30)
    morceaux: list[str] = []
    pos_out = 0
    fin = time.monotonic() + 10
    while time.monotonic() < fin:
        etat = commandes.lire(dossier, ID, pos_out, 0)
        morceaux.append(str(etat["sortie"]))
        pos_out = int(etat["pos_out"])
        if not etat["vivant"] and not etat["sortie"]:
            break
        time.sleep(0.1)
    assert "".join(morceaux) == "ligne1\nligne2\nligne3\n"
    assert sum(1 for m in morceaux if m) >= 2, "la sortie est arrivée en plusieurs morceaux, pas d'un bloc"


def test_caractere_utf8_coupe_est_repousse() -> None:
    assert commandes._octets_incomplets("ab".encode() + "é".encode()[:1]) == 1
    assert commandes._octets_incomplets("ab€".encode()[:-1]) == 2
    assert commandes._octets_incomplets("ab é".encode()) == 0


def test_arret_tue_le_groupe_en_moins_de_deux_secondes(dossier: Path) -> None:
    commandes.lancer_commande(dossier, ID, "sleep 600 & sleep 600; wait", 900)
    chef = processus.obtenir(dossier, ID)
    assert chef is not None and chef.vivant()
    debut = time.monotonic()
    etat = commandes.arreter_commande(dossier, ID, 0, 0)
    duree = time.monotonic() - debut
    assert duree < 2.0, f"arrêt en {duree:.2f} s"
    assert etat["vivant"] is False and etat["motif"] == "arret"
    with pytest.raises(ProcessLookupError):
        os.killpg(chef.proc.pid, 0)  # plus aucun membre dans le groupe : les deux `sleep` sont tombés


def test_delai_depasse_arrete_la_commande_avec_motif_timeout(dossier: Path) -> None:
    commandes.lancer_commande(dossier, ID, "sleep 600", 1)
    assert _attendre(lambda: not commandes.lire(dossier, ID, 0, 0)["vivant"], 5)
    etat = _termine(dossier, ID)
    assert etat["motif"] == "timeout"
    assert etat["code_retour"] == -15


def test_commande_inconnue_ou_hors_prefixe_est_refusee(dossier: Path) -> None:
    with pytest.raises(KeyError):
        commandes.lire(dossier, "cmd_absente00000", 0, 0)
    with pytest.raises(ValueError):
        processus.lancer(dossier, "cmd_0123456789ab", "echo non")


def test_serveur_fond_et_commande_partagent_le_registre(dossier: Path) -> None:
    commandes.lancer_commande(dossier, ID, "sleep 600", 900)
    processus.lancer(dossier, "web", "sleep 600")
    noms = {str(p["nom"]) for p in processus.lister(dossier)}
    assert noms == {ID, "web"}
    processus.arreter(dossier, "web")
    commandes.arreter_commande(dossier, ID, 0, 0)
