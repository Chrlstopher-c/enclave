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
# Session locale confinée (Noctis) : mêmes sorties distantes que la garde de Noctis (`confinement-commande.ts`).
_SORTANT_CONFINE = re.compile(
    r"(?:^|[;&|(`])\s*(?:ssh|scp|sftp|rsync|nc|ncat|telnet|ftp|docker|kubectl|sudo"
    r"|git\s+(?:push|remote\s+add))\b"
)
# `socket` et `subprocess` ne sont un canal distant que s'ils servent à ssh ou scp.
_IMPORT_CANAL = re.compile(r"\b(?:import|from)\s+(?:socket|subprocess)\b")
_MOT_DISTANT_PYTHON = re.compile(r"\b(?:ssh|scp)\b")
# Web public permis ; une adresse interne (nos machines, nos services) refusée, sauf l'atelier (décision de Chris,
# 12/12/2026 06:17 puis 06:19).
_COMMANDE_WEB = re.compile(r"\b(?:curl|wget)\b")
_CLIENT_WEB_PYTHON = re.compile(r"\b(?:requests|urllib|http\.client|httpx|aiohttp|curl|wget)\b")
_URL_TEXTE = re.compile(r"\b[a-z][a-z0-9+.-]*://([^\s/'\"`<>)|;&?#]+)", re.IGNORECASE)
_HOTE_PORT_NU = re.compile(r"(?:^|[\s'\"(=])((?:\[[0-9a-f:]+\]|[a-z0-9][\w.-]*):\d+)(?=[\s/'\"`)|;&]|$)", re.IGNORECASE)
_IPV4 = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
HOTE_ATELIER = "echohub-atelier"
RAISON_INTERNE = "adresse interne : nos machines et services sont hors de portée"
RAISON_RESEAU = "commande distante interdite dans une session locale (ssh, scp, git push, nc)"
RAISON_RESEAU_PYTHON = "code distant interdit dans une session locale (ssh, scp)"


def _ipv4_interne(h: str) -> bool:
    m = _IPV4.match(h)
    if m is None:
        return False
    a, b = int(m.group(1)), int(m.group(2))
    return a in (0, 10, 127) or (a == 169 and b == 254) or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def hote_interne(hote: str) -> bool:
    """Vrai si l'hôte est une machine ou un service interne : boucle locale, réseau privé, nom sans point, `.local`."""
    h = hote.lower().strip("[]")
    if h == HOTE_ATELIER:
        return False
    if ":" in h:
        return h in ("::1", "::") or h.startswith(("fc", "fd", "fe8", "fe9", "fea", "feb"))
    if h in ("localhost", "host.docker.internal") or h.endswith((".local", ".internal")):
        return True
    return _ipv4_interne(h) or "." not in h


def _hote_de_autorite(autorite: str) -> str:
    sans_identifiants = autorite.rsplit("@", 1)[-1]
    if sans_identifiants.startswith("["):
        return sans_identifiants[: sans_identifiants.find("]") + 1]
    return sans_identifiants.split(":")[0]


def _hotes_vises(texte: str, nu: bool) -> list[str]:
    """Hôtes d'une URL `schéma://`, et d'un `hote:port` nu si `nu` (à n'utiliser que pour curl ou wget)."""
    hotes = [_hote_de_autorite(m.group(1)) for m in _URL_TEXTE.finditer(texte)]
    if nu:
        hotes += [re.sub(r":\d+$", "", m.group(1)) for m in _HOTE_PORT_NU.finditer(texte)]
    return hotes


def _vise_interne(texte: str, nu: bool) -> bool:
    return any(hote_interne(h) for h in _hotes_vises(texte, nu))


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
    if confine and _COMMANDE_WEB.search(commande) and _vise_interne(commande, True):
        raise CommandeRefusee(f"Refused by the harness: {RAISON_INTERNE}.")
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
    """Vrai si `code` ouvre un canal distant : socket ou subprocess avec ssh ou scp."""
    return bool(_IMPORT_CANAL.search(code) and _MOT_DISTANT_PYTHON.search(code))


def verifier_code_python(code: str, racine: str, confine: bool = False) -> None:
    """Version allégée pour du Python : chemins littéraux vers un dossier partagé, dossier réservé.

    `confine` : session locale confinée, tout import réseau est refusé.
    """
    if DOSSIER_RESERVE in code:
        raise CommandeRefusee(MESSAGE_RESERVE)
    if confine and _reseau_python(code):
        raise CommandeRefusee(f"Refused by the harness: {RAISON_RESEAU_PYTHON}.")
    if confine and _CLIENT_WEB_PYTHON.search(code) and _vise_interne(code, False):
        raise CommandeRefusee(f"Refused by the harness: {RAISON_INTERNE}.")
    for chemin in _CHEMIN_PYTHON.findall(code):
        if not _dedans(posixpath.normpath(chemin), racine):
            raise CommandeRefusee(_hors_dossier(chemin, racine))


__all__ = ["CommandeRefusee", "hote_interne", "verifier_code_python", "verifier_commande"]
