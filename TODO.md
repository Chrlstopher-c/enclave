# TODO — EchoHub v2

*Dernière mise à jour : 2026-11-13*


## Refonte du harnais (25/11/2026) — suite
- [ ] Chris : essai réel (projet, commande longue, boutons « Passer en fond » / « Arrêter », artefact).
- [ ] T1 encore lent (≈ 11 min, 72 appels contre 2 min chez Hermes) : analyser les journaux `bancs/harnais/resultats/`.
- [ ] Atteindre ≤ 5 000 jetons fixes (5 650) : schémas d'outils à raccourcir.
- [ ] Découper `engines_adapters/adaptateur_llama_cpp.py` (924 lignes) et `outils/contrat.py` (555).
- [ ] Commit de la refonte (fichiers explicites, séparés des ~105 fichiers UI en attente).

## Plan de remise à niveau (2026-11-13)

Bilan fait avec Chris : ses plaintes et l'écart avec la vision. Ordre = priorité.
Tout ce qui se trouve sous « Ancien backlog » date d'avant novembre : à relire avant de le reprendre.

### 0. Juste après les profils (demandé le 2026-11-13)
- [ ] **Refonte de l'interface, style Vercel.** Maquette validée le 2026-11-13 (artefact « EchoHub — maquette Vercel »).
      Répartition voulue par Chris : Claude code le design (visuel, mise en page, animations), et tout le reste
      (branchements, logique, tests) est confié à des sous-agents Haiku.
      - [x] Fondations : Geist auto-hébergée, palette claire et sombre, bouton principal inversé, animations
            partagées (`eh-entre`, `eh-pouls`, `eh-reflet`, `eh-curseur`, `eh-rayures`, `eh-souleve`), fondu de thème.
      - [x] Coque : logo, onglets Sessions / Modèles / Système (fond qui glisse), pastille d'état du moteur.
      - [x] Chat : un tour où l'agent agit devient une carte « run » avec sa frise d'étapes.
      - [x] Chat : espace de travail à droite, onglets Agent (tâches, contexte), Aperçu (app intégrée), Terminal
            (commandes relues dans le fil), Moteur (plan de chargement).
      - [x] Chat : conversations groupées par projet (dégradé par projet, filtre), zone de saisie flottante.
            Le serveur renvoie `projet` et `profil_id` dans la liste (fait par un sous-agent Haiku, relu).
      - [x] Modèles, Système, Profils : en-têtes, onglets segmentés, cartes, badges, profils à monogramme.
      - [ ] À mettre en service au go de Chris (construction de l'interface + redémarrage du backend), puis contrôle
            visuel complet et peaufinage. Restes de la maquette non faits : anneau de contexte et @fichier dans la
            saisie, liste « Services » avec historique dans Système, courbes de débit, Fichiers/Diff dans l'espace de
            travail (le panneau Fichiers existant reste ouvert par son bouton).

### A. L'agent local — ce qui gêne Chris au quotidien
- [ ] **Vitesse** : le jeu de référence prend 24 min en 35B seul, 14 min 45 avec Haiku, contre 2 min 25 pour Haiku
      seul. La réflexion du 35B domine. Pistes :
      - réflexion plus courte en mode hybride ;
      - supprimer les appels perdus : `find /` sur les captures playwright, tentatives sur `.echohub`, relances
        après le plafond navigateur.
      - (25/11, Chris) les réflexions du Qwen 3.8 35B sont trop longues : empêcher l'abus. Banc en cours
        `bancs/capacites` (sans plafond vs `--reasoning-budget 2048` + message « conclus ») pour chiffrer
        points perdus / temps gagné, puis régler `backend/inference/budget_reflexion.py` en conséquence.
- [ ] **Passer au réglage mesuré le 25/11** (`bancs/moe`) : Qwen 3.8 35B, `--n-cpu-moe 16`, `-b/-ub 2048`, KV q8_0,
      FA on → 38,7 tok/s et 1er jeton 10 s sur 14K (contre 27 tok/s / ~40 s en service). Plan de chargement à mettre
      à jour quand Chris aura choisi le modèle.
- [ ] **Arrêts en pleine tâche / annonce puis rend la main** : corrigés dans le harnais (relances, tâches ouvertes).
      Reste à confirmer sur une longue tâche réelle.
- [ ] **Relectures en boucle après une interruption ou un « continue »** : rappel après 8 lectures, anti-redite.
      Reste à confirmer. Chris veut que le modèle puisse lui-même couper la relecture des fichiers déjà traités.
- [ ] **Acharnement sur le navigateur** : plafond de 10 appels sans changement de code, test de fumée seulement.
      Reste à confirmer.
- [ ] **Version « Dynamic » du 35B non censuré** (mis de côté le 12/11). Recopier les précisions par couche
      d'Unsloth (même architecture qu'Ornith 1.0 35B) sur les poids huihui. Construire Q3_K_XL (~17 Go) et
      Q2_K_XL (~12 Go), puis mesurer vitesse et perplexité face au Q4_K_M, puis rejouer le jeu.

