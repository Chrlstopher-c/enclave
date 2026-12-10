# STATE — EchoHub v2

## CyberTiel chargé (2026-11-27 soir)
- Demande de Chris : un 35B MoE débridé orienté cybersécurité. Retenu `peculiar-ragdoll/Cyber-Tiel-Coder-35B-A3B-GGUF`
  UD-IQ4_XS (17,7 Go, Ornith 1.5 débridé + imatrix cyber ; Cybench 15/43, 0 refus HarmBench selon l'auteur), écarté
  RavenX (Qwen 3.6, aucun banc). Fichier sur /mnt/projects (/home plein), monté par `CYBERTIEL_DIR` (.env).
- Balayage experts en RAM (100K, q8_0) : 24 → 10,1 Go ~22 tok/s ; 22 → 10,8 Go ~25 ; 21 → 11,2 Go ~26 (retenu, plan
  éprouvé) ; 20 → 11,5 Go ~25 ; 18 → VRAM insuffisante. Moins rapide que Qwen 3.8 (38,7 tok/s, fichier 14 Go).
  Appel d'outil vérifié. Script : /tmp/cybertiel/balayage.py. Le harnais n'a pas été repassé au banc avec lui.
- Capture des requêtes au moteur : `_journaliser_requete` (adaptateur llama-server) écrit chaque requête si le dossier
  /tmp/echohub-requetes existe dans le conteneur (absent = inactif).

## Correctif 2026-11-25 matin
- Appel d'outil aux arguments coupés (« { ») resté à l'historique → llama-server 500 sur chaque message suivant
  (« moteur a échoué sans cause identifiable »). `noms_publics._publier_appel` le remplace par `{}`. Socle : ports LAN.
- Arrêts en pleine tâche (« Corrigeons : » puis rien) : le modèle referme son tour après une annonce ; le harnais n'avait
  qu'UN essai par message (pré-remplissage, inefficace ici). Désormais 2 essais (pré-remplissage puis voix [harness]),
  réarmés après chaque appel joué (`relances.py`).

## EN ATTENTE (2026-11-27) — décision de Chris sur la voie
Chris (25/11) : « le modèle n'est qu'un assistant, d'aucune utilité, faut régler tout ça ». Rustines empilées depuis le
25/11 = gain faible ; Hermes fait T1 en 2 min sur le même modèle (nous 11 min ou échec). Voies proposées : (1) hybride
par défaut sur les projets (local pilote, Haiku code) + reproduire fidèlement Hermes mesuré 3 essais/tâche [reco] ;
(2) hybride seul ; (3) local façon Hermes seul ; (4) autre modèle local. Rien de commité depuis la refonte.

## Analyse session agar-io (2026-11-25 midi)
- Arrêts : 3 fins de tour sur 4 non reconnues (« je passe à 8000 et je relance. », « Il faut une route… », « Je vais
  soit ajouter… ») → détection élargie (`reprise._ANNONCE`, verbes relanc/passe à/route/serv), tests réels ajoutés.
- Travail : jamais d'essai dans un vrai navigateur (curl seul) → page blanche, CSS/JS 404, bouton sans effet. L'env
  annonçait à tort « Playwright » dans le shell : corrigé, il pointe le MCP `playwright` ; le socle exige l'essai
  navigateur d'une app web. Jeu encore cassé : client codé en dur sur ws://<ip>:8000 alors que le LAN passe par
  37932 → l'env impose des URL construites depuis `location`.

## Apps de l'agent sur le réseau local (2026-11-25)
- Ports atelier 3000/5173/8000/4173/5000 → tour 37930-37934, relayés par le nginx d'echohub (WebSocket compris) avec
  le même auth.conf que l'interface (LAN libre, exclus et Internet sous mot de passe). Paires dans `ECHOHUB_APPS_AGENT`,
  adresse annoncée à l'agent par `ECHOHUB_ADRESSE_LAN` (.env). `docker/nginx.conf` désormais monté (plus besoin de
  reconstruire l'image). Vérifié : app d'essai servie depuis l'IP LAN, 502 propre sans app.

## Refonte du harnais d'agent (2026-11-25) — PROJET.md, contrats dans docs/refonte-harnais-contrats.md
- Fait, déployé (conteneurs recréés, image atelier reconstruite), NON commité. Lots : A outils (anglais, écriture vérifiée,
  diff, sorties 40/60 sur disque, `chercher_outil`, déclarés seulement si utilisables), B boucle (`inference/` découpé,
  3 relances, 1 anti-boucle, voix `[harness]`, pas de relance après question/`blocked:`), C socle (5 650 jetons prompt +
  schémas contre 9 200 ; mémoire filtrée par projet ; bloc ATELIER), D commandes (`backend/commandes_fond`, fond auto
  60 s ou `en_fond: true`, arrêt < 2 s, routes `/commandes/*`, événement SSE `commande_shell`), F chat (réflexion
  repliée, une ligne par action, commande en direct avec boutons), G banc `bancs/harnais/` (`lancer.sh <étiquette>`,
  `comparer.py ref autre`).
- Correctifs après le 1er banc : modification sans effet = échec (155/162 appels no-op sur T1) ; demander quand
  l'objet de la demande n'existe pas (T5) ; actions de fond en anglais (`start|logs|stop|list`).
- Banc final (réf. → après, 1 essai par case, forte variance) : T2 89→52 s, T3 51→17 s, T4 49→41 s, tous OK ;
  T1 API KO au plafond 900 s (réussie 1 fois sur 3 passages, 683 s ; le modèle s'enlise dans les tests async) ;
  T5 question : 2 fois sur 3 en 15 s / 2 appels, 1 fois il décide seul de tout construire. Correctif « question suivie
  d'une politesse » (relances.fin_voulue) ajouté après le 3e passage.
- Limites connues : le `system` [harness] devient `user` à la frontière moteur (gabarit Qwen) ; T1 reste lent (72 appels,
  conception SQLite refaite plusieurs fois) ; boutons Fond/Arrêter pas encore essayés par Chris ; SearXNG éteint par
  défaut (start.sh le lance) ; disque à 95 %.

- **Lancement complet (2026-11-18)** : `./start.sh` démarre démon Docker, tous les conteneurs (SearXNG sans redémarrage au boot), services utilisateur et affiche les adresses ; `./stop.sh` arrête tout sauf le démon ; test réel OK (4 conteneurs Up, HTTP 200), SearXNG remis éteint.

## Accès (2026-10-02)

- **enclave en Docker** : `./start.sh --docker` → conteneur `echohub-v2` (healthy, GPU RTX 3060),
  interface sur `${ECHOHUB_PORT_WEB:-37920}` (nginx + auth basique). Image `echohub:v2`.
  Trois pièges corrigés le 2026-10-02 : `start.sh --docker` ne source plus le `.env` (`$$` → PID dans
  le hash, auth et relais cassés) ; `ECHOHUB_MODELES_HOTE` monte les modèles de l'hôte (registre vide
  sinon) ; `ECHOHUB_LLAMA_SERVER_HOTE` doit viser un llama-server compilé pour l'image (22.04/CUDA 12)
  — celui du mode natif (Arch, glibc 2.43, CUDA 13) ne démarre pas dans le conteneur. huihui y tourne
  à ~19,6 tok/s (binaire du 26/08, couche MTP ignorée).
- **Mobile** : l'app mobile passe par un RELAIS sur le Pi (`/opt/echohub-relais`, bun), publié par le
  tunnel Cloudflare nommé du Pi (hostname dans `/etc/cloudflared/config.yml`). Le relais exige
  `Authorization: Bearer <RELAIS_JETON>` (le « jeton relais » à coller dans l'app), puis transmet
  `/api/*` à l'enclave de la tour avec `RELAIS_ECHOHUB_UTILISATEUR/MOTDEPASSE`. `/` rend 404 (normal),
  `/sante` dit si le PC répond. **Piège (2026-10-02)** : changer le mot de passe nginx d'enclave
  (`ECHOHUB_AUTH_HASH`) casse le relais — le hash doit correspondre à `RELAIS_ECHOHUB_MOTDEPASSE`.

## EN COURS (2026-11-11, soir) — mode hybride aveugle (déployé, NON commité)

- **Mode hybride** : en mode projet, si le relais est configuré, le modèle local pilote et Haiku écrit le code
  (`confier_a_haiku` → relais `/agent`). Haiku travaille dans un espace vierge opaque. Il ne reçoit que la tâche et
  ses propres fichiers. Une garde de fuite passe sur tout l'envoi : nom du projet, `~agent/canaris.txt`, URL, chemins,
  IP et secrets. Les écritures locales de plus de 400 caractères et les écritures de code par le shell sont
  refusées. `MODE_HYBRIDE=0` désactive le mode. L'abonnement Claude Code est obligatoire, jamais l'API.
- Plusieurs autres ajouts sont actifs :
  - `deleguer_code`, une fonction pure anonymisée via `/coder` ;
  - la réécriture des adresses localhost vers `echohub-atelier` ;
  - un rappel après 8 lectures d'affilée ;
  - un plafond de 10 appels navigateur sans changement de code ;
  - des budgets de réflexion resserrés ;
  - le schéma de l'outil renvoyé quand un argument MCP est invalide.
- Mesures sur le même prompt de jeu : Haiku seul 2m25 ; 35B seul 24 min ; **hybride aveugle 3 en 14m45, 30 appels,
  14/14 tests**. Restent : la réflexion du 35B domine, `find /` sur des captures playwright, des tentatives sur
  `.echohub`, des relances après le plafond navigateur.
- Le téléphone (app echo-centre) n'affiche une génération qu'à la fin si elle a démarré ailleurs. Le correctif
  (rejoindre `/flux` à l'ouverture) a été reporté par Chris.
- Ménage à faire : les projets de test `tetris-*` et `essai-harnais` dans le dossier projets.

## EN COURS (2026-11-11)

- **Étape franchie : auto-compaction en pleine tâche.** Session de test « ServerBuilding » (MoE 35B-A3B, chat client/
  serveur V1→V3) : à ~51K jetons la compaction s'est déclenchée seule en boucle d'outils, puis l'agent a REPRIS
  automatiquement et continue de bien travailler. Les compactions passent par Claude Haiku (relais hôte).
- **Modèle en service** : Huihui Ornith 1.5 35B-A3B abliterated Q4_K_M (llama.cpp, 128K, plan éprouvé).
- **Prêt, NON déployé** (relance à faire au GO de Chris, l'agent travaille) : méthodes `~agent/methodes/`, commandes
  `verifier` et `doc` dans l'atelier (image reconstruite), diagnostic des échecs web, points de reprise llama-server
  (`--checkpoint-min-step 256` : fin des relectures de 10-14K jetons par tour), phase « Relit le contexte »,
  `ecrire_fichiers` en texte brut (`=== FILE: … ===`), commandes `/compact` (tâche serveur, progression en direct,
  survit au refresh) et `/clear` annulable, palette de commandes, correctifs menu « … » et écran sortant bloquant
  la page Modèles. Relance : `docker compose restart echohub`, puis recharger le MoE (plan éprouvé).
- **Reprise après compaction — ordre des opérations (au GO de Chris seulement, vérifier `curl :8081/slots` libre) :**
  1. `cd frontend && bun run build` (le dist est servi en direct ; la synchro « lot D » doit être finie et verte).
  2. `docker compose restart echohub` puis recharger le MoE : `POST /inference/plans-eprouves/<id>/charger`
     (id = `mradermacher/Huihui-Ornith-1.5-35B-A3B-abliterated-i1-GGUF::Huihui-Ornith-1.5-35B-A3B-abliterated.i1-Q4_K_M.gguf`).
  3. Vérifier en réel : journal `/data/user/journaux/llama-server.log` → `prompt eval` de quelques centaines de jetons
     par tour (et non 10K) ; une écriture groupée de l'agent → fichiers intacts sur le disque (`verifier`) ;
     `/compact` avec refresh au milieu ; `/clear` puis annulation.
  4. Puis analyser la session « ServerBuilding » (UNIQUEMENT celle-là, conversation 513cba3d…) : pertes de temps,
     boucles, échecs mal compris → corriger le harnais.
- **Rien n'est commité** depuis dc7bb3b (atelier Wi-Fi, relais Haiku, méthodes, verifier/doc, diagnostic web, points
  de reprise, commandes, /clear, interface). Commit au go de Chris, diff scanné (aucun identifiant d'infra).
- **Plus tard** : vision du 9B sous vLLM (W4-LM8-VL prêt, jamais testé GPU) ; lint préexistant hors périmètre
  (`generation.py` 695 lignes, `adaptateur_llama_server._client` sans try/except).

## EN COURS (2026-11-10, fin de journée) — à reprendre après compaction

- **Modèle en service** : Ornith 1.5 9B huihui abliterated, W4A16 maison
  (`/mnt/models/echohub/huihui-ai--Huihui-Ornith-1.5-9B-abliterated-W4A16-RTN`, script `/mnt/projects/_quantif/rtn_w4a16.py`),
  vLLM 0.31, 64K, cache q8_0→fp8, graphes CUDA, fraction 0,77. Ne PAS décharger ni redémarrer sans l'accord de Chris.
- **Pas encore en service** (commit f21e88e, poussé, CI verte) : carte d'appel d'outil en direct (`AppelEnDirect`).
  Pour l'activer, À SON GO : `cd frontend && bun run build`, puis `docker compose restart echohub`, puis
  recharger Ornith 1.5 depuis le panneau (64K, q8_0, graphes). Premier chargement d'une config = compilation à froid,
  relancée une fois automatiquement.
- **Téléchargement** : 35B-A3B GGUF `mradermacher/Huihui-Ornith-1.5-35B-A3B-abliterated-i1-GGUF` Q4_K_M (llama.cpp).
- **Questions ouvertes à Chris** : supprimer l'Ornith 1.0 (7,3 Go) ? dossiers étrangers copiés dans le dépôt
  par l'app (`hub/`, `mockup*/`, `stockiop-copie/`, `captures/`, `p.xlsx`, `x.mjs`, non suivis) : les supprimer ?
- Fait aujourd'hui (détail dans les commits du 10/11) : mémoire de travail du harnais, anti-boucle (appels
  natifs `tool_calls`, relances non cumulées, radotage clos, historique dédoublonné), socle court pour 9B,
  planificateur vLLM réaliste (64K + graphes, réserve bureau 1 Gio), activité en direct, écriture groupée
  sauvée fichier par fichier, plan de l'agent visible, plafond de réponse au chargement, comptage de tokens
  vLLM (auto-compaction), lancement Docker depuis Atrium (`.echoforge.yml` local).

## Session du 2026-11-10 — Mémoire de travail du harnais (relectures après « continue »)

Constat de Chris (modèle 9B) : à chaque « continue », le modèle relisait tous les fichiers déjà lus,
parfois en boucle. Cause : `pour_le_modele` effaçait les sorties d'outils des messages passés et
disait « relancer ou relire si besoin ». Corrigé dans `inference/memoire_travail.py` :
- historique déplié en prose + messages `tool` sans balisage (« Result of lire_fichier(chemin : x) »),
  sorties récentes entières dans `BUDGET_SORTIES` (48 000 car.), plus anciennes en une ligne ;
- redite : une sortie déjà mot pour mot au contexte est remplacée par un renvoi ; à la 3ᵉ, consigne
  d'arrêt ; une redite ne compte pas comme progrès (ne réarme pas les relances) ;
- socle : « les résultats précédents restent au contexte, regarde d'abord ».
Tests : `inference/tests/test_memoire_travail.py` (scénario « continue »). **Non éprouvé en génération
réelle** : Chris reteste. Journal à surveiller : « Redite … renvoi au résultat déjà au contexte ».
Redéployé le 2026-11-10 (`docker compose restart echohub`).

**Suite (même jour) — boucle de la photo + socle court.** Photo de Chris : 15 relectures de
`lire_fichier(ligne_debut=439)` sur un fichier de 438 lignes, sortie « [lignes 439-438 sur 438] ».
- lire après la fin = échec explicite (« n'a que N lignes, rien plus loin ») ;
- redite aussi par appel identique + sortie identique (les sorties courtes échappaient) ;
- `REDITES_ARRET` = 5 : outils retirés, clôture avec `CONSIGNE_BOUCLE` (FORGE n'avait aucune borne) ;
- `_cloturer` journalise son vrai motif (borne / promesse / boucle).
- Socle réécrit pour les 9B : ~25 500 → ~8 500 car. en mode projet (outils plus recopiés, déjà dans
  leurs définitions), boucle de travail en 7 points + exemple en prose, contradictions retirées,
  raisonnement libre (réponse en français), pnpm au lieu de Bun-seul. Relances raccourcies.
  Compaction : garde ce qui a été lu et appris des fichiers, au lieu de « l'agent relira ».

## Session du 2026-10-03 — Moteur Strata pour Qwen3.8-Flash-Next (SC117 abliterated)

llama.cpp rendait ce modèle inutilisable ici (6,6 tok/s, prompt à 5 tok/s, cf. « Mesures »). Strata
(github.com/Niko1221/Strata, moteur écrit pour lui : cache d'experts en VRAM par profil, MTP, prefill
par blocs de 8 k) est installé sur l'HÔTE : `~/build/Strata` (moteur compilé sm_86, `setup.sh
--gguf-dir` sur les shards SC117 déjà téléchargés — l'installateur prend sinon l'amont CENSURÉ),
packs dans `~/modeles/strata-data`, config `strata-iq2_xs.json` (contexte porté à 65 536, KV int8,
`.orig` = celle du setup). Son contrôle « IQ2_XS : tight » à 47 Go de RAM : à surveiller.
- **Branchement** : `docker/strata-hote.sh` (appelé par start/stop `--docker`) lance son serveur À
  VIDE (`--lazy`) sur docker0 seulement, clé `STRATA_JETON` exigée. Moteur `strata` dans EchoHub :
  `adaptateur_strata.py` charge/décharge par `/v1/load`/`/v1/unload`, réutilise le flux SSE de
  llama-server, compte les tokens avec le `tokenizer.json` du pack (monté, lib `tokenizers`).
  Carte « Strata » en tête de l'onglet des modèles locaux ; `POST /inference/strata/charger`.
- **Non testé en charge réelle** (GPU occupé par `accroche/sft-v2` au moment du branchement) : Chris
  teste lui-même. Débit attendu inférieur aux chiffres publiés (RTX 5070 + Ryzen 7600 + 64 Go).
- **Mesuré le 2026-10-03 (premier vrai chargement)** : le mode par défaut de Strata (experts verrouillés
  en RAM, ~31 Go) s'est fait tuer par le noyau (OOM) : 46 Go de RAM, ~15 Go déjà pris par le reste. Corrigé
  par `setup.sh --low-ram on` (config `--resident-experts`, packs réécrits en un fichier de 36 Go dans
  `~/modeles/strata-data/packs/iq2_xs`) : chargé en ~3 min, VRAM 11,5 Go, plus d'OOM, mais RAM libre ~2 Go.
  Débit **à froid** sur la tâche de référence : 1er token 56 s, ~6,6 tok/s — aucun gain sur llama.cpp pour
  l'instant. Mesure « à chaud » et qualité de la sortie NON faites (interrompu). Pistes : relancer la
  mesure à chaud ; libérer de la RAM (autres conteneurs, accroche) ; `--setup --calibrate` ; Q2_0 ;
  `--draft-vocab en` (économise VRAM pour le cache d'experts). Sauvegarde de l'ancienne config :
  `/tmp/claude-1000/strata-iq2_xs.avant-lowram.json` (la config d'origine du setup : `strata-iq2_xs.json.orig`).
- **Au redémarrage de la tour** : `./start.sh --docker` relance Strata à vide ; le modèle n'est chargé
  que par le bouton « Charger ». Le conteneur a `tokenizers` installé à la main dans son venv (volume).
- Piège : `decharger()` envoie TOUJOURS `/v1/unload` (un Strata resté chargé par un backend
  précédent tiendrait la VRAM) ; sans `STRATA_URL` (mode natif, CI), aucun appel réseau.

## Session du 2026-10-02 (suite) — Agent maison (appliqué le 2026-10-02 à 16 h 40)

Demande de Chris : encadrer l'agent comme Claude Code sans exploser le contexte. Fusionné dans
mode-projet et actif en Docker. Maison : `~/.local/share/echohub-v2/agent` (hôte, natif = Docker).
Vérifié après relance : 3 serveurs MCP joignables depuis le backend (playwright 25 outils, pty 8,
log-watcher 8), chaîne e2e serveur de fond → navigateur → terminal dans l'atelier, AWARENESS/SYSTEM
générés et rendus à trinity, relais mobile OK, huihui 19,6 tok/s. Détails : ARCHITECTURE § agent.
- Autocompact règle de Quart, y compris pendant une tâche (compaction_boucle).
- Maison partagée `~agent/` : SYSTEM.md, mémoire, skills, AWARENESS.md lu par section, mcp.json.
- `plan_fichier` ; client MCP maison + outils différés ; service Playwright MCP vérifié en réel.
- Méthode HOW YOU WORK ; réglages Qwen3.6 (recherche web sourcée) ; réflexion passée retirée en boucle.
- Écarté : la consigne « ne jamais refuser une demande » dans le prompt.

## Session du 2026-10-02 — Autonomie de l'agent en mode projet (branche `agent-autonomie`)

Né de captures de Chris (projet `spoofer`) : boucle « I keep announcing… let me batch », lecture de
tous les fichiers pour une erreur, fichier recopié dans le chat au lieu d'écrit.
- **Plus de compte à rebours** : FORGE n'avertit plus « 1 appel restant » tous les 10 tours (cause de la
  boucle) ; le socle dit qu'il n'y a pas de petite borne. Seul le garde-fou absolu (200) est annoncé.
- **Outils** : `ecrire_fichiers` (groupé), `lire_fichier` avec `ligne_fin`, `suivre_taches` (liste de
  tâches ; le tour ne finit pas sur une tâche ouverte, 3 relances sans progrès), avis de syntaxe
  Python/JSON à chaque écriture.
- **Socle** : méthodes de travail — chercher (`chercher_dans_fichiers`/grep) avant de lire, corriger
  partout d'un coup, écrire groupé, relancer la même vérification, tout lancer soi-même.
- **Relances** : fichier recopié dans le chat (bloc de code ≥ 8 lignes, hors shell) relancé ; toute
  relance de mode projet cite le dernier appel et la fin de son erreur.
- **UI** : bouton « Fichiers » de l'en-tête (projet lié) → panneau repliable : arborescence, lecture,
  modifications depuis le dernier instantané avec diff coloré, relu toutes les 4 s.
- Radotage par similarité ESSAYÉ puis retiré : deux annonces consécutives se ressemblent toujours, la
  consigne de radotage (« dis ce qui bloque et arrête ») aurait remplacé les relances escaladées.
- **Pré-remplissage de l'appel** (`pre_remplissage.py`, llama-server) : au lieu de relancer une annonce
  (« je vais lire le fichier ») par une consigne — qui fait REPENSER le modèle et reformuler —, le tour
  d'assistant est rouvert sur l'annonce + `<tool_call>` ; vérifié sur le serveur : l'appel revient
  structuré, sans réflexion, en ~1 s. L'écho de l'annonce est retiré du flux (`sans_echo`). 2 max par
  série sans appel joué, puis les consignes reprennent.
- **Lenteur non linéaire (diagnostiquée, journal llama-server)** : les pauses de 5-8 s après 2-3 lectures
  sont du RETRAITEMENT de prompt (prompt eval, ~245 tok/s) — chaque sortie d'outil ajoutée au contexte doit
  être traitée (une lecture de 6 k car. ≈ 1,7 k tokens ≈ 7 s). Les pauses de 30-120 s sont un retraitement
  QUASI TOTAL (f_keep 0.28-0.35) : compaction du contexte, ou slot repris par une autre conversation
  (un seul slot). Levier principal = garder le contexte petit : chercher avant de lire, lire par plage,
  ne pas relire. Pistes non faites : `--cache-reuse`, plusieurs slots, compaction moins agressive.
- Effet sur le modèle NON mesuré : l'essai est réservé à Chris.

## Session du 2026-10-01 — Mode projet : un dossier de l'hôte confié à une conversation

**Objectif (Chris).** Dans un chat, donner au modèle un accès RESTREINT à un dossier pour qu'il y
génère une application complète, avec des règles contre les dérapages.

**Construit.** Détails et contrats dans `ARCHITECTURE.md` (§ Le mode projet).
- Domaine `backend/projets/` : racine `ECHOHUB_PROJETS_RACINE` (tour : `/mnt/projects/echohub-projets`),
  projets = sous-dossiers directs au nom contraint, routes `/projets` (catalogue, création,
  instantanés, restauration). Liaison conversation ↔ projet : `chat_reglages.projet`,
  `GET/PATCH /chat/conversations/{id}/projet`.
- Instantanés git SÉPARÉS (`<projet>/.echohub/instantanes.git`) pris avant chaque tour ; restauration
  annulable (filet pris avant). Prouvé avec git réel (`projets/tests`).
- Garde-fous lexicaux `outils/garde_fous.py` sur toute commande / code / lancement de fond (35 cas).
- Outil `serveur_fond` + `atelier/processus.py` : serveurs de dev en arrière-plan, testables au curl.
- Outils : lecture par tranches (`ligne_debut`), listage élagué (node_modules, venv, dist…), pas de
  balayage ni de cartes en mode projet. Socle : bloc `_MODE_PROJET` (règles + méthode).
- Frontend : bouton dossier dans l'en-tête (nom du projet visible en permanence), `chat/projet/`
  (modale : confier/créer, règles affichées, instantanés avec restauration à confirmation).
- **Atelier opérationnel en natif** (il n'existait pas sur la tour : les outils d'exécution étaient
  inertes) : publié sur `127.0.0.1:37923`, démarré par `start.sh`, Node 22 + Bun ajoutés à l'image,
  `ATELIER_PROPRIETAIRE=1000:1000` rétrocède les fichiers créés par root.

**Corrections nécessaires en chemin.**
- Harnais FORGE : `extensions < None` levait TypeError au 10ᵉ tour d'outils — tuait toute tâche
  longue (`inference/__init__._restants_nuls`).
- `RequeteGeneration` ne portait pas `outils_actifs` : le moteur déclarait TOUS les outils quelle que
  soit la sélection (seul le socle la respectait). Corrigé avec le champ `projet`.
- Tests : `backend/conftest.py` neutralise le `.env` du poste (ses chemins réels fuyaient dans les
  tests) ; 3 tests figés sur le harnais d'origine ; 3 cas multimodaux sautés sans llama-cpp (CI).
- `start.sh` : `--reload-exclude '*/tests/*'`. **Piège mesuré** : en natif, toute sauvegarde dans
  `backend/` déclenche un reload qui ATTEND la fin de la génération en cours — l'API ne répond plus
  pendant ce temps (« backend injoignable »). Ne pas éditer le backend pendant une génération.

**Harnais en mode projet** (`inference/fin_projet.py`, `harnais.py`, `reprise.py`) — mesuré sur des
essais réels (projet `todo-final`), chaque règle née d'un arrêt constaté :
- quota de 6 relances sur annonce, RÉARMÉ à chaque appel joué ; borne globale = `tours_absolus_max` ;
- pause sans bilan (< 400 car. visibles) après un appel, réussi OU échoué, relancée ;
- bilan dont le « reste à faire » contient une action jouable (bloc shell, curl, pytest, serveur_fond)
  relancé 2 fois max, sans réarmement ;
- fin au futur proche (« je vais… », « laissez-moi… », « let me… ») = annonce, quel que soit le verbe ;
- chemins `todo-final/main.py` ou `/projets/todo-final/main.py` ramenés au bac (`_relatif_au_bac`).

**Modèle.** `huihui-ai/Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated-MTP-GGUF` Q5_K (+ mmproj),
même base que `mudler/…APEX` mais non censuré : 5 sondes de refus anodines → mudler 5/5 refus,
huihui 5/5 réponses. ~14 tok/s. Chargé via l'UI (Modèles → Sur le disque → 2ᵉ « Charger »).

**Résultat de bout en bout (honnête).** Le modèle travaille en autonomie (26 appels d'affilée,
pytest → lecture → correction → pytest), le projet est passé de 2/9 à 8/9 tests verts en 4 tours,
mais il n'a PAS fini seul : 1 test rouge, et l'app répond 500 (base SQLite `:memory:` partagée mal
initialisée). La chaîne `serveur_fond` → curl dans l'atelier → arrêt est vérifiée à la main. La limite
restante est le modèle sur la dernière ligne droite (il épuise ses relances en pauses sans appel).

**Recherche web en natif.** SearXNG publié sur `127.0.0.1:37925` (`SEARXNG_URL` du `.env`) : le
backend hors Docker ne résout pas `searxng`. Conteneur `restart: unless-stopped`.

**Relance nommée.** En mode projet, toute relance (pause, annonce, tour muet, reste faisable) cite le
dernier appel joué et, s'il a échoué, la fin de sa sortie (`DernierAppel`, `fin_projet.py`). Effet sur
le modèle pas encore mesuré.

**Tests.** 568 verts (`backend/.venv/bin/python -m pytest -q backend`), build frontend OK, CI verte.

*Dernière mise à jour : 2026-10-01*

## Résumé de l'état antérieur (2026-08-17)

L'application tourne, en Docker, sur RTX 5080 16 Go / WSL2. On charge un modèle GGUF depuis un plan
calculé, on discute avec, il appelle réellement des outils, exécute du Python confiné, écrit et
édite des fichiers dans son bac, et les présente dans le fil en artefacts cliquables.

**8 domaines backend montés**, **413 tests Python verts**, typage TypeScript strict sans `any`.
Accès local, LAN (`http://<IP-LAN>:<port>`) et **distant** depuis le 2026-08-16 : authentification
HTTP dans nginx, tunnel Cloudflare sans droits administrateur. L'interface est utilisable au
téléphone depuis le 2026-08-15, et une génération y survit désormais à la mise en veille.

Six outils sont déclarés au modèle, dans l'ordre de la boucle de travail : `recherche_web`,
`ecrire_fichier`, `lire_fichier`, `modifier_fichier`, `executer_python`, `presenter_fichier`.

## Contexte non-évident

**Quatre hypothèses réfutées le même jour, toutes par la même erreur de raisonnement.** J'ai
supposé que `q2_0` libérerait la VRAM (il tue le processus), que les couches sur CPU coûtaient la
vitesse (+1 % entre 26 et 29 couches), que le modèle tournait à 10–20 tok/s (28–35 mesurés), et que
l'imatrix serait un gain quasi gratuit (−25 % de vitesse, gain non démontré). Cause commune : je
raisonnais sur une architecture DENSE alors que ce modèle est un MoE **A3B**, 3 milliards de
paramètres actifs par token. Une couche restée sur CPU n'y active presque aucun expert, donc elle ne
coûte presque rien — et c'est aussi ce qui rendrait coûteux le passage à un 27B dense.

**Un type ggml qui existe n'est pas pour autant servable comme cache KV.** `q2_0` et `q1_0` sont
exposés par le binaire, mais CUDA n'implémente pas `SET_ROWS` pour eux : le chargement meurt en
`ggml_abort()`, SIGABRT non rattrapable. La table de quatre types n'était pas un oubli, c'était une
liste de types VALIDÉS — élargie parce qu'ils « existaient », elle a tué le backend. Un type ne s'y
ajoute qu'après un chargement ET une génération réels.

**Le harnais peut coûter plus cher que le modèle.** Mesure du 2026-08-16 : le modèle émet
`ecrire_fichier` avec le contenu entier du fichier — 12 173 caractères de HTML valide — et un
argument `nom` au lieu de `chemin`. Le harnais répond « Aucun chemin fourni » et jette tout. Le
modèle réémet alors un appel VIDE, trois tours de suite, puis annonce à l'utilisateur un fichier
inexistant et une carte qui n'est pas affichée. Un seul refus de synonyme a produit toute la
cascade. Règle qui en découle : quand l'intention d'un appel est lisible, le harnais la sert.

**Retirer ses outils au modèle après un tour l'empêchait de finir sa tâche.** Renversement du
2026-08-16, imposé par la mesure. Les outils n'étaient déclarés qu'au PREMIER tour (L10-b), pour
qu'un modèle ne redemande pas sans fin un outil dont il a déjà le résultat. Mesuré sur le MoE 35B,
contexte servi de 131 072 tokens dont 18 835 occupés — donc sans aucune contrainte de fenêtre : le
modèle appelle `lire_fichier`, apprend que le fichier n'existe pas, annonce « je repars de zéro,
voici la nouvelle version »… et s'arrête. Il n'avait pas renoncé : `ecrire_fichier` ne lui était
plus déclaré. C'est le symptôme « ça coupe alors que le contexte est large ».

La boucle que le socle DEMANDE compte plusieurs appels enchaînés — écrire, exécuter, relire,
corriger, présenter. `TOURS_OUTILS_MAX` passe donc de 3 à 6, et les outils restent déclarés à chaque
tour. Mesure avant/après sur la MÊME demande, même modèle, même conversation : 758 caractères et un
seul outil, contre **19 469 caractères et trois outils enchaînés** — le modèle écrit désormais ses
deux fichiers, les relit, et termine sa réponse. Ce que L10-b protégeait est couvert ailleurs et mieux ciblé : cette borne, l'anti-redite sur
les appels échoués, et le retrait du balisage d'appel de l'historique.

**Tout format que le harnais laisse dans le contexte finit imité.** Deux fois : le préfixe
`[outil nom — résultat]`, puis le balisage `<function=…>` d'un appel raté. Ce qui revient au modèle
comme étant son propre texte lui sert d'exemple de ce qu'il a « bien » fait.

**La fenêtre saturait, et c'était la cause.** MESURÉ le 2026-08-16 sur la conversation réelle :
48 461 tokens d'historique brut pour une fenêtre de 32 768 — un dépassement de 15 000 tokens, donc
presque aucune place pour répondre. La compaction livrée le même jour ramène ce même historique à
9 562 tokens, soit 23 000 tokens libres. C'est le correctif décisif du symptôme « ça coupe ».

**Une réponse coupée par la fenêtre est désormais reprise.** `finish_reason` existait sur le morceau
de fin de l'adaptateur et n'était lu par personne : la chaîne ne rendait que `texte`,
`tokens_generes` et `tokens_par_seconde`. Mesuré à 1 973 tokens puis `length` sur un contexte de
2 048. La reprise repart du texte déjà produit, bornée à quatre essais, et annonce la fenêtre pleine
quand elle ne peut plus rien produire. Un plafond `max_tokens` demandé par l'utilisateur, lui, est
respecté : `length` recouvre les deux causes, et le moteur ne les distingue pas.

**Les réponses courtes ne viennent pas de l'application.** Mesuré le 2026-08-16 sur quatre cellules :
6 389 à 7 904 caractères, la chaîne complète avec harnais donnant la plus longue. Rien dans le code
ne raccourcit. Les leviers restants sont le prompt système de la conversation, l'échantillonnage
Qwen3 (+14 % mesuré, non appliqué) et la quantification Q3_K_S du modèle chargé.

**La v1 était calibrée pour une autre machine.** RTX 3060, Linux natif. Nombre de couches codé en
dur, heuristique de 150 Mo par couche (436 Mo mesurés), et mémoire unifiée CUDA — inutilisable sous
WSL2, qui laisse les poids en RAM hôte avec la VRAM figée à 2 Go. Première hypothèse à tester devant
tout symptôme mémoire inexpliqué.

**`GGML_CUDA_FORCE_CUBLAS=ON` n'est pas cosmétique.** Sans lui, nvcc de CUDA 12.8 segfaute en
compilant les kernels MMQ de ggml pour `compute_120a`. Bug du compilateur. Détail dans
COMPATIBILITE-GPU.md.

**La syntaxe GPU de Docker est inversée entre plateformes.** `deploy.resources.reservations` sur
Windows/WSL2, CDI `nvidia.com/gpu=all` sur Linux natif. Les deux formes sont dans
docker-compose.yml, une seule active — **`main` porte aujourd'hui la forme Windows.**

**Le port réel est 37820, pas celui du compose.** Le défaut du compose est 37920 ; un `.env` non
suivi par git le surcharge. Lire le `.env`, pas le compose.

**Les identifiants contiennent des `/`.** `<depot>::<fichier>`, encodé `%2F` par le navigateur :
toute route les recevant a besoin de `:path`, routes suffixées déclarées **avant** la route nue.

**Pydantic ne sérialise pas les `@property`.** `computed_field` est obligatoire dès qu'une valeur
dérivée doit voyager. C'est ce qui bloquait tous les MoE.

**Aucune authentification.** Le port 37820 est ouvert sur le LAN : n'importe qui sur le réseau peut
lire les conversations, charger ou éjecter un modèle, et désormais **exécuter du Python dans le bac**.
À traiter avant toute exposition hors du réseau domestique.

**Sécurité, à ne pas perdre de vue.** Un jeton GitHub `ghp_…` collé en clair le 2026-08-14 doit être
considéré comme compromis et révoqué (https://github.com/settings/tokens). Le jeton OAuth de
`gh auth login --web` est dans le gestionnaire d'identifiants Windows de cette machine — qui n'est
pas celle de Chris. `gh auth logout` avant de la rendre.

## Prochaines étapes

Ordonnées dans TODO.md. En tête : **la reconnexion côté interface** — au retour de veille, le fil ne
se rafraîchit pas seul, alors que la réponse est complète en base.

## Points en suspens

- **Le harnais corrigé n'a pas encore été éprouvé en génération réelle.** 382 tests couvrent les
  mécanismes ; aucun modèle n'a été chargé depuis (Chris s'en charge lui-même).
- **Le MoE n'a jamais été chargé en conditions réelles.** Planifiable depuis le 2026-08-15, aucune
  mesure. C'est le test qui dira si les 6 Go de VRAM inutilisés sont récupérés.
- **Qwen3-Coder-30B en plusieurs parts** : correctif écrit, jamais éprouvé sur un vrai
  téléchargement découpé.
- **Compose par plateforme** : un découpage `docker-compose.windows.yml` / `.linux.yml` piloté par
  `COMPOSE_FILE` dans le `.env` a été proposé, non tranché. En attendant, le va-et-vient reste sur
  `main`.
- **ccremote** (`../ccremote`, branche `local-models`) : l'orchestrateur exige des identifiants
  Claude. Trois voies proposées, aucune tranchée.

## Mesures de référence sur cette machine

| Modèle | Contexte | Débit |
|---|---|---|
| Qwen2.5-0.5B Q4_K_M | 32 768 | 113–120 tok/s |
| Qwen3.6-27B PHILADELPHIA Q3_K_M | 32 768 | ~72 tok/s |
| Qwen3.6-35B-A3B IQ4_XS (29/41 couches GPU) | 32 768 | 41 tok/s |
| idem | 57 344 | 19,6 tok/s |
| Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated Q3_K_S | 262 144 | 28–35 tok/s |
| idem, i1-IQ3_M (imatrix, 15,4 Go) | 262 144 | 21 tok/s |

Les 10–20 tok/s relevés le 2026-08-16 sur capture d'écran étaient une mesure de conversation chargée,
pas du modèle : mesuré en conditions contrôlées, il rend 28 à 35 tok/s selon le cache KV.

**Le cache KV ne commande pas la vitesse sur un MoE.** Mesuré : `q8_0` place 26 couches sur GPU et
rend 34,9 tok/s, `q4_0` en place 29 et rend 35,3 — soit +1 %. Sur un modèle à 3 milliards de
paramètres actifs, une couche restée sur CPU n'active presque aucun expert et ne coûte donc presque
rien. Le cache commande la place en VRAM, pas le débit.

**`q2_0` et `q1_0` sont inutilisables comme cache KV.** Ils existent dans ggml et le binaire les
expose, mais CUDA n'implémente pas `SET_ROWS` pour ces types : le chargement meurt en `ggml_abort()`
— SIGABRT non rattrapable, backend tué. Vérifié en le provoquant. Un type de cache ne s'ajoute
qu'après un chargement ET une génération réels.

**L'imatrix ne s'est pas montré meilleur ici.** `i1-IQ3_M` (15,44 Go) contre `Q3_K_S` (15,18 Go) sur
la même demande : 4 appels d'outils contre 2, un fichier de 12,4 Ko contre 7,6 Ko — mais 21 tok/s
contre 28, les i-quants étant plus coûteux à déquantifier que les k-quants. Un échantillon chacun,
sur un modèle dont la variance est forte : l'écart de comportement n'est pas une preuve, l'écart de
vitesse l'est.

**SC117 Qwen3.8-Flash-Next IQ2_XS (68 Go, 2026-10-02) : rejeté pour EchoHub.** llama.cpp récent hors
Docker (`~/build/llama.cpp-recent`, archi qwen4exp), `-lm mmap --lazy-mode on --n-cpu-moe 42` →
10,8 Go VRAM, sans mmproj. Le modèle dépasse la RAM (46 Go) : le SSD SATA relit des experts à chaque
token. Mesuré sur la même tâche de rétro-ingénierie (FNV-1a + clé XOR `0x5A+7i` + `rol 5` + `>>16`) :

| | Prompt | Génération | Résultat |
|---|---|---|---|
| SC117, réflexion | 5 tok/s | 6,6 tok/s | analyse juste, boucle sur `imul`, aucune réponse en 8 000 tokens |
| SC117, sans réflexion | 5,6 tok/s | 4,6 tok/s | clé et rotation justes, mélange faux (`c ^= h`) |
| huihui Q5_K, réflexion | 227 tok/s | 28,4 tok/s | 47 s, oublie la clé, prend `rol` pour du padding |
| huihui Q5_K, sans réflexion | 26 tok/s | 28,1 tok/s | rotation juste, clé fausse |

À 5 tok/s de prompt, un contexte d'agent de 16 k tokens coûte ~50 min avant le premier mot.
