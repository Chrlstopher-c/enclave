"""Boucle de suivi et lancement, avec un faux atelier : deltas, code final, passage en fond, avis, panne."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from backend.commandes_fond import atelier, lancement, registre, suivi
from backend.commandes_fond.modeles import Cible
from backend.commandes_fond.routes import arreter_commande, passer_en_fond
from backend.commandes_fond.tests.faux_atelier import FauxAtelier

CIBLE = Cible(racine="workspace", sous_dossier="conv-1")


class Collecteur:
    def __init__(self) -> None:
        self.evenements: list[Any] = []

    async def put(self, evenement: Any) -> None:
        self.evenements.append(evenement)


@pytest.fixture
def faux(monkeypatch: pytest.MonkeyPatch) -> FauxAtelier:
    f = FauxAtelier()
    monkeypatch.setattr(atelier, "lancer", f.lancer)
    monkeypatch.setattr(atelier, "lire", f.lire)
    monkeypatch.setattr(atelier, "arreter", f.arreter)
    monkeypatch.setattr(suivi, "POLL_S", 0.01)
    return f


def _sans_complement() -> str:
    return ""


def test_la_boucle_publie_les_deltas_puis_le_code_final(faux: FauxAtelier) -> None:
    faux.morceaux = ["a", "b"]
    faux.vivant = False
    faux.code = 0
    collecteur = Collecteur()

    async def scenario() -> Any:
        s = registre.creer("conv-1", "app-1", "printf ab", CIBLE)
        return await suivi.boucle(s, collecteur, _sans_complement)

    resultat = asyncio.run(scenario())
    assert resultat.sortie == "ab" and resultat.code_retour == 0 and resultat.etat == "terminee"
    sorties = [e.sortie for e in collecteur.evenements]
    assert sorties == ["a", "b", ""], "un événement par morceau, puis l'état final"
    assert collecteur.evenements[-1].code == 0 and collecteur.evenements[-1].etat == "terminee"
    assert registre.avis_en_attente("conv-1") == [], "pas de fond, pas d'avis"


def test_le_tour_rend_la_main_au_seuil_et_l_avis_part_a_la_fin(
    faux: FauxAtelier, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(suivi, "FOND_AUTO_S", 0.05)
    faux.morceaux = ["debut\n"]

    async def scenario() -> Any:
        resultat = await lancement.lancer_et_suivre("conv-1", "app-1", CIBLE, "sleep 9", 120, _sans_complement)
        assert resultat.etat == "en_fond" and resultat.code_retour is None
        faux.vivant, faux.code, faux.morceaux = False, 0, ["fini\n"]
        await asyncio.sleep(0.2)
        return resultat

    asyncio.run(scenario())
    avis = registre.avis_en_attente("conv-1")
    assert len(avis) == 1 and avis[0].startswith("[harness] Background command cmd_")
    assert "exit_code: 0 (ok)" in avis[0] and "fini" in avis[0]


def test_la_route_fond_rend_la_main_au_tour_qui_attend(faux: FauxAtelier, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(suivi, "FOND_AUTO_S", 1000.0)

    async def scenario() -> tuple[str, str]:
        tache = asyncio.create_task(lancement.lancer_et_suivre("conv-1", "app-1", CIBLE, "npm run dev", 120,
                                                               _sans_complement))
        await asyncio.sleep(0.05)
        identifiant = registre.lister("conv-1")[0].commande_id
        await passer_en_fond(identifiant)
        resultat = await asyncio.wait_for(tache, 2)
        faux.vivant, faux.code = False, 0
        return identifiant, resultat.etat

    identifiant, etat = asyncio.run(scenario())
    assert etat == "en_fond"
    assert registre.obtenir(identifiant) is not None


def test_arreter_une_commande_finie_repond_409(faux: FauxAtelier) -> None:
    from fastapi import HTTPException

    async def scenario() -> int:
        s = registre.creer("conv-1", "app-1", "ls", CIBLE)
        s.etat = "terminee"
        try:
            await arreter_commande(s.commande_id)
        except HTTPException as exc:
            return exc.status_code
        return 200

    assert asyncio.run(scenario()) == 409


def test_arreter_passe_par_l_atelier_et_marque_arretee(faux: FauxAtelier) -> None:
    faux.vivant = True

    async def scenario() -> str:
        s = registre.creer("conv-1", "app-1", "sleep 600", CIBLE)
        reponse = await arreter_commande(s.commande_id)
        return reponse.etat

    assert asyncio.run(scenario()) == "arretee"
    assert faux.vivant is False and faux.motif == "arret"


def test_panne_de_l_atelier_pendant_le_suivi_est_dite_inconnue(faux: FauxAtelier) -> None:
    faux.panne = True
    collecteur = Collecteur()

    async def scenario() -> Any:
        s = registre.creer("conv-1", "app-1", "ls", CIBLE)
        return await suivi.boucle(s, collecteur, _sans_complement)

    resultat = asyncio.run(scenario())
    assert resultat.code_retour is None
    assert "state of this command is unknown" in resultat.complement


def test_le_delai_est_transmis_a_l_atelier(faux: FauxAtelier) -> None:
    faux.vivant = False

    async def scenario() -> None:
        await lancement.lancer_et_suivre("conv-1", "app-1", CIBLE, "ls", 1800, _sans_complement)

    asyncio.run(scenario())
    assert faux.timeouts == [1800]


def test_atelier_qui_refuse_le_lancement_ne_laisse_rien_au_registre(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.commandes_fond.atelier import RefusCommande

    def refus(*_: object) -> dict[str, Any]:
        raise RefusCommande("Limit reached")

    monkeypatch.setattr(atelier, "lancer", refus)

    async def scenario() -> None:
        await lancement.lancer_et_suivre("conv-1", "app-1", CIBLE, "ls", 10, _sans_complement)

    with pytest.raises(RefusCommande):
        asyncio.run(scenario())
    assert registre.lister("conv-1") == []