### B. Usage hors de la tour
- [ ] **Téléphone en direct** : l'app iPhone (echo-centre) ne voit une génération qu'à la fin si elle a été lancée
      ailleurs. Correctif : se raccrocher à la génération en cours à l'ouverture
      (`GET /chat/conversations/{id}/flux`). Il faut l'iPhone en USB et Impactor pour l'installer.
- [ ] **Aperçu de l'app générée** : à rendre accessible hors de la tour, avec mise à jour en direct (HMR Vite non
      relayé). Un seul aperçu existe pour tout l'atelier.
- [ ] **Exporter un projet fini**, sans `.echohub/`, `.venv/` ni `node_modules/`.

### C. Ce qui manque à la vision
- [ ] **Écran « maison de l'agent »** : mémoire, méthodes, SYSTEM.md, visibles et modifiables dans l'app.
- [ ] **Mémoire sémantique des conversations** : retrouver une conversation ou un passage par le sens (décision de
      mai, jamais faite).
- [ ] **Joindre un fichier qui n'est pas une image** à un message (PDF, texte, code).
- [ ] **Installation pour tout le monde** : tutoriel au premier lancement, zéro friction.
- [ ] **Comptes utilisateurs** : aujourd'hui, seul le mot de passe nginx protège l'accès, pas les données.
- [ ] **Évaluation de la qualité des modèles** : en attente d'un modèle juge fiable.
- [ ] **Vision du 9B sous vLLM** : version W4-LM8-VL prête, jamais testée sur GPU.

### D. Ménage
- [ ] Supprimer les projets de test `tetris-*` et `essai-harnais` dans le dossier projets.
- [ ] Fichiers étrangers à la racine du dépôt, non suivis : `captures/`, `hub/`, `mockup*/`, `stockiop-copie/`,
      `p.xlsx`, `x.mjs`, `mcp_server.py`, `.echoforge.yml`. Demander à Chris avant d'y toucher.
- [ ] Dette de lint préexistante : `generation.py` et `depot.py` au-dessus de 500 lignes, `inference/__init__.py`
      au-dessus de 1 000 lignes.

---

# Ancien backlog (avant novembre 2026)

## En cours

### Chantier « agent maison » (branche `agent-maison`, demandé par Chris le 2026-10-02)
Ne PAS appliquer pendant que l'agent de Chris travaille : coder et tester sur la branche, activer au
redémarrage qu'il choisira. Ordre :
- [x] A. Autocompact à la Quart : DANS la boucle d'outils (fin d'étape = tâche `fait`, ou fin de tour
      d'outil), seuils min(120k, 40 %) en fin d'étape / min(350k, 70 %) dur ; consigne alignée (commandes,
      git, pièges ; jeter sorties d'outils et code sur disque) ; liste de tâches réinjectée.
- [x] B. Maison de l'agent (dossier partagé entre sessions, `ECHOHUB_AGENT_DIR`) : SYSTEM.md (son
      CLAUDE.md) chargé dans le socle ; mémoire (un fait par fichier + index) avec outils ; skills
      (liste dans le socle, corps chargé à la demande) ; AWARENESS.md (capacités, MCP, skills, API, projets),
      JAMAIS lu en entier : plan des sections + lecture par section + recherche.
