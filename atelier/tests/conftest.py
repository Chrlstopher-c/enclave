"""Tests du registre de commandes de l'atelier : le dossier `atelier/` n'est pas un paquet, on l'ajoute au chemin."""

from __future__ import annotations

import sys
from pathlib import Path

ATELIER = Path(__file__).resolve().parents[1]
if str(ATELIER) not in sys.path:
    sys.path.insert(0, str(ATELIER))
