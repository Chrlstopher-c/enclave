"""Client HTTP des commandes de l'atelier (`/commandes/*`) — la frontière réseau des commandes longues.

Même règle que le client d'exécution : le jeton part en en-tête, jamais dans le corps ni dans un journal, et
une réponse non 200 n'est jamais prise pour un succès. Ce module est bloquant : l'appelant le lance dans un
thread (`asyncio.to_thread`).
"""

from __future__ import annotations

from typing import Any

import httpx
from loguru import logger

from backend.commandes_fond.modeles import Cible
from backend.core import get_settings

DELAI_HTTP_S = 20.0


class AtelierCommandeInjoignable(Exception):
    """L'atelier n'a pas répondu ou a refusé : la commande n'a pas tourné, ou son état est inconnu."""


class RefusCommande(Exception):
    """L'atelier a refusé le lancement (nom pris, borne atteinte). Message lisible, pas une panne."""


def _entetes() -> dict[str, str]:
    reglages = get_settings()
    return {"X-Atelier-Jeton": reglages.atelier_jeton.get_secret_value() if reglages.atelier_jeton else ""}


def _post(chemin: str, charge: dict[str, object]) -> dict[str, Any]:
    url = f"{get_settings().atelier_url.rstrip('/')}{chemin}"
    try:
        reponse = httpx.post(url, json=charge, headers=_entetes(), timeout=DELAI_HTTP_S)
    except httpx.HTTPError as exc:
        logger.error("Atelier injoignable ({}) : {}", chemin, exc)
        raise AtelierCommandeInjoignable(_message_repli("the workshop does not answer")) from exc
    if reponse.status_code == 409:
        raise RefusCommande(str(reponse.json().get("detail", "refused by the workshop")))
    if reponse.status_code != 200:
        logger.error("Atelier a refusé {} : {}", chemin, reponse.status_code)
        raise AtelierCommandeInjoignable(_message_repli(f"workshop answered {reponse.status_code}"))
    corps: dict[str, Any] = reponse.json()
    return corps


def _message_repli(cause: str) -> str:
    return (f"The workshop is unavailable ({cause}). No command was run. Start it with "
            "`docker compose up -d echohub-atelier` from the project root, then retry. Do not claim the command ran.")


def lancer(cible: Cible, identifiant: str, commande: str, timeout_s: int) -> dict[str, Any]:
    return _post("/commandes/lancer", {"identifiant": identifiant, "sous_dossier": cible.sous_dossier,
                                       "racine": cible.racine, "commande": commande, "timeout_s": timeout_s})


def lire(cible: Cible, identifiant: str, pos_out: int, pos_err: int) -> dict[str, Any]:
    return _post(f"/commandes/{identifiant}/sortie", _position(cible, pos_out, pos_err))


def arreter(cible: Cible, identifiant: str, pos_out: int, pos_err: int) -> dict[str, Any]:
    return _post(f"/commandes/{identifiant}/arreter", _position(cible, pos_out, pos_err))


def _position(cible: Cible, pos_out: int, pos_err: int) -> dict[str, object]:
    return {"sous_dossier": cible.sous_dossier, "racine": cible.racine, "pos_out": pos_out, "pos_err": pos_err}
