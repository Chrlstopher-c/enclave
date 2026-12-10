"""Bout en bout sur les VRAIS processus : le module `atelier/commandes.py` lancé en processus réels.

Les processus sont créés par ces tests et arrêtés par le code de l'atelier (groupe de processus). Skip dans le
conteneur backend (dossier `atelier/` non monté) ; tournent sur l'hôte avec le venv du backend.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from backend.commandes_fond import atelier, lancement, registre, suivi
from backend.commandes_fond.atelier import RefusCommande
from backend.commandes_fond.modeles import Cible
from backend.commandes_fond.routes import arreter_commande

CIBLE = Cible(racine="workspace", sous_dossier="conv-reel")


@pytest.fixture
def reel(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, atelier_reel: Any) -> Iterator[Any]:
    dossier = tmp_path / CIBLE.sous_dossier
    dossier.mkdir()

    def lancer(cible: Cible, identifiant: str, commande: str, timeout_s: int) -> dict[str, Any]:
        try:
            return atelier_reel.lancer_commande(dossier, identifiant, commande, timeout_s)
        except ValueError as exc:
            raise RefusCommande(str(exc)) from exc

    monkeypatch.setattr(atelier, "lancer", lancer)
    monkeypatch.setattr(atelier, "lire", lambda c, i, po, pe: atelier_reel.lire(dossier, i, po, pe))
    monkeypatch.setattr(atelier, "arreter",
                        lambda c, i, po, pe: atelier_reel.arreter_commande(dossier, i, po, pe))
    monkeypatch.setattr(suivi, "POLL_S", 0.05)
    yield atelier_reel
    for p in list(atelier_reel.processus._PROCESSUS.values()):
        if p.vivant():
            atelier_reel.processus.tuer_groupe(p, 1.0)


def test_commande_courte_rend_sortie_erreur_et_code(reel: Any) -> None:
    async def scenario() -> Any:
        return await lancement.lancer_et_suivre("conv-reel", "app-1", CIBLE,
                                                "printf a; sleep 0.3; printf b; echo souci >&2", 30, lambda: "")

    resultat = asyncio.run(scenario())
    assert resultat.code_retour == 0 and resultat.etat == "terminee"
    assert resultat.sortie == "ab" and resultat.erreur == "souci\n"


def test_delai_depasse_tue_la_commande_et_le_dit(reel: Any) -> None:
    async def scenario() -> Any:
        return await lancement.lancer_et_suivre("conv-reel", "app-1", CIBLE, "sleep 600", 1, lambda: "")

    resultat = asyncio.run(scenario())
    assert resultat.motif == "timeout" and resultat.etat == "arretee"
    assert resultat.code_retour == -15


def test_route_arreter_tue_le_groupe_en_moins_de_deux_secondes(reel: Any) -> None:
    async def scenario() -> tuple[float, Any]:
        tache = asyncio.create_task(lancement.lancer_et_suivre("conv-reel", "app-1", CIBLE,
                                                               "sleep 600 & sleep 600; wait", 900, lambda: ""))
        for _ in range(200):
            if registre.lister("conv-reel"):
                break
            await asyncio.sleep(0.01)
        identifiant = registre.lister("conv-reel")[0].commande_id
        debut = time.monotonic()
        await arreter_commande(identifiant)
        duree = time.monotonic() - debut
        resultat = await asyncio.wait_for(tache, 5)
        assert resultat.motif == "arret"
        return duree, resultat

    duree, resultat = asyncio.run(scenario())
    assert duree < 2.0, f"arrêt en {duree:.2f} s"
    assert resultat.etat == "arretee" and resultat.code_retour == -15


def test_passage_en_fond_automatique_puis_avis_avec_la_fin_reelle(reel: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(suivi, "FOND_AUTO_S", 0.3)

    async def scenario() -> tuple[str, list[str]]:
        resultat = await lancement.lancer_et_suivre("conv-reel", "app-1", CIBLE, "sleep 1; echo fini", 30, lambda: "")
        avis: list[str] = []
        for _ in range(100):
            avis = registre.avis_en_attente("conv-reel")
            if avis:
                break
            await asyncio.sleep(0.1)
        return resultat.etat, avis

    etat, avis = asyncio.run(scenario())
    assert etat == "en_fond"
    assert len(avis) == 1 and avis[0].startswith("[harness] Background command cmd_")
    assert "fini" in avis[0] and "exit_code: 0 (ok)" in avis[0]
