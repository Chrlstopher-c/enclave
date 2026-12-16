"""Le bloc que la maison ajoute au prompt système : instructions, index de mémoire, skills, awareness.

Tout y est BORNÉ : ce bloc est relu à chaque tour. Le détail (corps d'un skill, d'un souvenir,
AWARENESS.md) n'y entre jamais — le modèle le lit à la demande, par section, avec ses outils.
"""

from __future__ import annotations

from pathlib import Path

from backend.agent.catalogue import Entree, _entree, memoire, methodes, skills
from backend.agent.maison import SYSTEME, lire_texte, racine

SYSTEME_MAX_CARACTERES = 6_000

# Raccourci le 2026-11-25 (refonte du harnais) : l'ancien mode d'emploi doublait AWARENESS et le socle.
_MODE_D_EMPLOI = """YOUR HOME `~agent/` (persistent between conversations). It is reached with the FILE tools only — the
shell does not see it.
- `~agent/AWARENESS.md`: every capability you have (tools, MCP servers, skills, APIs). Long: search it or read
  one section, when you wonder whether something exists.
- METHODS below: proven ways to do common work. Before a step of a listed kind, read that method once.
- SKILLS: procedures; when a task matches one, read its SKILL.md first.
- MEMORY: one fact per file in `~agent/memoire/<name>.md` (header `---` / `name:` / `description:` / `---`):
  preferences, decisions and why, pitfalls and fixes — what a future conversation needs. Memory serves the
  current request only; never bring up a past subject the user did not mention.
- You may write only under `~agent/memoire/`, `~agent/skills/` and `~agent/notes/`."""

# Ajouté le 2026-12-15 (session « Salut », 41 lectures par fenêtres d'un results.json, tour fini sans réponse).
_CONSIGNES_DE_TRAVAIL = """WORKING RULES:
- A large data file (JSON, CSV, logs: hundreds of lines) is queried, never read in windows: use `jq` or
  `python3 -c` (via `executer_commande`) for counts, filters and a few records. `lire_fichier` on it returns a structure preview.
- If a request is ambiguous about a machine or a target (« ping the laptop »), ask ONE question before exploring the
  network or installing anything.
- The current project is the folder of this conversation. Memories about other projects are not the current
  context: do not name them as the current project.
- `/tmp` is in RAM: never create a venv, `node_modules`, a model or any big file there (it froze the machine on
  2026-12-15). Put them in the project folder (`.venv`, `node_modules`) and keep `/tmp` for small scratch files.
- A long command (server, install, build, long test, download) starts in the background: `executer_commande` with
  `en_fond: true`, or `serveur_fond` for a server. Do other work, then read its output (`serveur_fond` logs), check it
  is finished (`list`) and stop it (`stop`) by its id. Never sit and wait on it; past 60 s a command goes to the
  background by itself anyway.
- Always end with a written answer after your actions: what you found or did, in the user's language."""


def _liste(titre: str, entrees: list[Entree], vide: str) -> str:
    if not entrees:
        return f"{titre}\n  ({vide})"
    return f"{titre}\n" + "\n".join(f"- {e.nom} — {e.description[:110]} ({e.chemin})" for e in entrees)


DESCRIPTION_SKILL_MAX = 120
PART_CONTEXTE_SKILLS = 0.01
# Borne basse prudente pour passer du budget en jetons à un budget en caractères : le tokenizer n'est pas disponible
# ici, et un budget qui déborde coûte plus qu'une liste un peu courte.
CARACTERES_PAR_JETON = 3


def _date_modification(fichier: Path) -> float:
    try:
        return fichier.stat().st_mtime
    except OSError:
        return 0.0


def _skills_recents(contexte_tokens: int) -> str:
    """Skills, les plus récemment modifiés d'abord, tant que la liste tient dans 1 % du contexte (conception § 2.4).

    Description coupée à 120 caractères (contrat). Les skills qui ne tiennent pas sont comptés, jamais cachés.
    """
    base = racine()
    fichiers = sorted((base / "skills").glob("*/SKILL.md"), key=_date_modification, reverse=True)
    budget = int(contexte_tokens * PART_CONTEXTE_SKILLS * CARACTERES_PAR_JETON)
    lignes: list[str] = []
    utilises = 0
    for fichier in fichiers:
        entree = _entree(fichier, base, fichier.parent.name)
        if entree is None:
            continue
        ligne = f"- {entree.nom} — {entree.description[:DESCRIPTION_SKILL_MAX]} ({entree.chemin})"
        if utilises + len(ligne) + 1 > budget:
            break
        lignes.append(ligne)
        utilises += len(ligne) + 1
    titre = "SKILLS available:"
    if not fichiers:
        return f"{titre}\n  (none yet)"
    reste = len(fichiers) - len(lignes)
    suite = [f"({reste} more in `~agent/skills/`: list that folder to see them.)"] if reste else []
    return "\n".join([titre, *lignes, *suite])


def _memoire_pertinente(projet: str | None) -> str:
    """Index de mémoire ; en mode projet, seulement les souvenirs qui nomment ce projet (2026-11-25 : six souvenirs
    hors sujet — wifi, worm… — étaient relus à chaque tour d'un projet neuf)."""
    entrees = memoire()
    if not projet:
        return _liste("MEMORY index:", entrees, "empty")
    cle = projet.lower()
    lies = [e for e in entrees if cle in f"{e.nom} {e.description}".lower()]
    autres = len(entrees) - len(lies)
    texte = _liste(f"MEMORY about « {projet} »:", lies, "none")
    return texte + (f"\n({autres} other memories in `~agent/memoire/`: search them only if needed.)" if autres else "")


_SANS_FICHIERS = """YOUR MEMORY (facts kept between conversations, shown for context only):
In this conversation you have no file tools: you cannot open your home, your methods or your skills. Use the
memory index below only to understand the user; never offer work that needs tools you do not have here."""


def bloc_socle(fichiers: bool = True, projet: str | None = None, contexte_tokens: int | None = None) -> str:
    """Bloc à ajouter au socle d'outils.

    `contexte_tokens` (mode réel) : la liste des skills suit l'usage récent et le budget de 1 % du contexte, au lieu
    de la liste par nom bornée à 40 du mode atelier, qui reste inchangée.

    `fichiers` faux (profil sans outils de fichiers, ex. « Conversation ») : seuls l'index de mémoire et les
    consignes restent. Le mode d'emploi, les méthodes et les skills supposent de lire des fichiers ; les lui
    décrire lui faisait annoncer des capacités absentes de la conversation (constaté le 2026-11-13).
    """
    systeme = lire_texte(SYSTEME, SYSTEME_MAX_CARACTERES).strip()
    if fichiers:
        parties = [_MODE_D_EMPLOI, _CONSIGNES_DE_TRAVAIL,
                   _liste("METHODS (read before the matching step):", methodes(), "none"),
                   _liste("SKILLS available:", skills(), "none yet") if contexte_tokens is None
                   else _skills_recents(contexte_tokens),
                   _memoire_pertinente(projet)]
    else:
        parties = [_SANS_FICHIERS, _liste("MEMORY index:", memoire(), "empty")]
    if systeme:
        parties.append(f"STANDING INSTRUCTIONS from the user (~agent/{SYSTEME}) — follow them:\n{systeme}")
    return "\n\n".join(parties)


__all__ = ["SYSTEME_MAX_CARACTERES", "bloc_socle"]
