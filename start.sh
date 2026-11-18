#!/usr/bin/env bash
# EchoHub v2 — démarrage complet.
#
#   ./start.sh            pile Docker complète + services utilisateur, puis adresses utiles
#   ./start.sh --docker   identique à ./start.sh (conservé pour les anciennes notes)
#   ./start.sh --natif    mode natif : uvicorn + serveur Vite, rechargement à chaud
#
# Le mode par défaut démarre le démon Docker s'il est arrêté, tous les conteneurs du projet
# (SearXNG compris, sans redémarrage au boot) et les services utilisateur echohub-resumeur et
# echohub-wifi-atelier. Le mode natif ne compile pas llama-cpp-python pour CUDA : c'est le rôle de
# l'image Docker. Il sert au développement de l'interface et de la logique, pas à mesurer le GPU.
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGS="$RACINE/logs"
MODE="docker"
SERVICES_UTILISATEUR=(echohub-resumeur.service echohub-wifi-atelier.service)

journal() { echo "[start] $*"; }
echec()   { echo "[start] ERREUR : $*" >&2; exit 1; }

charger_env() {
    [ -f "$RACINE/.env" ] || return 0
    set -a
    # shellcheck disable=SC1091
    . "$RACINE/.env"
    set +a
    journal ".env chargé"
}

# Valeur d'une clé du .env, lue sans le sourcer (le `$$` du hash d'auth y deviendrait un PID).
lire_env() {
    local valeur
    valeur="$(grep -E "^$1=" "$RACINE/.env" 2>/dev/null | tail -1 | cut -d= -f2-)" || true
    valeur="${valeur%\"}"; valeur="${valeur#\"}"
    printf '%s' "$valeur"
}

# Les journaux sont remis à zéro à chaque démarrage : un fichier de log qui s'accumule sur
# plusieurs sessions ne permet plus de dire quelle exécution a produit quelle erreur.
reinitialiser_logs() {
    mkdir -p "$LOGS"
    : > "$LOGS/backend.log"
    : > "$LOGS/frontend.log"
    : > "$LOGS/atelier.log"
    journal "journaux remis à zéro dans $LOGS"
}

# Un PID encore vivant signifie une instance déjà lancée : démarrer par-dessus donnerait deux
# processus sur le même port et un fichier de PID mensonger.
verifier_libre() {
    local fichier="$LOGS/$1.pid"
    [ -f "$fichier" ] || return 0
    local pid
    pid="$(cat "$fichier")"
    if kill -0 "$pid" 2>/dev/null; then
        echec "$1 tourne déjà (PID $pid) — lancer ./stop.sh --natif d'abord"
    fi
    rm -f "$fichier"
}

# Le venv est en layout POSIX ou Windows selon la machine : on ne devine pas, on regarde.
python_venv() {
    if [ -x "$RACINE/backend/.venv/bin/python" ]; then
        echo "$RACINE/backend/.venv/bin/python"
    elif [ -x "$RACINE/backend/.venv/Scripts/python.exe" ]; then
        echo "$RACINE/backend/.venv/Scripts/python.exe"
    fi
}

preparer_backend() {
    if [ -z "$(python_venv)" ]; then
        journal "création du venv backend"
        python3 -m venv "$RACINE/backend/.venv" || echec "création du venv impossible"
    fi
    local py
    py="$(python_venv)"
    [ -n "$py" ] || echec "interpréteur du venv introuvable après création"
    "$py" -m pip install --quiet --upgrade pip \
        || echec "mise à jour de pip impossible"
    "$py" -m pip install --quiet -r "$RACINE/backend/requirements.txt" \
        || echec "installation des dépendances backend impossible"
    journal "dépendances backend à jour"
}

preparer_frontend() {
    command -v bun >/dev/null 2>&1 || echec "bun introuvable — https://bun.sh"
    [ -d "$RACINE/frontend/node_modules" ] && return 0
    journal "installation des dépendances frontend"
    (cd "$RACINE/frontend" && bun install) || echec "bun install a échoué"
}

# Attente bornée : 60 tentatives d'une seconde. Sans borne, un backend qui ne démarre jamais
# ferait tourner ce script indéfiniment sans rien dire.
attendre_api() {
    local port="$1" i
    for i in $(seq 1 60); do
        if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
            journal "API disponible sur 127.0.0.1:$port (après ${i}s)"
            return 0
        fi
        sleep 1
    done
    journal "AVERTISSEMENT : API muette après 60s — voir $LOGS/backend.log"
}

