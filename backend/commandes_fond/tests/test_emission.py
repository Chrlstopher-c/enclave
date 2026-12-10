"""Émission SSE : l'événement passe par la vraie `Diffusion` du chat, sans la modifier."""

from __future__ import annotations

import asyncio

from backend.chat import diffusion as chat_diffusion
from backend.chat.flux_sse import encoder
from backend.commandes_fond.emission import diffusion_de, emettre
from backend.commandes_fond.modeles import EvenementCommandeFond


def _evenement(sortie: str = "", code: int | None = None) -> EvenementCommandeFond:
    return EvenementCommandeFond(commande_id="cmd_0123456789ab", appel_id="app-1", etat="en_cours",
                                 sortie=sortie, code=code)


def test_sans_flux_ouvert_rien_n_est_publie() -> None:
    assert diffusion_de("conv-sans-flux") is None
    asyncio.run(emettre(None, _evenement("x")))


def test_l_evenement_arrive_au_flux_de_la_conversation() -> None:
    async def scenario() -> list[str]:
        flux = chat_diffusion.ouvrir("conv-emission")
        publieur = diffusion_de("conv-emission")
        await emettre(publieur, _evenement("bonjour\n"))
        await emettre(publieur, _evenement("", 0))
        await flux.put(None)
        return [encoder(e) for e in [ev async for ev in flux.abonner()]]

    trames = asyncio.run(scenario())
    assert len(trames) == 2
    assert trames[0].startswith("event: commande_shell\n")
    assert '"sortie":"bonjour\\n"' in trames[0] and '"etat":"en_cours"' in trames[0]
    assert '"code":0' in trames[1]


def test_echec_de_publication_est_journalise_sans_remonter() -> None:
    class Casse:
        async def put(self, evenement: object) -> None:
            raise RuntimeError("flux fermé")

    asyncio.run(emettre(Casse(), _evenement("x")))
