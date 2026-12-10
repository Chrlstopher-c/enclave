"""Garde-fous des commandes du modèle — refuser AVANT exécution ce qui n'a rien à faire dans un atelier.

Ce n'est pas un bac à sable : la frontière dure reste celle du conteneur atelier (il ne voit que son
volume et la racine des projets). Ce module est la seconde ligne, lexicale, qui arrête les accidents
plausibles d'un modèle qui travaille vite :

- détruire hors de son dossier (`rm -rf /`, `rm -rf ..`, `cd / && rm -rf usr`) ;
- toucher le dossier d'un AUTRE projet ou d'une autre conversation ;
- agir vers l'extérieur sans l'utilisateur (`git push`, `npm publish`, `ssh`) ;
- tuer l'atelier lui-même (`pkill python`, `kill 1`) ou la machine (`shutdown`, `mkfs`) ;
- effacer les instantanés qui permettent d'annuler son travail (`.echohub`).

Limite assumée : une indirection (`X=/projets; rm -rf $X/autre`) échappe à une analyse lexicale.
Le filet derrière, ce sont les instantanés git pris avant chaque tour et la frontière du conteneur.
"""

from __future__ import annotations

import posixpath
import re
import shlex

DOSSIER_RESERVE = ".echohub"
MESSAGE_RESERVE = ("Refused: `.echohub` holds the harness snapshots, do not write or delete there. Read a saved "
                   "command output with `read_file` (paths under `.echohub/sorties/`) instead.")
# Programmes qui ne font que lire : ils peuvent toucher une sortie gardée, jamais la modifier.
LECTURE = frozenset({"cat", "head", "tail", "grep", "rg", "wc", "less", "more", "file", "stat", "ls", "diff"})
# Racines vues DANS l'atelier : y toucher hors de son propre dossier est refusé.
RACINES_PARTAGEES = ("/projets", "/workspace")
# Hors de son dossier, seul le temporaire peut être détruit.
HORS_DOSSIER_DESTRUCTIBLE = ("/tmp",)
SEPARATEURS = frozenset({";", "&&", "||", "|", "&", "\n", "(", ")"})

_REGLES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(motif), raison) for motif, raison in (
        (r"\bmkfs(\.\w+)?\b", "formatting a filesystem is never allowed in the workshop"),
        (r"\bdd\b[^;&|]*\bof=/dev/", "writing straight to a device; write a file in your folder instead"),
        (r">\s*/dev/(sd|nvme|hd|vd|mmcblk)", "writing straight to a disk; write a file in your folder instead"),
        (r"(^|[;&|(\s])(shutdown|reboot|halt|poweroff)\b", "stopping or rebooting the machine is not yours to do"),
        (r":\s*\(\s*\)\s*\{", "fork bomb"),
        (r"(^|[;&|(\s])(killall|pkill)\b", "killing processes by name would kill the workshop itself; stop your own background "
                                           "process with `background_process` (action stop), or `kill <pid>` on its pid"),
        (r"\bkill\s+(-\w+\s+)*-?1\b", "killing every process or PID 1; kill only the PID of your own process"),
        (r"\bgit\s+push\b", "pushing to a remote repository is the user's job; commit locally and say so"),
        (r"\b(npm|bun|yarn|pnpm|cargo|poetry)\s+publish\b", "publishing a package is the user's job; build it and say so in your answer"),
        (r"\btwine\s+upload\b", "publishing a package is the user's job; build it and say so in your answer"),
        (r"(^|[;&|(\s])(ssh|scp|sftp|rsync\s[^;&|]*:)\s", "connecting to a remote machine is out of scope; work inside the workshop"),
        (r"\bplaywright\s+install\b|\bpuppeteer\b[^;&|]*\binstall\b",
         "installing a browser: one is already connected — use the `playwright` server through "
         "`mcp_call_tool` instead"),
        (r"(^|[;&|(\s])(systemctl|crontab|docker|mount|umount|chroot)\b",
         "administering the host system is out of scope; work inside your folder"),
    )
)

