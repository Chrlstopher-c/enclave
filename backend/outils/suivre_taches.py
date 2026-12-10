"""Outil `suivre_taches` — la liste de tâches de l'agent, tenue à jour au fil du travail.

Demandé par Chris le 2026-10-02 : « quand il dit qu'il va faire des choses, il doit vraiment les
faire ». Une annonce en prose ne se vérifie pas ; une liste, si. Le modèle écrit son plan, passe une
tâche `in_progress`, la marque `done` une fois vérifiée — et le harnais refuse de clore le tour tant
qu'une tâche reste ouverte (`taches_ouvertes`, lu par `inference`).

La liste est remplacée EN ENTIER à chaque appel : aucun état partiel à réconcilier.
Gardée en mémoire par conversation : elle sert pendant la génération, un redémarrage peut l'oublier.
Valeurs d'état en anglais (`todo|in_progress|done|blocked|abandoned`) : elles repartent au modèle.
"""

from __future__ import annotations

import json
from enum import Enum
from typing import Any

from loguru import logger
from pydantic import BaseModel, Field, ValidationError

from backend.outils.contrat import ContexteExecution, DescriptionOutil, EchecOutil, Outil

TACHES_MAX = 30


# `str, Enum` plutôt que `StrEnum` (3.11+) : l'image Docker tourne en Python 3.10.
class EtatTache(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    BLOCKED = "blocked"
    ABANDONED = "abandoned"


OUVERTS = frozenset({EtatTache.TODO, EtatTache.IN_PROGRESS})
_EXIGE_RAISON = frozenset({EtatTache.BLOCKED, EtatTache.ABANDONED})
_CASE = {EtatTache.TODO: "[ ]", EtatTache.IN_PROGRESS: "[>]", EtatTache.DONE: "[x]",
         EtatTache.BLOCKED: "[!]", EtatTache.ABANDONED: "[-]"}


class Tache(BaseModel):
    titre: str = Field(min_length=1, max_length=200)
    etat: EtatTache = EtatTache.TODO
    raison: str = Field(default="", max_length=300)
    # Ce qui PROUVE qu'une tâche est faite (« pytest -q : 9 passed », « curl /api/notes → 200 »).
    # Exigée au passage à `done`, parce qu'un modèle marquait tout fait sans rien avoir exécuté.
    preuve: str = Field(default="", max_length=300)


_LISTES: dict[str, list[Tache]] = {}

DESCRIPTION = DescriptionOutil(
    nom="suivre_taches",
    description=(
        "Your task list for the current request, replaced in full at each call. For any request of "
        "more than two steps, call it FIRST with your plan, then again whenever an item CHANGES: one "
        "item `in_progress` at a time; `done` only once a command proved it, and that item needs `evidence` "
        "(the check and its result, e.g. `pytest -q: 9 passed`). Never mark an item `done` to end a turn: "
        "do it first. Only WORK items go in the list — not reply to the user. The harness will not "
        "let your turn end while an item is `todo` or `in_progress` — finish it, or mark it `blocked` "
        "(needs the user: put the question in `reason`) or `abandoned` (with the reason)."
    ),
    parametres={
        "type": "object",
        "properties": {
            "taches": {
                "type": "array",
                "description": "The FULL list, in order.",
                "items": {
                    "type": "object",
                    "properties": {
                        "titre": {"type": "string", "description": "What this step delivers, in a few words."},
                        "etat": {"type": "string", "enum": [e.value for e in EtatTache]},
                        "raison": {"type": "string", "description": "Required for `blocked` and `abandoned`."},
                        "preuve": {"type": "string",
                                   "description": "Required when an item becomes `done`: the check that proved it."},
                    },
                    "required": ["titre", "etat"],
                },
            },
        },
        "required": ["taches"],
    },
    alias={alias: "taches" for alias in ("todos", "tasks", "liste", "plan", "items")},
)


def _verifier_transitions(avant: list[Tache], apres: list[Tache]) -> None:
    """Refuse une liste inchangée (boucle) et un passage à `done` sans preuve."""
    if avant and [(t.titre, t.etat) for t in avant] == [(t.titre, t.etat) for t in apres]:
        raise EchecOutil(
            "Failed: the list is unchanged. Call `todo_write` only when an item CHANGES. If everything is "
            "done, write your final answer to the user now, without another call.")
    deja_faites = {t.titre for t in avant if t.etat == EtatTache.DONE}
    sans_preuve = [t.titre for t in apres
                   if t.etat == EtatTache.DONE and t.titre not in deja_faites and not t.preuve.strip()]
    if sans_preuve:
        raise EchecOutil(
            f"Failed: {sans_preuve} set to `done` without `evidence`. Give the check that proves it (command "
            "and result). If you have not run it yet, keep the item `in_progress` and do it.")


def _lire(arguments: dict[str, Any]) -> list[Tache]:
    brut = DESCRIPTION.normaliser(arguments).get("taches")
    if isinstance(brut, str):
        try:
            brut = json.loads(brut)
        except json.JSONDecodeError as exc:
            raise EchecOutil(f"Failed: `tasks` is not readable as a JSON list ({exc}).") from exc
    if not isinstance(brut, list) or len(brut) > TACHES_MAX:
        raise EchecOutil(f"Failed: `tasks` expects the COMPLETE list of tasks ({TACHES_MAX} at most).")
    try:
        taches = [Tache.model_validate(t) for t in brut]
    except ValidationError as exc:
        raise EchecOutil(f"Failed: invalid task — {exc.errors()[0]['msg']}. Allowed statuses: "
                         f"{', '.join(e.value for e in EtatTache)}.") from exc
    sans_raison = [t.titre for t in taches if t.etat in _EXIGE_RAISON and not t.raison.strip()]
    if sans_raison:
        raise EchecOutil(f"Failed: `reason` is required for blocked or abandoned tasks: {sans_raison}.")
    return taches


def rendre(taches: list[Tache]) -> str:
    faites = sum(t.etat == EtatTache.DONE for t in taches)
    lignes = [f"{_CASE[t.etat]} {t.titre}" + (f" — {t.raison}" if t.raison else "")
              + (f" — evidence: {t.preuve}" if t.preuve and t.etat == EtatTache.DONE else "") for t in taches]
    return f"Tasks ({faites}/{len(taches)} done):\n" + "\n".join(lignes)


async def _executer(arguments: dict[str, Any], contexte: ContexteExecution) -> str:
    taches = _lire(arguments)
    _verifier_transitions(_LISTES.get(contexte.conversation_id, []), taches)
    _LISTES[contexte.conversation_id] = taches
    en_cours = sum(t.etat == EtatTache.IN_PROGRESS for t in taches)
    logger.info("Tâches de {} : {} dont {} ouverte(s).", contexte.conversation_id, len(taches),
                len(taches_ouvertes(contexte.conversation_id)))
    avis = "\nNote: only one task in_progress at a time." if en_cours > 1 else ""
    return rendre(taches) + avis


def taches_ouvertes(conversation_id: str) -> list[str]:
    """Titres des tâches encore à faire ou en cours pour cette conversation."""
    return [t.titre for t in _LISTES.get(conversation_id, []) if t.etat in OUVERTS]


def taches_detaillees(conversation_id: str) -> list[dict[str, str]]:
    """La liste telle que l'interface l'affiche en direct : titre et état de chaque tâche."""
    return [{"titre": t.titre, "etat": t.etat.value} for t in _LISTES.get(conversation_id, [])]


def liste_taches(conversation_id: str) -> str:
    """La liste rendue telle que le modèle l'a vue, ou chaîne vide : réinjectée dans un résumé de compaction."""
    taches = _LISTES.get(conversation_id)
    return rendre(taches) if taches else ""


OUTIL = Outil(description=DESCRIPTION, executer=_executer)

__all__ = [
    "OUTIL", "TACHES_MAX", "EtatTache", "Tache", "liste_taches", "rendre", "taches_detaillees", "taches_ouvertes",
]
