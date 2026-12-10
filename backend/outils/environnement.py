"""Bloc d'environnement du mode projet : où l'agent se trouve et ce que contient son dossier.

Constaté le 2026-11-10 : six appels (`ls`, `pwd`, `ls ./tui-test`…) pour apprendre ce que le harnais
savait déjà. Les harnais d'agents courants donnent ce bloc d'emblée ; l'agent démarre « dans son corps ».
L'arborescence est triée et bornée : stable d'un message à l'autre tant que le projet ne bouge pas,
pour ne pas casser le cache de préfixe du moteur.
"""

from __future__ import annotations

import os
from pathlib import Path

from loguru import logger

from backend.outils.explorer_bac import DOSSIERS_IGNORES

ENTREES_MAX = 40
# Matériel de l'hôte confié à l'atelier (antenne Wi-Fi, docker/wifi) : une information sur l'environnement,
# pas un outil — l'agent s'en sert par le shell comme de n'importe quelle commande. Décrit dans le .env.
VARIABLE_MATERIEL = "ECHOHUB_ATELIER_MATERIEL"

# Ce que contient l'image de l'atelier (atelier/Dockerfile) — à garder ALIGNÉ avec elle. Audit du 2026-11-25 : le modèle
# ignorait ce qui était installé (pnpm exigé mais absent, versions inconnues) et le découvrait par essais ratés.
ATELIER = ("System: Ubuntu 24.04 container, you are root, network on. Installed: Python 3.12 (venv, pip, uv), Node 22 "
           "(npm, pnpm), Bun, gcc/cmake, Rust (cargo), Go, sqlite3, redis-server, ruff, pytest, ripgrep, jq; "
           "helper commands `verifier <files>` (lint + structure check) and `doc <package>` (installed API).\n"
           # 2026-11-25 (agar-io) : « Playwright » était annoncé dans le shell, où il n'existe pas ; le navigateur est le
           # serveur MCP `playwright` (conteneur echohub-navigateur), que l'agent n'a jamais ouvert : 3 allers-retours
           # de Chris pour une page blanche, des fichiers 404 et un bouton sans effet.
           "Browser: none in the shell. To check a web page like a user, find the MCP tools with `chercher_outil` "
           "(« mcp »), then server `playwright`: browser_navigate to http://echohub-atelier:<port>, "
           "browser_snapshot, browser_click/browser_type, browser_console_messages.\n"
           "Servers: listen on 0.0.0.0, port above 1023 except 8080/8090; the user opens them from the « Aperçu » "
           "panel or from the LAN ports below. Commands time out (you set it); after 60 s they continue in the background.")


def ligne_apps_lan() -> str:
    """Ports de l'atelier joignables depuis le réseau local de l'utilisateur (ECHOHUB_APPS_AGENT), ou vide."""
    paires = [p.split(":", 1) for p in os.environ.get("ECHOHUB_APPS_AGENT", "").split() if ":" in p]
    if not paires:
        return ""
    hote = os.environ.get("ECHOHUB_ADRESSE_LAN", "").strip() or "<the user's machine>"
    liens = ", ".join(f"{atelier} → http://{hote}:{tour}" for tour, atelier in paires)
    return (f"LAN access: an app listening on one of these ports opens from the user's other devices: {liens}. "
            "Use one of them for an app the user will open, and give that URL in your report. The user reaches it "
            "through ANOTHER port: in browser code build every URL from `location` (`ws://${location.host}/ws`, "
            "relative `/api/…`), never a hard-coded host or port.")


def ligne_materiel() -> str:
    """« Hardware: … » si un matériel est déclaré, sinon vide."""
    texte = os.environ.get(VARIABLE_MATERIEL, "").strip()
    return f"Hardware available in your shell: {texte}" if texte else ""


def bloc_materiel() -> str:
    """Bloc `<env>` réduit au matériel, pour une conversation sans projet."""
    ligne = ligne_materiel()
    return f"<env>\n{ligne}\n</env>" if ligne else ""


def _entrees(dossier: Path, profondeur: int) -> list[str]:
    lignes: list[str] = []
    for chemin in sorted(dossier.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if chemin.name.startswith(".") and chemin.name not in (".env.example", ".gitignore"):
            continue
        if chemin.is_dir():
            if chemin.name in DOSSIERS_IGNORES or chemin.name.endswith("venv"):
                continue
            lignes.append(f"{chemin.name}/")
            if profondeur > 1:
                lignes.extend(f"  {ligne}" for ligne in _entrees(chemin, profondeur - 1))
        else:
            lignes.append(chemin.name)
    return lignes


def bloc_environnement(racine: Path, projet: str) -> str:
    """Dossier courant + arborescence sur deux niveaux ; vide si le dossier est illisible."""
    try:
        lignes = _entrees(racine, 2)
    except OSError as exc:
        logger.warning("Arborescence du projet {} illisible : {}", projet, exc)
        return ""
    reste = len(lignes) - ENTREES_MAX
    arbre = "\n".join(lignes[:ENTREES_MAX]) or "(empty folder)"
    if reste > 0:
        arbre += f"\n… {reste} more (use list_files)"
    materiel = "\n".join(ligne for ligne in (ligne_apps_lan(), ligne_materiel()) if ligne)
    return (f"<env>\nWorking directory: /projets/{projet} (already the shell's cwd; use relative paths)\n"
            f"Scratch space: /tmp\n{ATELIER}\n{materiel + chr(10) if materiel else ''}Files:\n{arbre}\n</env>")


__all__ = ["bloc_environnement", "bloc_materiel", "ligne_materiel"]