- [x] C. Doctrine du socle (sans la consigne « ne jamais refuser », écartée) : méthode Claude Code (chercher puis lire par plage, jamais un fichier entier
      sans raison), aller au bout, ne pas refuser, tests unitaires + build + e2e (sans capture d'écran).
- [x] D. Client MCP (HTTP + stdio, `mcp.json`) exposant les outils des serveurs ; Playwright MCP
      (snapshots d'accessibilité, texte) dans l'atelier pour les tests e2e des apps qu'il y lance.
- [x] E. Hygiène de contexte : outils de lecture structurée (`plan_fichier`, `lire_section`).

- [x] F. Réglages Qwen3.6 officiels (min_p, presence_penalty ajoutés), réflexion passée retirée en boucle.
- [x] APPLIQUER (fait le 2026-10-02) : fusionner `agent-maison` ; `.env` : ECHOHUB_AGENT_HOTE
      (même dossier que le natif), ECHOHUB_AGENT_PROPRIETAIRE=1000:1000, ECHOHUB_MCP_PTY_HOTE et
      ECHOHUB_MCP_LOGWATCHER_HOTE (dossiers echo-os/mcp/pty-mcp et log-watcher-mcp) ; ~agent/mcp.json :
      playwright → http://echohub-navigateur:8931/mcp ; pty → http://echohub-atelier:8932/mcp et
      log-watcher → http://echohub-atelier:8933/mcp, en-tête `x-atelier-jeton: ${ATELIER_JETON}`, avec une
      `description` (cwd=/projets/<projet>) ; `./start.sh --docker` (reconstruit l'atelier, démarre le
      navigateur).
- [ ] MTP : llama-server récent compilé POUR l'image (22.04/CUDA 12) avec `--spec-type draft-mtp`
      (~1,5× annoncé) — le binaire Docker actuel (26/08) ignore les couches nextn.
- [ ] Conversations existantes : elles gardent leurs anciens réglages enregistrés (temp 0.8, top_k 40,
      rep 1.1) ; seules les nouvelles prennent les défauts Qwen3.6. Ajuster dans Réglages.
- [ ] UI : écran pour la mémoire / les skills / SYSTEM.md (aujourd'hui : fichiers du dossier hôte).
- [ ] Doublon de prompt : le socle liste chaque outil avec sa description (`- nom: description`) ET le
      gabarit rend les mêmes descriptions avec les schémas (`tools`) — ~4,5 k caractères payés deux fois.
      Mesurer l'effet sur les appels avant de retirer la liste du socle.
- [ ] Mesurer sur un vrai projet : boucles de pensée, taux d'appels par tour, compactions déclenchées.
Rien. Arbre git propre, application en ligne, accès distant opérationnel, 413 tests verts.

**Services vivants à connaître en reprenant** : conteneurs `echohub-v2` et `echohub-searxng`, plus un
processus `cloudflared` détaché qui porte le tunnel. Ce dernier meurt au redémarrage de la machine
et son URL change à chaque relance — la retrouver dans `%LOCALAPPDATA%\cloudflared\tunnel.log`.

## À faire (priorité)

- [ ] Téléchargements (`models/`) : `octets_recus` du mmproj huihui = 1,85 Go pour 0,90 Go attendus (2026-10-01) — compteur doublé ?

### Mode projet (2026-10-01) — suites

- [x] **Aperçu de l'app générée** (2026-10-01) : relais atelier sur 37924, section « Aperçu » de la modale.
- [ ] Aperçu : WebSocket (HMR Vite) non relayé ; un seul aperçu pour tout l'atelier ; joignable sur la
      tour seulement (127.0.0.1), comme le reste de l'UI.
- [ ] Exporter un projet fini : bouton/commande (rsync sans `.echohub/`, `.venv/`, `node_modules/`).
- [x] **Budget de 10 appels** (2026-10-02) : plus de compte à rebours sous FORGE, le socle annonce l'absence
      de petite borne ; garde-fou absolu 200 conservé.
- [x] **Écriture groupée, recherche avant lecture, tâches, avis de syntaxe** (2026-10-02) : `ecrire_fichiers`,
      `lire_fichier` par plage, `suivre_taches` (fin de tour refusée sur tâche ouverte), méthodes dans le socle.
- [x] **Panneau Fichiers du chat** (2026-10-02) : arborescence, lecture, modifications + diff depuis l'instantané.
- [ ] **Lenteur non linéaire** (diagnostiquée 2026-10-02) : pauses = retraitement de prompt. Petites
      (7 s) = sortie d'outil ajoutée ; grandes (30-120 s) = compaction ou slot repris (f_keep bas).
      Pistes : `--cache-reuse` sur llama-server, plusieurs slots, compaction moins agressive, limiter
      la taille des sorties d'outil réinjectées.
- [ ] **Mesurer** ce que ces changements font sur le modèle (essai `notes-app` ou `spoofer`) — réservé à Chris.
- [ ] Radotage par paraphrase : non détecté (essai par similarité retiré, il remplaçait les relances
      escaladées). Si la boucle d'annonces revient malgré la fin du compte à rebours, borner plutôt le
      nombre de relances consécutives sans appel, quel qu'en soit le motif.
- [ ] Panneau Fichiers : liste de tâches de l'agent affichable dans le panneau (aujourd'hui : dans le fil).
- [ ] `backend/chat/generation.py` dépasse 500 lignes (689) et 4 fonctions > 35 : extraire la lecture du
      moteur (`_element_suivant`, `_abandonner`) et la persistance dans des modules dédiés.
- [ ] `backend/inference/__init__.py` dépasse 500 lignes (669) : à découper (boucle d'outils à part).
- [ ] **Dernière ligne droite du modèle** : relances sur annonce/pause/reste faisable en place
      (`fin_projet.py`), mais sur `todo-final` il finit à 8/9 en épuisant ses 6 relances en pauses sans
      appel. Pistes : consigne de relance qui NOMME le prochain appel attendu (dernier échec vu) ; modèle
      plus fort en agentique ; mesurer le quota optimal.
- [ ] Le choix du modèle « par défaut » reste le favori mudler dans l'UI : passer le huihui en favori.
- [x] **llama-server orphelin à chaque reload du backend natif** (corrigé : `_arreter_moteur` au shutdown) : le processus survit (re-parenté à
      systemd --user), garde le port 8081 et la VRAM, et le nouveau backend se croit « inactif ».
      Mesuré trois fois le 2026-10-01. Le stopper au `shutdown` du lifespan.
- [ ] **Reload natif qui gèle l'API** : `--reload` attend la fin de la génération en cours avant de
      redémarrer ; pendant ce temps l'API ne répond plus. Tests exclus du reload ; envisager
      `--timeout-graceful-shutdown` ou un mode sans reload pour l'usage réel.
- [ ] Garde-fous : analyse lexicale contournable par indirection (`X=/projets; rm -rf $X/b`). Piste
      sérieuse si besoin d'une vraie barrière : un utilisateur Unix par projet dans l'atelier.
- [ ] Projets imbriqués (`client/app`) non gérés : un projet = un sous-dossier direct de la racine.

### 0. Contrat réclamé par la refonte de la conversation (2026-08-26)

Le frontend est écrit et attend ces trois surfaces. Tant qu'elles n'existent pas, l'écran de
sélection d'outils affiche un mode dégradé ASSUMÉ (« sélection non persistée »), il ne simule rien.

- [x] ~~Outil `creer_artefact`~~ — **fait le 2026-08-26**. Sortie conforme au contrat. Le numéro de
      version est attribué par le backend et dérivé du MAGASIN DE FICHIERS (`<id>-vN.<ext>`), sans
      table d'artefacts : le magasin est la seule source qui survive à un redémarrage, là où un
      compteur en mémoire serait reparti à 1 en écrasant l'historique. L'`artefact_id` vient du
      modèle et finit dans un nom de fichier — il est donc normalisé avant tout usage
      (`../../etc/passwd` → `etc-passwd`, vérifié).
- [x] ~~`GET /chat/outils`~~ — **fait**. Coût mesuré avec le tokenizer du modèle chargé ; `null`
      quand aucun ne l'est, jamais 0 — un zéro se lirait « cet outil ne coûte rien », alors qu'un
      outil déclaré occupe la fenêtre à CHAQUE tour.
- [x] ~~`GET`/`PATCH /chat/conversations/{id}/outils`~~ — **fait**, persisté en base (colonne
      additive `chat_reglages.outils_actifs`). `null` = tous et `[]` = aucun restent distincts :
      les confondre priverait d'outils une conversation qui n'a jamais choisi, ou en rendrait à
      celle qui les a tous coupés. Le registre, le socle ET la déclaration au moteur respectent la
      sélection — un prompt qui annonce une capacité absente est le défaut que ce socle existe pour
      supprimer. Un nom inconnu est ignoré à l'usage, jamais refusé à l'enregistrement.
- [x] ~~Porter l'issue d'un appel dans le balisage~~ — **fait le 2026-08-26**. Le harnais écrit
      `<sortie etat="echec">` quand l'appel a échoué, `<sortie>` sinon ; il tient ce fait de
      l'exécution même de l'outil. Côté frontend, l'issue déclarée PRIME et le repli par préfixe ne
      sert plus qu'aux messages enregistrés avant cette date — ce qui permettra de le supprimer un
      jour sans rien casser. La forme sans attribut reste émise pour un succès : un historique relu
      ne doit pas changer d'apparence parce que le format a évolué.
- [ ] Dépendance npm `mermaid` pour le rendu des diagrammes (repli actuel : source colorée).

### 0 bis. Né de la session du 2026-08-26, consigné le 2026-08-27

- [ ] **Le modèle demande la permission d'utiliser un outil qu'il possède.** Mesuré sur un fil réel :
      il écrit « Si tu veux, je peux réécrire le script en utilisant httpx (déjà présent) » et rend
      la main, deux fois de suite. Le harnais relance bien (journal : 1/3, 2/3, 3/3 puis extension
      de budget) mais une demande de permission est une phrase BIEN FORMÉE — elle n'est ni une
      promesse en l'air ni un tour muet, donc elle passe à travers les trois détections.
      À MESURER D'ABORD : ce fil précis échouait parce que `requests` manquait au bac (corrigé
      depuis). Vérifier si le réflexe survit au correctif avant d'ajouter une règle au socle —
      empiler une consigne sur un problème disparu, c'est du contexte payé à chaque tour pour rien.
- [x] ~~**Message de clôture trompeur.**~~ — fait le 2026-11-10 (`_motif_cloture` : borne, promesse, boucle). Quand le harnais clôt sur une promesse non tenue, il
      journalise « Borne de 10 tours d'outils atteinte » alors que ce n'est pas le motif. Purement
      cosmétique aujourd'hui, et c'est exactement le genre de ligne qui enverra sur une fausse piste
      dans six mois. `_cloturer` doit dire POURQUOI il clôt.
- [ ] **Artefact affiché d'un bloc, sans progression.** L'utilisateur voit un écran vide pendant
      toute la génération, puis l'artefact apparaît d'un coup. Proposition non tranchée : afficher
      la carte dès que le NOM de l'outil est connu — au premier fragment — avec une progression,
      comme le fait Claude AI. Le contenu, lui, ne peut pas être diffusé au fil de l'eau sans casser
      l'accumulation des arguments (cf. `_Accumulateur`, corrigé le 2026-08-26).

### 1. Reconnexion de l'interface après une veille

La génération survit désormais au départ du client et se persiste seule (2026-08-16). Il reste la
moitié visible, et c'est ce que l'utilisateur constate en premier :

- [ ] **Au retour de veille, le fil ne se rafraîchit pas** : la réponse est complète en base, mais il
      faut recharger la page pour la voir. C'est le point le plus visible à l'usage mobile.
- [ ] Aucune indication qu'une génération tourne encore quand on revient. `annulation.est_active()`
      le sait déjà côté serveur ; il manque la route et l'affichage.
- [ ] Se rebrancher sur le FLUX d'une génération en cours — et non attendre sa fin — demanderait de
      diffuser vers plusieurs abonnés : la file actuelle n'en sert qu'un.

### 2. Deux habitudes du modèle, à traiter dans le socle

Mesurées sur des appels enregistrés, pas supposées :

- [ ] Le modèle écrit parfois ses fichiers via `executer_python(code=...)` avec un `open().write()` —
      donc avec le double échappement que `ecrire_fichier` existe pour supprimer.
- [ ] Il cite des sources HORS SUJET sans le voir : sur une question de prix, la recherche a ramené
      des articles sur le café, et il les a cités tels quels. La règle d'honnêteté est respectée à la
      lettre — il cite ce que l'outil a rendu — mais rien ne lui fait vérifier la pertinence.

- [ ] Reprendre le scénario exact qui a échoué : « écris-moi une page HTML avec un simulateur »,
      puis « ça ne rend pas bien, corrige ». Ce que la correction doit produire :
      l'appel avec `nom` au lieu de `chemin` **écrit le fichier** ; l'erreur suivante est corrigée
      par `modifier_fichier` et non par une réécriture complète ; aucune annonce de fichier ou de
      carte qui n'existe pas.
- [ ] Vérifier que le bloc « Appel d'outil » affiche un aperçu de cinq lignes et non 12 000 caractères.
- [ ] Si un appel vide réapparaît malgré tout : le journal dit maintenant ce qui a été normalisé et
      ce qui a été refusé comme redite (`logger.info` dans `registre.executer`, `logger.warning` dans
      `_executer_appels`). Lire le journal AVANT de toucher au code.

### 3. Très long contexte — ce que la carte permet vraiment

Le facteur limitant n'est pas le modèle mais le cache KV, et il se calcule à partir du nombre de
couches à **attention pleine** : les architectures hybrides (Qwen3.5/3.8, `linear_attention`) n'en
paient qu'une sur quatre. Chiffres établis sur les `config.json` réels, avec les types de cache que
le binaire chargé sait servir (`q2_0` débloqué le 2026-08-16) :

| cible | modèle | total sur 16 Go |
|---|---|---|
| 262 144 (natif) | Qwen3.8-27B Q3_K_S + KV q2_0 | 15,9 Go — tient |
| 500 000 (YaRN) | Qwen3.5-4B Q8_0 + KV q2_0 | 8,1 Go — large |
| 500 000 | Qwen3.8-27B Q2_K + KV q2_0 | 16,8 Go — dépasse |
| 1 000 000 | aucun modèle correct | — |

- [ ] Trancher : `Qwen3.8-27B` abliterated pour la qualité à 262 k, ou `Qwen3.5-4B` pour aller
      au-delà avec un modèle nettement plus faible. Au-dessus de 262 144, on quitte le contexte
      natif des deux et on extrapole.
- [ ] Exposer le choix du type de cache KV dans les réglages de chargement : `q2_0` divise le cache
      par six par rapport à `f16` et c'est lui qui rend ces fenêtres tenables.

### 4. Défauts moteur mesurés le 2026-08-16

- [x] **Le verrou du moteur restait tenu après déconnexion** (12+ min). Réglé indirectement le
      2026-08-16 : la génération n'étant plus interrompue par le départ du client, elle s'achève
      normalement et libère le verrou.
- [ ] **`/inference/decharger` pendant une génération active fait tomber le backend**, et 15,4 Go de
      VRAM ne sont pas rendus. Récupéré par `wsl --shutdown`. Le déchargement doit refuser tant
      qu'une génération tient le verrou, ou l'interrompre proprement — jamais planter.

### 5. Longueur des réponses — leviers restants

Mesuré : **rien dans l'application ne raccourcit les réponses** (quatre cellules, 6 389 à 7 904
caractères, la chaîne complète avec harnais donnant la plus longue). Les hypothèses « c'est
l'échantillonnage » puis « c'est le harnais » ont toutes deux été réfutées par la mesure.

- [x] Reprise d'une réponse coupée par la fenêtre — `finish_reason` était perdu par la chaîne
- [ ] Aligner l'échantillonnage par défaut sur les recommandations Qwen3 (temp 0.6 / top_p 0.95 /
      top_k 20, sans pénalité de répétition) — **+14 % mesuré**, modeste mais gratuit.
