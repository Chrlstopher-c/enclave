"""Sondes de santé des services vus depuis l'appli : moteur, atelier, navigateur, recherche, relais.

Une sonde ne lève jamais : une exception devient « hors » avec un détail court, journalisé.
"""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import Any, Literal

import httpx
from loguru import logger
from pydantic import BaseModel

from backend.core.config import get_settings
from backend.inference.api import lire_etat
from backend.inference.engines_adapters.contrat import EtatChargement
from backend.inference.engines_adapters.superviseur import StatutInference
from backend.outils.mcp_registre import configuration as configuration_mcp

DELAI_SONDE_S = 2.0
ROLE_MOTEUR = "Génère les réponses"
ROLE_ATELIER = "Bac isolé : code, tests, serveurs"
ROLE_NAVIGATEUR = "Tests de bout en bout"
ROLE_RECHERCHE = "Recherche web locale"
ROLE_RELAIS = "Compaction et code délégué (abonnement)"


class EtatService(BaseModel):
    """État d'un service vu depuis l'appli, à l'instant de l'appel."""

    nom: str
    role: str
    etat: Literal["ok", "degrade", "hors"]
    detail: str


def _detail_exception(exc: Exception) -> str:
    texte = str(exc).strip()
    return (texte or type(exc).__name__)[:120]


def _etat_moteur() -> EtatService:
    try:
        statut: StatutInference = lire_etat()
        if statut.etat == EtatChargement.PRET:
            fichier = (statut.modele or "").split("::")[-1]
            modele = Path(fichier.replace("\\", "/")).name.removesuffix(".gguf") or "modèle chargé"
            return EtatService(nom="Moteur", role=ROLE_MOTEUR, etat="ok", detail=modele)
        if statut.etat == EtatChargement.EN_COURS:
            return EtatService(nom="Moteur", role=ROLE_MOTEUR, etat="degrade", detail="chargement")
        return EtatService(nom="Moteur", role=ROLE_MOTEUR, etat="hors", detail="aucun modèle")
    except Exception as exc:
        logger.warning("Sonde moteur en échec : {}", exc)
        return EtatService(nom="Moteur", role=ROLE_MOTEUR, etat="hors", detail=_detail_exception(exc))


async def _sonder_url(client: httpx.AsyncClient, nom: str, role: str, url: str) -> EtatService:
    """Toute réponse HTTP prouve que le service est joignable ; seule une erreur serveur (hors 501, « méthode non
    prise en charge ») le dit dégradé. Le détail donne le temps de réponse, lisible, plutôt qu'un code HTTP."""
    debut = time.monotonic()
    try:
        reponse = await client.get(url)
    except Exception as exc:
        logger.warning("Sonde {} hors ligne : {}", nom, exc)
        return EtatService(nom=nom, role=role, etat="hors", detail=_detail_exception(exc))
    delai = f"répond en {round((time.monotonic() - debut) * 1000)} ms"
    if reponse.status_code < 500 or reponse.status_code == 501:
        return EtatService(nom=nom, role=role, etat="ok", detail=delai)
    logger.warning("Sonde {} répond en erreur : HTTP {}", nom, reponse.status_code)
    return EtatService(nom=nom, role=role, etat="degrade", detail=f"erreur serveur ({reponse.status_code}), {delai}")


async def _sonder_relais(client: httpx.AsyncClient) -> EtatService:
    base = os.environ.get("RESUMEUR_URL", "").strip().rstrip("/")
    if not base:
        return EtatService(nom="Relais Claude Haiku", role=ROLE_RELAIS, etat="hors", detail="non configuré")
    return await _sonder_url(client, "Relais Claude Haiku", ROLE_RELAIS, f"{base}/sante")


def _url_navigateur() -> str:
    try:
        return str(configuration_mcp().get("playwright", {}).get("url", "")).strip()
    except Exception as exc:
        logger.warning("Configuration MCP illisible, navigateur de test omis : {}", exc)
        return ""


async def etats_services() -> list[EtatService]:
    """Moteur, atelier, navigateur de test, recherche et relais ; le navigateur est omis s'il n'est pas déclaré."""
    return [_etat_moteur(), *await _sonder_tous()]


async def _sonder_tous() -> list[EtatService]:
    reglages = get_settings()
    url_navigateur = _url_navigateur()
    try:
        async with httpx.AsyncClient(timeout=DELAI_SONDE_S) as client:
            taches: list[Any] = [
                _sonder_url(client, "Atelier", ROLE_ATELIER, f"{reglages.atelier_url.rstrip('/')}/"),
            ]
            if url_navigateur:
                taches.append(_sonder_url(client, "Navigateur de test", ROLE_NAVIGATEUR, url_navigateur))
            taches.append(_sonder_url(client, "Recherche web", ROLE_RECHERCHE, f"{reglages.searxng_url.rstrip('/')}/"))
            taches.append(_sonder_relais(client))
            return list(await asyncio.gather(*taches))
    except Exception as exc:
        logger.error("Sondes des services impossibles : {}", exc)
        return [EtatService(nom="Services", role="Sondes", etat="hors", detail=_detail_exception(exc))]