# Mode natif : les commandes du modèle s'exécutent quand même dans le conteneur atelier, publié sur
# 127.0.0.1. Sans lui, les outils d'exécution rendent un repli « atelier indisponible ». Non fatal :
# l'application reste utilisable sans exécution.
demarrer_atelier() {
    case "${ATELIER_URL:-}" in
        http://127.0.0.1:*|http://localhost:*) ;;
        *) return 0 ;;
    esac
    if ! command -v docker >/dev/null 2>&1; then
        journal "AVERTISSEMENT : docker absent — atelier d'exécution non démarré"
        return 0
    fi
    [ -z "${ECHOHUB_PROJETS_HOTE:-}" ] || mkdir -p "$ECHOHUB_PROJETS_HOTE"
    [ -z "${ECHOHUB_ATELIERS_HOTE:-}" ] || mkdir -p "$ECHOHUB_ATELIERS_HOTE"
    if (cd "$RACINE" && docker compose up -d --build echohub-atelier >>"$LOGS/atelier.log" 2>&1); then
        journal "atelier d'exécution démarré ($ATELIER_URL)"
    else
        journal "AVERTISSEMENT : atelier non démarré — voir $LOGS/atelier.log"
    fi
}

demarrer_natif() {
    # Distincts des défauts v1 (37821/37822) : les deux versions peuvent tourner en même temps
    # sur le même hôte sans se disputer un port (mesuré : bind KO côté v2, servi par la v1).
    local port_api="${ECHOHUB_PORT_API:-37921}" port_front="${ECHOHUB_PORT_FRONT_DEV:-37922}"
    verifier_libre backend
    verifier_libre frontend
    preparer_backend
    preparer_frontend

    local py
    py="$(python_venv)"
    journal "backend sur 127.0.0.1:$port_api"
    # `set -m` (job control) fait de chaque commande lancée en arrière-plan le MENEUR de son
    # propre groupe de processus — $! capture alors ce meneur, PGID compris, et stop.sh peut
    # cibler le groupe entier (kill sur -PID). Testé et écarté : `setsid CMD &` sans job control
    # ne suffit pas — util-linux fait forker setsid(1) en interne quand l'appelant est déjà
    # meneur de groupe, et $! capture alors le PARENT de ce fork (qui attend l'enfant), jamais
    # le vrai meneur du nouveau groupe ; le `kill -PID` qui suit ne trouve personne à tuer, et
    # le reloader continue d'écouter. Sans job control : $! ne désigne que le reloader d'uvicorn ;
    # son worker enfant (--reload en lance un second) survit à un arrêt normal, port toujours en
    # écoute — mesuré.
    (set -m; cd "$RACINE" && PYTHONPATH="$RACINE" "$py" -m uvicorn backend.main:app \
        --host 127.0.0.1 --port "$port_api" --reload \
        --reload-dir backend --reload-exclude '*/tests/*' >>"$LOGS/backend.log" 2>&1 &
        echo $! > "$LOGS/backend.pid")

    journal "frontend sur 127.0.0.1:$port_front"
    # Même raison côté frontend : `bun run dev` spawn node/vite/esbuild comme processus enfants,
    # que $! seul ne capture jamais sans job control.
    (set -m; cd "$RACINE/frontend" && bun run dev --port "$port_front" >>"$LOGS/frontend.log" 2>&1 &
        echo $! > "$LOGS/frontend.pid")

    attendre_api "$port_api"
    journal "interface : http://127.0.0.1:$port_front"
}

# Le démon Docker est démarré s'il dort ; sudo -n : jamais de mot de passe demandé, un échec est
# une erreur claire plutôt qu'un script bloqué.
demarrer_docker_demon() {
    command -v docker >/dev/null 2>&1 || echec "docker introuvable"
    if systemctl is-active --quiet docker; then
        journal "démon docker actif"
        return 0
    fi
    journal "démon docker arrêté : démarrage"
    sudo -n systemctl start docker || echec "impossible de démarrer docker (sudo -n refusé ou échec)"
    systemctl is-active --quiet docker || echec "docker toujours inactif après démarrage"
}

# Services utilisateur liés à EchoHub. Non fatal : la pile Docker reste utilisable sans eux.
demarrer_services_utilisateur() {
    local svc
    for svc in "${SERVICES_UTILISATEUR[@]}"; do
        if systemctl --user is-active --quiet "$svc"; then
            journal "$svc actif"
        elif systemctl --user start "$svc" && systemctl --user is-active --quiet "$svc"; then
            journal "$svc démarré"
        else
            journal "AVERTISSEMENT : $svc non démarré (systemctl --user status $svc)"
        fi
    done
}