- [ ] Regarder le prompt système de la conversation : c'est le levier non mesuré qui reste.
- [ ] Considérer une quantification supérieure à Q3_K_S pour le modèle utilisé.

### 6. Captures d'écran et fichiers dans les conversations

- [ ] Joindre un fichier non-image à un message (les images passent depuis le 2026-08-15)
- [ ] Transmettre au modèle chargé dès qu'il sait les lire, quel que soit le modèle

**La règle demandée, et elle est structurante** : l'application **ne bloque pas** et **n'affiche
aucun message générique** du type « ce modèle ne prend pas en charge les images ». Elle transmet. Si
le modèle chargé n'a pas de tour de vision, c'est **lui** qui répond qu'il ne voit rien, avec ses
mots. Une interface qui refuse à sa place se trompera tôt ou tard sur ce dont le modèle est capable.

### 7. Charger un MoE en conditions réelles

- [ ] Charger le 35B-A3B et mesurer : VRAM occupée, RAM, débit
- [ ] Comparer au plan calculé — le déport des experts récupère-t-il les 6 Go inutilisés ?

Planifiable depuis le 2026-08-15 (`largeur_ffn_active` sérialisée), **jamais chargé**. Tout le code
de déport existe et est couvert par des tests unitaires ; aucune mesure ne l'a validé.

