# Refonte du harnais — contrats entre lots (25/11/2026)

Plan : `PROJET.md`. Ce fichier fixe ce que les lots parallèles se promettent. Toute évolution d'un contrat se note ici.

## Propriété des fichiers (un seul agent par fichier)
| Lot | Possède | Stories |
|---|---|---|
| A — outils | `backend/outils/**` SAUF `executer_commande.py`, `serveur_fond.py`, `socle.py`, `__init__.py`, `environnement.py`, `awareness.py` | 1.2, 1.5, 2.1, 2.2, 2.3 (Python), 2.5 |
| B — boucle | `backend/inference/**` SAUF `engines_adapters/` | 1.3, 1.4, 2.4, 5.3 |
| C — socle (orchestrateur) | `backend/outils/socle.py`, `backend/outils/__init__.py`, `backend/outils/environnement.py`, `backend/outils/awareness.py`, `backend/agent/**` | 1.1, 4.2, 4.3, 4.4 |
| D — temps | `backend/outils/executer_commande.py`, `backend/outils/serveur_fond.py`, `atelier/**`, nouvelles routes `backend/commandes_fond/**` | 2.3 (commandes), 3.1, 3.2, 3.4, 4.1, API de 3.3 |
| F — affichage | `frontend/src/chat/**` | 5.1, 5.2, boutons de 3.3 |
| G — banc | `bancs/harnais/**` | 0.1 |

## Langue des outils (1.2)
Noms, arguments, VALEURS d'énumération et SORTIES d'outils : en anglais. Ex. statuts de tâche `todo|in_progress|done|blocked`,
actions de fond `start|logs|stop|list`, en-têtes de sortie `exit_code`, `stdout`, `stderr`. Les messages pour Chris (UI)
restent en français.

## Résultat de commande (2.3, lots A et D)
Texte rendu au modèle :
```
exit_code: <n> (<sens court : ok | error | killed by signal 15 | timeout | moved to background>)
duration: <s>s
stdout (<N> chars, showing first 40% + last 60%):
<…>
[full output: <chemin dans le conteneur>]
stderr: idem
```
Troncature commune : `backend/outils/contrat.py::tronque_debut_fin(texte, limite)` (lot A la fournit ; D l'importe).

## Commandes longues (3.x, lots D et F)
- Outil `run_command` : argument `timeout_s` (défaut 120, max 1800). Au-delà de `FOND_AUTO_S` = 60 s sans fin, la commande
  passe en fond toute seule ; le modèle reçoit `exit_code: none (moved to background, id <commande_id>)` et un avis de fin
  est glissé au début de son tour suivant quand elle se termine (lot D fournit `commandes_fond.avis_en_attente(conversation_id)`,
  lot B l'appelle au début de chaque tour).
- Événement du flux SSE (lot D l'émet, lot F l'affiche) :
  `{"type": "commande_shell", "commande_id": str, "appel_id": str, "etat": "en_cours"|"en_fond"|"terminee"|"arretee", "sortie": str (ajout incrémental), "code": int|null}`
- Routes (lot D) : `POST /commandes/{commande_id}/fond` (passer en fond), `POST /commandes/{commande_id}/arreter` (tue le
  groupe de processus dans l'atelier, < 2 s), `GET /commandes?conversation_id=` (liste).

## Voix du harnais (1.3, lot B)
Une seule forme : message `system` court commençant par `[harness]`. Jamais en rôle `user`, jamais collé dans un résultat d'outil.

## Fin de tour (1.4, lot B + C)
Un tour qui se termine par une question à l'utilisateur, ou par `blocked: <raison>`, n'est jamais relancé.

## Tests
Dans le conteneur (code monté) : `docker exec -w /app echohub-v2 python -m pytest -q backend/<domaine>`.
Front : `cd frontend && bun run typecheck && bun run test` (scripts du package.json).
NE JAMAIS redémarrer le conteneur : le banc de référence tourne sur le code chargé en mémoire.

## Écarts constatés à l'intégration (25/11/2026)
- Événement SSE renommé `commande_shell` (collision avec `EvenementCommande` de `/compact`).
- Voix du harnais : le gabarit Qwen n'accepte un `system` qu'en tête ; `[harness]` passe donc en rôle `user` à la
  frontière moteur, préfixe conservé. Accepté (même choix qu'Hermes).
- `run_command` gagne `background` (interne `en_fond`) pour une commande connue comme longue.