_DRAPEAUX_RECURSIFS = re.compile(r"^-[a-zA-Z]*[rR][a-zA-Z]*$|^--recursive$")
_CIBLES_INTERDITES = frozenset({"/", "/*", "~", "~/", "$HOME", "${HOME}", ".", "./", "*", "./*", ".*", ".."})
_CHEMIN_PYTHON = re.compile(r"""["'](/(?:projets|workspace)(?:/[^"']*)?)["']""")
# Session locale confinée (Noctis) : mêmes sorties réseau que la garde de Noctis (`confinement-commande.ts`).
_SORTANT_CONFINE = re.compile(
    r"(?:^|[;&|(`])\s*(?:ssh|scp|sftp|rsync|curl|wget|nc|ncat|telnet|ftp|docker|kubectl|sudo"
    r"|git\s+(?:push|remote\s+add))\b"
)
# Tout import réseau est refusé en session confinée, même sans `curl` ni `ssh` dans le code.
_IMPORT_RESEAU = re.compile(r"\b(?:import|from)\s+(?:socket|requests|urllib|http\.client|httpx|aiohttp)\b")
# `subprocess` n'est un canal réseau que s'il lance curl, wget ou ssh.
_IMPORT_PROCESSUS = re.compile(r"\b(?:import|from)\s+subprocess\b")
_MOT_RESEAU_PYTHON = re.compile(r"\b(?:ssh|curl|wget)\b")
RAISON_RESEAU = ("commande réseau ou distante interdite dans une session locale ; pour le web, utilise "
                 "web_search ou web_fetch")
RAISON_RESEAU_PYTHON = ("code réseau ou distant interdit dans une session locale ; pour le web, utilise "
                        "web_search ou web_fetch")


class CommandeRefusee(Exception):
    """La commande enfreint un garde-fou. Le message part tel quel au modèle."""


def _jetons(commande: str) -> list[str]:
    lexeur = shlex.shlex(commande, posix=True, punctuation_chars=";&|()")
    lexeur.whitespace_split = True
    lexeur.commenters = ""
    try:
        return list(lexeur)
    except ValueError:
        return commande.split()


def _segments(jetons: list[str]) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    for jeton in jetons:
        if jeton in SEPARATEURS or set(jeton) <= set(";&|()"):
            segments.append([])
        else:
            segments[-1].append(jeton)
    return [s for s in segments if s]


def _hors_dossier(chemin: str, racine: str) -> str:
    """Refus lisible par un 9B (2026-11-10) : l'ancien message lui faisait croire à un bug d'affichage."""
    return (f"Refused: `{chemin}` is outside your project. You are already in {racine} (the shell's "
            "current directory): use `.` or a relative path instead. Outside the project only /tmp is available.")


def _dedans(chemin: str, racine: str) -> bool:
    return chemin == racine or chemin.startswith(racine.rstrip("/") + "/")


def _resoudre(jeton: str, cwd: str) -> str:
    return posixpath.normpath(jeton if jeton.startswith("/") else posixpath.join(cwd, jeton))


def _sortie_gardee(valeur: str, cwd: str, racine: str) -> bool:
    """Le jeton désigne-t-il une sortie gardée (`.echohub/sorties/`), ouverte en lecture seule ?"""
    return _dedans(_resoudre(valeur, cwd), posixpath.join(racine, DOSSIER_RESERVE, "sorties"))


def _verifier_chemin(jeton: str, cwd: str, racine: str, lecture: bool = False) -> None:
    """Un jeton qui désigne un dossier partagé ou remonte au-dessus de la racine doit rester dedans."""
    valeur = jeton.split("=", 1)[1] if jeton.startswith("-") and "=" in jeton else jeton
    if "://" in valeur:
        return
    if DOSSIER_RESERVE in valeur.split("/"):
        if lecture and _sortie_gardee(valeur, cwd, racine):
            return
        raise CommandeRefusee(MESSAGE_RESERVE)
    absolu = valeur.startswith("/")
    partage = absolu and any(_dedans(posixpath.normpath(valeur), r) for r in RACINES_PARTAGEES)
    if (partage or ".." in valeur.split("/")) and not _dedans(_resoudre(valeur, cwd), racine):
        raise CommandeRefusee(_hors_dossier(jeton, racine))


