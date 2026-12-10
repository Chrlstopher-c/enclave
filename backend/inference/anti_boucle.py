"""Anti-boucle : un seul mécanisme, qui voit les appels répétés, les erreurs répétées et les cycles A-B-A-B.

Trois empreintes par appel : l'appel (outil + arguments normalisés), son erreur (outil + message d'échec) et,
quand deux appels alternent, le cycle. Chaque occurrence compte. À la 3e, une note `[harness]` demande de
changer d'approche ; à la 5e, les outils sont retirés pour un tour où le modèle doit faire le point. Une
écriture réussie remet tout à zéro. Un résultat identique de plus de 512 caractères est remplacé par un renvoi
court au premier.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

# Occurrence à laquelle la note demande de changer d'approche, puis à laquelle les outils sont retirés.
NOTE_A = 3
RETRAIT_A = 5
# Au-delà, un résultat identique au premier n'est plus rendu : un renvoi court suffit.
RESULTAT_RENVOI_MIN = 512
_TAILLE_CYCLE = 4
_EXTRAIT_ERREUR = 200


@dataclass
class Repetition:
    """Compteurs de la génération. Porté par `EtatBoucle`, jamais global."""

    compteurs: dict[tuple[str, ...], int] = field(default_factory=dict)
    empreintes: list[tuple[str, str]] = field(default_factory=list)
    # Texte de chaque résultat déjà rendu au modèle (→ nom de l'outil), pour le renvoi.
    resultats: dict[str, str] = field(default_factory=dict)
    # Au moins une clé a atteint la borne de retrait : les outils tombent au prochain tour.
    retrait: bool = False

    def reinitialiser(self) -> None:
        self.compteurs.clear()
        self.empreintes.clear()
        self.resultats.clear()
        self.retrait = False


def empreinte(arguments: Any) -> str:
    """Arguments normalisés : une chaîne JSON triée, qu'ils arrivent parsés ou non."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            return arguments.strip()
    return json.dumps(arguments, ensure_ascii=False, sort_keys=True, default=str)


def observer(rep: Repetition, nom: str, arguments: Any, texte: str, succes: bool, ecriture: bool) -> str | None:
    """Enregistre un appel joué. Rend la note `[harness]` à donner au modèle, ou `None`.

    `ecriture` : l'appel a modifié le projet et réussi. Il remet les compteurs à zéro sans rien noter.
    """
    if ecriture and succes:
        rep.reinitialiser()
        return None
    args = empreinte(arguments)
    rep.empreintes = (rep.empreintes + [(nom, args)])[-_TAILLE_CYCLE:]
    cles: list[tuple[str, ...]] = [("appel", nom, args)]
    if not succes:
        cles.append(("erreur", nom, " ".join(texte.split())[:_EXTRAIT_ERREUR]))
    cycle = _cycle(rep.empreintes)
    if cycle is not None:
        cles.append(("cycle", *cycle))
    return _compter(rep, cles)


def _cycle(empreintes: list[tuple[str, str]]) -> tuple[str, str] | None:
    """Deux appels qui alternent : A, B, A, B, avec A différent de B."""
    if len(empreintes) < _TAILLE_CYCLE:
        return None
    a, b, c, d = empreintes
    if a == c and b == d and a != b:
        return a[0], b[0]
    return None


def _compter(rep: Repetition, cles: list[tuple[str, ...]]) -> str | None:
    """Incrémente chaque clé ; rend la note de la première qui atteint la borne de note."""
    note: str | None = None
    for cle in cles:
        rep.compteurs[cle] = rep.compteurs.get(cle, 0) + 1
        if rep.compteurs[cle] == RETRAIT_A:
            rep.retrait = True
        if rep.compteurs[cle] == NOTE_A and note is None:
            note = _note(cle)
    return note


def _note(cle: tuple[str, ...]) -> str:
    if cle[0] == "appel":
        return (f"You made the same `{cle[1]}` call {NOTE_A} times with the same arguments. Its result is already "
                "above. Change approach: other arguments, another source, or another tool.")
    if cle[0] == "erreur":
        return (f"`{cle[1]}` failed the same way {NOTE_A} times: «{cle[2]}». Change approach: fix that cause "
                "or use another tool.")
    return (f"You are going back and forth between `{cle[1]}` and `{cle[2]}` without progress. Change approach.")


def renvoi_resultat(rep: Repetition, nom: str, texte: str) -> str:
    """Résultat à rendre au modèle : un renvoi court si un résultat identique, long, l'a déjà précédé."""
    premier = rep.resultats.get(texte)
    if premier is not None and len(texte) > RESULTAT_RENVOI_MIN:
        return (f"Same output as your earlier `{premier}` call above ({len(texte)} chars): not repeated.")
    rep.resultats.setdefault(texte, nom)
    return texte