### 8. Vérifications restées en suspens

- [ ] GGUF en plusieurs parts : correctif écrit et poussé, **jamais éprouvé** sur un vrai
      téléchargement découpé
- [ ] Sondage du profil machine ramené de 2 s à 10–15 s (appel NVML à chaque passage)

### 9. Dette de style relevée par le linter

- [ ] **`superviseur.compter_contexte` fait 43 lignes** (max 35) —
      `backend/inference/engines_adapters/superviseur.py:306`. Relevé le 2026-08-26 en linterant le
      fichier pour une autre raison ; la fonction est antérieure et n'a pas été touchée depuis, donc
      ce n'est pas une régression. Extraire les helpers plutôt que relever la borne.
- [x] ~~`inference/harnais.py` non câblé~~ — fait le 2026-08-26 : la conduite (état de boucle,
      relances, budget) a été déplacée dans `harnais.py`, le transport reste dans `__init__.py`.
- [ ] **`inference/__init__.py` reste au-dessus de 500 lignes**, avec `_diffuser_complet` à 44 et
      `_boucle_outils` à 46 (contre 62 avant le découpage). Ce qui reste à sortir relève du
      transport, pas de la conduite.
- [ ] **`chat/generation.py` fait 541 lignes** (max 500), avec `preparer` et `diffuser` à 36 lignes
      et `_construire_contexte` à 45. Relevé le 2026-08-26 en y remplaçant une seule ligne ; aucune
      de ces fonctions n'a été touchée.