# Les adresses sont lues dans le .env (ports par défaut du compose sinon). Les journaux de chaque
# service restent dans logs/ et dans `docker compose logs`.
afficher_adresses() {
    local web api searxng
    web="$(lire_env ECHOHUB_PORT_WEB)";     web="${web:-37920}"
    api="$(lire_env ECHOHUB_PORT_API)";     api="${api:-37921}"
    searxng="$(lire_env SEARXNG_PORT_HOTE)"; searxng="${searxng:-37925}"
    echo "[start] ---- adresses utiles ----"
    echo "[start]   interface web      : http://127.0.0.1:$web"
    echo "[start]   API (débogage)     : http://127.0.0.1:$api"
    echo "[start]   SearXNG            : http://127.0.0.1:$searxng"
    echo "[start]   journaux           : docker compose logs -f echohub   (dans $LOGS/compose.log)"
}

demarrer_docker() {
    demarrer_docker_demon
    mkdir -p "$LOGS"
    : > "$LOGS/compose.log"
    : > "$LOGS/frontend-build.log"
    # Le major de nvidia-uvm change d'un boot à l'autre et le spec CDI le fige : sans cette
    # garde, CUDA meurt dans le conteneur après un reboot (docker/cdi/README.md).
    local recreer=""
    if [ -x /usr/local/sbin/echohub-cdi-regenerer ]; then
        # Sans terminal (lancement depuis Atrium), sudo ne peut pas demander le mot de passe : le
        # script tourne alors sans droits. Il lit /proc/devices et le spec (lisibles par tous) et
        # rend 0 si le spec est à jour ; seule une régénération réelle exige root.
        if [ -t 0 ]; then
            sudo /usr/local/sbin/echohub-cdi-regenerer && true
        else
            /usr/local/sbin/echohub-cdi-regenerer && true
        fi
        case $? in
            0) ;;
            3) recreer="--force-recreate" ;;
            *) echec "spec CDI à régénérer (tour redémarrée ?) : lancer une fois ./start.sh dans un terminal de la tour" ;;
        esac
    else
        journal "AVERTISSEMENT : echohub-cdi-regenerer absent — voir docker/cdi/README.md"
    fi
    # Le conteneur sert `frontend/dist` de l'hôte (monté) : sans ce build, il servait un dist figé
    # d'avant les derniers changements de l'interface (panneau Fichiers absent, 2026-10-02).
    journal "construction de l'interface (frontend/dist)"
    (cd "$RACINE/frontend" && bun run build >>"$LOGS/frontend-build.log" 2>&1) || echec "build du frontend en échec (logs/frontend-build.log)"
    # Le backend est MONTÉ dans le conteneur : un changement de code ne demande qu'un redémarrage.
    # Reconstruire l'image à chaque lancement relançait la compilation CUDA dès que le cache de build
    # avait été purgé (2026-11-10, lancement depuis Atrium) : elle n'est faite que si l'image manque,
    # ou sur demande (ECHOHUB_RECONSTRUIRE=1).
    local construire=""
    if [ "${ECHOHUB_RECONSTRUIRE:-0}" = "1" ] || ! docker image inspect echohub:v2 >/dev/null 2>&1; then
        construire="--build"
        journal "construction de l'image (compilation CUDA, longue)"
    fi
    journal "démarrage de tous les conteneurs du projet (SearXNG compris)"
    (cd "$RACINE" && docker compose up -d $construire $recreer >>"$LOGS/compose.log" 2>&1) \
        || echec "docker compose up a échoué (logs/compose.log)"
    # Strata (Qwen3.8-Flash-Next) vit sur l'hôte : lancé à vide, le backend le charge à la demande.
    "$RACINE/docker/strata-hote.sh" demarrer || journal "AVERTISSEMENT : Strata non démarré (logs/strata.log)"
    demarrer_services_utilisateur
    afficher_adresses
}

case "${1:-}" in
    --docker|"") MODE="docker" ;;
    --natif) MODE="natif" ;;
    --help|-h) sed -n '2,11p' "$0"; exit 0 ;;
    *) echec "option inconnue : $1" ;;
esac

# En Docker, compose lit le `.env` lui-même : le sourcer ici transformait `$$` en PID dans
# ECHOHUB_AUTH_HASH, et la variable exportée primait sur le fichier — auth et relais mobile cassés.
if [ "$MODE" = "docker" ]; then
    demarrer_docker
else
    charger_env
    reinitialiser_logs
    demarrer_natif
fi
