"""Le bloc que la maison ajoute au prompt système : instructions, index de mémoire, skills, awareness.

Tout y est BORNÉ : ce bloc est relu à chaque tour. Le détail (corps d'un skill, d'un souvenir,
AWARENESS.md) n'y entre jamais — le modèle le lit à la demande, par section, avec ses outils.
"""

from __future__ import annotations

from backend.agent.catalogue import Entree, memoire, methodes, skills
from backend.agent.maison import SYSTEME, lire_texte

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


def _liste(titre: str, entrees: list[Entree], vide: str) -> str:
    if not entrees:
        return f"{titre}\n  ({vide})"
    return f"{titre}\n" + "\n".join(f"- {e.nom} — {e.description[:110]} ({e.chemin})" for e in entrees)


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


def bloc_socle(fichiers: bool = True, projet: str | None = None) -> str:
    """Bloc à ajouter au socle d'outils.

    `fichiers` faux (profil sans outils de fichiers, ex. « Conversation ») : seuls l'index de mémoire et les
    consignes restent. Le mode d'emploi, les méthodes et les skills supposent de lire des fichiers ; les lui
    décrire lui faisait annoncer des capacités absentes de la conversation (constaté le 2026-11-13).
    """
    systeme = lire_texte(SYSTEME, SYSTEME_MAX_CARACTERES).strip()
    if fichiers:
        parties = [_MODE_D_EMPLOI,
                   _liste("METHODS (read before the matching step):", methodes(), "none"),
                   _liste("SKILLS available:", skills(), "none yet"),
                   _memoire_pertinente(projet)]
    else:
        parties = [_SANS_FICHIERS, _liste("MEMORY index:", memoire(), "empty")]
    if systeme:
        parties.append(f"STANDING INSTRUCTIONS from the user (~agent/{SYSTEME}) — follow them:\n{systeme}")
    return "\n\n".join(parties)


__all__ = ["SYSTEME_MAX_CARACTERES", "bloc_socle"]