## Backlog

- [ ] **Compose par plateforme** : `docker-compose.windows.yml` / `docker-compose.linux.yml` choisis
      par `COMPOSE_FILE` dans le `.env` non suivi. Proposé, non tranché — en attendant, la syntaxe
      GPU fait le va-et-vient sur `main` à chaque pull, et `main` porte la forme Windows.
- [x] **Authentification HTTP** posée dans nginx (2026-08-16), activée par `ECHOHUB_AUTH_USER` et
      `ECHOHUB_AUTH_HASH` dans le `.env`. Vérifiée à travers le tunnel : 401 sans identifiants sur
      la page comme sur l'API, 200 avec. Seul `127.0.0.1` en est exempté — le healthcheck du
      conteneur, qui échouerait sinon en permanence.
- [ ] **Authentification APPLICATIVE** : celle de nginx protège l'accès, pas les données. Elle est
      globale (un seul compte), sans session ni révocation, et le mot de passe voyage à chaque
      requête. Suffisante pour un accès personnel distant, insuffisante dès qu'il y a plusieurs
      utilisateurs ou un partage.
- [ ] **Le tunnel « quick » Cloudflare change d'URL à chaque redémarrage** et meurt avec le
      processus. Pour une adresse stable : tunnel nommé (compte Cloudflare + domaine), ou Tailscale
      via `acces-distant.ps1` une fois l'accès physique à la machine retrouvé.
