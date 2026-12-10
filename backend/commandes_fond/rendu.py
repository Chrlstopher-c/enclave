"""Texte rendu au modèle pour une commande : le contrat de résultat (2.3), un seul format pour tous les chemins.

Le code de retour vient en PREMIER, à dessein : une sortie plausible écrite avant un échec ne doit pas
faire conclure au succès. Les en-têtes et les valeurs sont en anglais (contrat 1.2).
"""

from __future__ import annotations

from backend.commandes_fond.modeles import ResultatCommande

LIMITE_FLUX = 4_000
PART_DEBUT = 0.4
CODE_TIMEOUT = 124


def tronque_debut_fin(texte: str, limite: int) -> str:
    """Repli local de `backend.outils.contrat.tronque_debut_fin` (absente à l'écriture) : 40 % début, 60 % fin."""
    if len(texte) <= limite:
        return texte
    tete = int(limite * PART_DEBUT)
    queue = limite - tete
    return f"{texte[:tete]}\n[... {len(texte) - limite} chars omitted ...]\n{texte[-queue:]}"


def code_affiche(code_retour: int | None, motif: str | None) -> int | None:
    if motif == "timeout":
        return CODE_TIMEOUT
    return code_retour


def sens_court(code_retour: int | None, motif: str | None) -> str:
    if motif == "timeout":
        return "timeout"
    if code_retour is None:
        return "none"
    if code_retour == 0:
        return "ok"
    if code_retour < 0:
        return f"killed by signal {-code_retour}"
    return "error"


def _flux(nom: str, texte: str, chemin: str) -> list[str]:
    if len(texte) <= LIMITE_FLUX:
        entete = f"{nom} ({len(texte)} chars, complete):"
    else:
        entete = f"{nom} ({len(texte)} chars, showing first 40% + last 60%):"
    corps = tronque_debut_fin(texte, LIMITE_FLUX) if texte else "(empty)"
    return [entete, corps, f"[full output: {chemin}]"]


def formater(resultat: ResultatCommande) -> str:
    """Compte rendu d'une commande finie : code et durée, puis sorties, puis ce qui a été posé au passage."""
    code = code_affiche(resultat.code_retour, resultat.motif)
    lignes = [f"exit_code: {code} ({sens_court(resultat.code_retour, resultat.motif)})",
              f"duration: {resultat.duree_s:.2f}s",
              *_flux("stdout", resultat.sortie, resultat.fichier_sortie),
              *_flux("stderr", resultat.erreur, resultat.fichier_erreur)]
    if resultat.complement:
        lignes.append(resultat.complement)
    return "\n".join(lignes)


def formater_avis(resultat: ResultatCommande) -> str:
    """Avis de fin d'une commande passée en fond, glissé au tour suivant : message `system` commençant par [harness]."""
    return f"[harness] Background command {resultat.commande_id} finished.\n{formater(resultat)}"
