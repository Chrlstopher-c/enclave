"""Domaine `commandes_fond` — commandes `run_command` longues : suivi en direct, passage en fond, arrêt.

Le backend n'exécute rien : il lance la commande dans l'atelier (`atelier.py`), relit sa sortie par
position, émet l'événement SSE `commande` (`emission.py`), et garde les avis de fin pour le tour suivant
(`avis_en_attente`). Les routes `/commandes/*` sont montées par `backend/main.py`.
"""