- [ ] `_boucle_outils` fait 44 lignes au lieu des 35 de la norme. La découper imposerait de faire
      transiter trois valeurs à travers un générateur ; écart assumé, à revoir si la fonction grossit.
- [ ] Option de désactivation des CUDA graphs : livrée le 2026-08-15, jamais utilisée en pratique.
- [ ] ccremote (`../ccremote`, branche `local-models`) : l'orchestrateur exige des identifiants
      Claude. Trois voies proposées, aucune tranchée.
- [ ] Nettoyage disque : ~57 Go récupérables (image v1, volumes, venv vLLM 0.21.0 non transposable —
      ses shebangs portent des chemins absolus).

## Terminé — session du 2026-08-16

- [x] Fins de ligne forcées en LF (`.gitattributes`) — un pull Windows cassait le conteneur
- [x] Interface utilisable au téléphone : composeur, tiroirs, écran Modèles
- [x] Le harnais n'abandonne plus un appel d'outil détecté au second tour
- [x] Un tour de clôture garantit une réponse quand les trois tours ont demandé un outil
- [x] Socle et schémas d'outils en anglais ; parsing tolérant aux balises fermantes manquantes
- [x] Modale d'artefact : plus de débordement, en largeur comme en hauteur
- [x] Trois outils de fichier — écrire, lire, modifier — au lieu de tout passer par `executer_python`
- [x] Résultats d'outils en rôle `tool`, contenu nu, au lieu d'un préfixe inventé et imitable
- [x] Aperçu de cinq lignes à l'écriture, compaction à huit lignes dans l'historique renvoyé au moteur
- [x] Alias d'arguments : un synonyme ne fait plus jeter le travail du modèle
- [x] `EchecOutil` : l'échec d'un outil est porté par le type, plus deviné sur un préfixe de texte
- [x] Le balisage d'appel du modèle ne repart plus au moteur dans son propre texte
- [x] Un appel déjà échoué n'est pas rejoué à l'identique tant que rien d'autre n'a abouti
- [x] `harnais_outils.py` extrait, `_resoudre_outils` (code mort, 44 lignes) supprimé

## Terminé — sessions précédentes

- [x] L2 : exécution Python confinée, un bac à sable par conversation (2026-08-15)
- [x] L3 : artefacts dans le fil — présentation, modale agrandissable, aperçu HTML cloisonné
- [x] L5+L6 : coût en tokens d'une image mesuré via mtmd, repli sans tour de vision
- [x] L10 : outils cessés d'être repassés au moteur après un tour avec résultats ; langue imposée
- [x] Reconstruction complète de l'application (v1 abandonnée), planificateur, chat, harnais,
      panneau de contexte, écran Modèles (2026-08-14 au 2026-08-15)
