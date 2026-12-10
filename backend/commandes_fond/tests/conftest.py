"""Fixtures des commandes longues : état du registre isolé par cas, et accès au registre réel de l'atelier.

Le dossier `atelier/` n'est PAS monté dans le conteneur backend : les tests qui pilotent de vrais processus
via le code de l'atelier se passent alors proprement (skip). Sur l'hôte, ils tournent sur le vrai code.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from backend.commandes_fond import registre

ATELIER = Path(__file__).resolve().parents[3] / "atelier"


@pytest.fixture(autouse=True)
def registre_vide() -> Iterator[None]:
    registre.vider()
    yield
    registre.vider()


@pytest.fixture
def atelier_reel() -> object:
    """Module `commandes` du VRAI atelier (processus réels). Skip si le dossier atelier n'est pas visible."""
    if not (ATELIER / "commandes.py").is_file():
        pytest.skip("code de l'atelier non visible depuis ce conteneur")
    if str(ATELIER) not in sys.path:
        sys.path.insert(0, str(ATELIER))
    import commandes as commandes_atelier

    return commandes_atelier
