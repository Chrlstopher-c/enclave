# Socle du mode réel (mode local v3, E2.1)

Prompt système d'une conversation qui travaille sur la vraie machine par les outils que Noctis exécute
(`controle/contrat/outils-externes.md`). Le socle de l'atelier (`backend/outils/socle.py`) ne change pas.

## Où
- `backend/outils/socle_reel.py` : `construire_reel(noms, modele, maison, dossier, prompt_conversation, aujourdhui)`.
  Blocs stables (règles de base, système, prudence, façon de travailler, usage des outils, qualité, maison, prompt de
  la conversation), puis `FRONTIERE`, puis l'environnement (dossier réel, git, date). Le mode de permission n'y est
  jamais : un changement de mode part en rappel `[harness]` au début du tour (préfixe en cache intact).
  Plus de « conteneur isolé » ni de « build here without asking ». `decouper(entete)` redonne les blocs par titre.
  v3 : « Façon de travailler » planifie (`suivre_taches`), avance sans demander « je continue ? », prouve chaque
  livrable, demande par `ask_user` (2-4 options). Ces puces ne citent un outil que s'il est déclaré (`_travail`).
  « Prudence » : action irréversible ou vraie décision → `ask_user` si déclaré, sinon une question courte en texte ;
  sinon il avance seul (`_prudence`). Test : `tests/test_socle_reel_v3.py`.
  Le bloc « Qualité » donne les règles de code, de design (deux thèmes) et de one-shot (README de 5 lignes).
- `backend/outils/descriptions_reel.py` : descriptions des 10 outils délégués, 70 mots au plus (quoi, quand, quand
  pas, contrainte, puis `Example:` avec un appel court aux noms et arguments publics). `appliquer(descriptions)` les
  pose sur les déclarations.
- `backend/outils/socle_detail.py` : `detail_par_bloc` ; total = somme des blocs, `None` sans tokenizer.
- `backend/agent/socle_agent.py` : `bloc_socle(..., contexte_tokens=N)` : skills triés par récence (date du
  `SKILL.md`), 1 % du contexte, description à 120 caractères, reste compté ; sans `contexte_tokens`, comportement atelier.
- `GET /chat/conversations/{id}/contexte` : ajoute `blocs: [{nom, jetons}]` (dont « Définitions d'outils ») et
  `blocs_total`.
- `GET /chat/socle/contexte` : la même mesure sans conversation (socle réel à vide, `prompt_socle_a_vide` dans
  `backend/outils/__init__.py`, historique vide par `contexte_hors_session` dans `backend/chat/generation.py`), pour le
  volet Configuration de Noctis hors session. Mesure par `_mesure_contexte` (routes.py), partagée avec `/contexte`.

## Mesure
Test de budget (`tests/test_socle_reel_v3.py`) : caractères / 3, faute de tokenizer dans l'environnement de test.
Socle à vide = prompt des 15 noms déclarés (10 délégués, 4 internes, `ask_user`) + définitions JSON des 14 outils.
Par bloc, prompt seul (maison vide, sans projet) :

| Bloc | caractères | ~jetons (÷3) |
|---|---|---|
| Règles de base | 1 458 | 486 |
| Système | 602 | 201 |
| Prudence | 1 095 | 365 |
| Façon de travailler | 1 971 | 657 |
| Usage des outils | 1 001 | 334 |
| Qualité | 514 | 171 |
| Environnement (sans projet) | 149 | 50 |
| Prompt, total | 6 802 | ~2 267 |
| Définitions des 14 outils | 12 521 | ~4 174 |
| **Socle à vide** | | **~6 440** (plafond 8 k) |

Le ÷3 surestime le JSON des définitions (v2 mesurée au tokenizer Qwen : 3 071 jetons pour ces 14 outils). Mesure
réelle à refaire avec `GET /contexte` sur une session chargée. Plus les définitions externes de Noctis (≤ 600 caractères
chacune).

## Branchement
`registre.session_reelle(conversation_id)` = la conversation a des outils délégués ou définis par Noctis
(`externes.configuration`). Alors `prompt_systeme(..., conversation_id)` rend `construire_reel` et
`registre.descriptions` applique `descriptions_reel.appliquer` ; sinon atelier inchangé.
Reste : `SuperviseurInference` n'a pas de `compter_tokens` public (`/outils` rend toujours `null`).
