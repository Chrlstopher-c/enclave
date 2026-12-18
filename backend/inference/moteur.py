"""Adaptateur du superviseur vers le port de génération de `chat`.

Rend des dictionnaires — `{"texte": …}` puis `{"tokens_generes": …, "tokens_par_seconde": …}` — que
`chat.adaptation_inference` normalise. Ce détour évite d'importer les modèles de `chat` ici.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from backend.inference.boucle import boucle_outils
from backend.inference.engines_adapters import superviseur
from backend.inference.engines_adapters.contrat import MessageChat
from backend.inference.entree import (
    contexte_execution,
    messages_depuis,
    modele_servi,
    options_depuis,
    outils_demandes,
    socle_outils_json,
)


class MoteurChat:
    """Port de génération de `chat`, fourni par le domaine qui possède le moteur."""

    def generer(self, requete: object) -> AsyncIterator[dict[str, Any]]:
        """Ouvre le flux. Rend l'itérateur SANS être une coroutine, comme l'exige le port."""
        return self._flux(requete)

    async def mesurer_occupation(self, messages: object) -> Any:
        """Occupation de la fenêtre pour CES messages ET les définitions d'outils envoyées avec."""
        historique: list[MessageChat] = messages_depuis(messages, modele_servi())
        return await superviseur.compter_contexte(socle_outils_json(), historique)

    async def resumer(
        self, a_resumer: str, resume_precedent: str, langue: str, max_tokens: int, consigne: str = "",
        suivi: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> str | None:
        """Résumé cumulatif orienté agent, produit par le modèle chargé — ou `None` s'il échoue."""
        from backend.inference.resume_compaction import produire_resume

        return await produire_resume(a_resumer, resume_precedent, langue, max_tokens, consigne, suivi=suivi)

    async def _flux(self, requete: object) -> AsyncIterator[dict[str, Any]]:
        """Assemble le tour complet : contexte d'exécution, boucle d'outils, mesure du débit."""
        from backend.inference import consignes
        from backend.outils import format_moteur

        messages = messages_depuis(getattr(requete, "messages", None), modele_servi(),
                                   getattr(requete, "modele_precedent", None))
        options = options_depuis(getattr(requete, "parametres", None))
        contexte = contexte_execution(requete)
        outils = format_moteur(outils_demandes(requete), hybride=contexte.hybride,
                               conversation_id=contexte.conversation_id)
        debut = time.monotonic()
        tokens = 0
        try:
            async for etape in boucle_outils(messages, options, outils, contexte):
                tokens += int(etape.pop("tokens", 0) or 0)
                if "texte" in etape:
                    yield {"texte": etape["texte"]}
                elif "activite" in etape:
                    yield {"activite": etape["activite"]}
                elif "modele_tour" in etape:
                    yield {"modele_tour": etape["modele_tour"]}
                elif "appel_externe" in etape:
                    yield {"appel_externe": etape["appel_externe"]}
                elif "images" in etape:
                    yield {"images": etape["images"]}
        finally:
            consignes.jeter(contexte.conversation_id)
        ecoule = time.monotonic() - debut
        # Le compte de tokens est celui des morceaux réellement reçus. Aucun token : `None`, pas un zéro trompeur.
        yield {
            "tokens_generes": tokens or None,
            "tokens_par_seconde": (tokens / ecoule) if tokens and ecoule > 0 else None,
        }


def creer_moteur_chat() -> MoteurChat:
    """Fabrique cherchée par `chat.adaptation_inference` au premier besoin de génération."""
    return MoteurChat()
