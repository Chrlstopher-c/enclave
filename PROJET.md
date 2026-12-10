# PROJET — Refonte du harnais d'agent d'EchoHub v2

## Pourquoi
Avec Qwen 3.8 35B-A3B, l'agent d'EchoHub tourne en rond, perd du temps dans des commandes bloquantes et cache ce qu'il
pense. L'audit du 25/11/2026 en donne la cause : un harnais construit pour des 9B qui s'arrêtaient trop tôt, donc fait
pour les POUSSER (≈ 20 relances « agis maintenant », ≈ 9 200 jetons de consignes fixes, contradictions avec les
outils réels). Un 35B n'a plus besoin d'être poussé : il faut le laisser décider, vérifier, demander ou s'arrêter.

## Pour qui
Chris, depuis le navigateur (tour ou portable), sur des tâches de code et de recherche confiées à un modèle local.

## Référence
- **Noctis / Claude Code** : la barre à atteindre (contrat court, le modèle décide, commandes en fond, affichage clair).
- **Hermes Agent** (Nous Research) : bonnes pratiques mesurées le 25/11 sur le même modèle — T1 en 2 min 09 contre
  7 min 54 pour EchoHub. On en reprend les idées, pas le code.
- Audit, essai et chiffres : mémoire `audit-harnais-2026-11-25`, journaux `/home/trinity/essais/hermes/journaux/`.

## Décisions
- Le harnais reste le NÔTRE, écrit et maîtrisé ici (Chris, 25/11).
- L'agent travaille TOUJOURS dans un conteneur, jamais sur la machine réelle (Chris, 25/11).
- Modèle de référence : Qwen 3.8 35B-A3B abliterated, 100K de contexte, réglage mesuré du 25/11.
- On mesure avant et après chaque lot sur le même banc ; un lot qui ne fait pas mieux est retiré.
- Une correction par problème : on remplace les mécanismes empilés, on n'en ajoute pas un de plus.

## Plan

### Épique 0 — Banc du harnais (d'abord, pour mesurer)
- **0.1** Banc rejouable de 5 tâches (dont T1 API + tests, T2 serveur en fond), dossier neuf à chaque essai, journal
  JSONL par essai (appels, durée, relances, résultat vérifié par script). *Fait quand* : `bancs/harnais/lancer.sh`
  sort un tableau avant/après ; référence actuelle enregistrée.

### Épique 1 — Un contrat court et une seule voix
- **1.1** Socle réécrit : identité, environnement, règles essentielles, sans méthode répétée ni doublon d'AWARENESS.
  *Fait quand* : prompt + schémas ≤ 5 000 jetons en mode projet (mesuré via /tokenize), contre 9 200.
- **1.2** Une seule langue pour les outils : noms, valeurs et sorties. *Fait quand* : un test parcourt schémas et
  sorties et ne trouve aucune valeur française (`en_cours`, `lancer`, « Code de retour »…).
- **1.3** Relances réduites à trois, bornées : réponse vide, annonce sans appel (une fois), vérification avant de
  conclure. Le harnais parle avec UNE voix balisée, jamais en se faisant passer pour l'utilisateur. *Fait quand* : les
  autres relances sont supprimées du code et le banc ne régresse pas.
- **1.4** Le modèle peut finir un tour en posant une question ou en se déclarant bloqué, sans être relancé.
- **1.5** Outils déclarés = outils utilisables : vérification au démarrage (recherche web joignable, délégation
  seulement en mode hybride), consignes cohérentes avec l'environnement (pnpm, chemins, troncature).

### Épique 2 — Des outils qui se vérifient eux-mêmes
- **2.1** Écriture de fichier en un coup, non diffusée, dont le retour dit : relu, vérifié par le linter, fichiers
  touchés.
- **2.2** Correction par remplacement exact, avec le diff renvoyé (remplace les retouches successives).
- **2.3** Résultats de commande structurés : code de sortie et son sens, début ET fin de la sortie (40 % / 60 %),
  sortie complète sur disque avec son chemin.
- **2.4** Un seul anti-boucle : même appel, même erreur ou cycle A-B-A-B → une note au 3e, puis changement de stratégie
  imposé. Remplace les 8 mécanismes actuels. *Fait quand* : le cas « Copyrighting » rejoué s'arrête avant 30 appels.
- **2.5** Outils rares chargés à la demande (recherche d'outils) au lieu d'être tous dans le prompt.

### Épique 3 — Maîtriser le temps
- **3.1** Commande avec délai réglable par le modèle et sortie visible en direct dans le chat.
- **3.2** Passage automatique en fond au-delà d'un seuil, avec avis de fin glissé au tour suivant.
- **3.3** Boutons « Passer en fond » et « Arrêter » sur une commande en cours ; « Arrêter » tue vraiment la commande
  dans l'atelier. *Fait quand* : une commande sans fin (`tcpdump`) est arrêtée en moins de 2 s depuis l'interface.
- **3.4** Un seul gestionnaire de processus de fond (fusion avec `serveur_fond`, qui est déjà le meilleur des deux).

### Épique 4 — Un conteneur riche et décrit
- **4.1** Image de l'atelier complétée : pnpm, uv, Rust, Go, une base de données légère ; place disque vérifiée.
- **4.2** Bloc d'environnement généré au démarrage : système, versions installées, ports, adresse d'aperçu, dossiers
  accessibles.
- **4.3** La maison de l'agent (`~agent`) visible depuis le shell, ou retirée des consignes.
- **4.4** Mémoire injectée seulement quand elle concerne la tâche (recherche), au lieu de 6 souvenirs fixes.

### Épique 5 — Voir ce que fait l'agent
- **5.1** Chat : réflexion repliée et lisible en direct, une ligne par action, réponse finale hors de la carte de
  commande — à la manière de Noctis. Design discuté avec Chris avant de produire.
- **5.2** Artefacts reliés à la visionneuse existante, ouverts depuis le chat.
- **5.3** Découpe de la boucle d'agent (`inference/__init__.py`, 1 126 lignes) en fichiers par responsabilité.

## Ordre
0 → 1 → 2 → 3 → 4 → 5. Chaque lot : stories en parallèle par des agents Haiku 5.5 (chacun son worktree, tests écrits
d'abord), mesure sur le banc 0.1, puis validation par Chris sur un vrai essai avant le lot suivant. Le design de 5.1
passe par une discussion avec Chris, puis par Opus.