def _verifier_destruction(programme: str, args: list[str], cwd: str, racine: str) -> None:
    recursif = any(_DRAPEAUX_RECURSIFS.match(a) for a in args)
    if programme in ("chmod", "chown") and not recursif:
        return
    for cible in (a for a in args if not a.startswith("-")):
        if cible in _CIBLES_INTERDITES and (recursif or cible in ("/", "/*")):
            raise CommandeRefusee(f"Refused: `{programme} {cible}` would delete a whole folder. Name exactly "
                                  "what you delete instead (e.g. `rm -rf dist`).")
        absolu = _resoudre(cible, cwd)
        if not _dedans(absolu, racine) and not any(_dedans(absolu, t) for t in HORS_DOSSIER_DESTRUCTIBLE):
            raise CommandeRefusee(f"Refused: `{programme}` on `{cible}` ({absolu}) is outside your folder "
                                  f"({racine}). Use a path inside it instead.")


def _programme(segment: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(segment) and (re.match(r"^[A-Za-z_]\w*=", segment[i]) or segment[i] in ("sudo", "env", "nohup",
                                                                                           "time", "exec")):
        i += 1
    if i >= len(segment):
        return "", []
    return posixpath.basename(segment[i]), segment[i + 1:]


def verifier_commande(commande: str, racine: str, confine: bool = False) -> None:
    """Lève `CommandeRefusee` si `commande`, lancée dans `racine` (chemin vu de l'atelier), enfreint un garde-fou.

    `confine` : session locale confinée, les sorties réseau sont refusées aussi.
    """
    for motif, raison in _REGLES:
        if motif.search(commande):
            raise CommandeRefusee(f"Refused by the harness: {raison}.")
    if confine and _SORTANT_CONFINE.search(commande):
        raise CommandeRefusee(f"Refused by the harness: {RAISON_RESEAU}.")
    cwd = racine
    if DOSSIER_RESERVE in commande and re.search(r">|\btee\b", commande):
        raise CommandeRefusee(MESSAGE_RESERVE)
    for segment in _segments(_jetons(commande)):
        programme, args = _programme(segment)
        for jeton in args:
            _verifier_chemin(jeton, cwd, racine, lecture=programme in LECTURE)
        if programme == "cd":
            cwd = _resoudre(args[0], cwd) if args and not args[0].startswith("-") else "/root"
        elif programme in ("rm", "rmdir", "shred", "chmod", "chown", "unlink"):
            _verifier_destruction(programme, args, cwd, racine)


def _reseau_python(code: str) -> bool:
    """Vrai si `code` importe un module réseau, ou lance un programme réseau via `subprocess`."""
    return bool(_IMPORT_RESEAU.search(code)) or bool(_IMPORT_PROCESSUS.search(code) and _MOT_RESEAU_PYTHON.search(code))


def verifier_code_python(code: str, racine: str, confine: bool = False) -> None:
    """Version allégée pour du Python : chemins littéraux vers un dossier partagé, dossier réservé.

    `confine` : session locale confinée, tout import réseau est refusé.
    """
    if DOSSIER_RESERVE in code:
        raise CommandeRefusee(MESSAGE_RESERVE)
    if confine and _reseau_python(code):
        raise CommandeRefusee(f"Refused by the harness: {RAISON_RESEAU_PYTHON}.")
    for chemin in _CHEMIN_PYTHON.findall(code):
        if not _dedans(posixpath.normpath(chemin), racine):
            raise CommandeRefusee(_hors_dossier(chemin, racine))


__all__ = ["CommandeRefusee", "verifier_code_python", "verifier_commande"]
