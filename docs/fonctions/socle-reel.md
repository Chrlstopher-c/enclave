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
  La liste « Available tools » a été retirée (les définitions la portent). Le bloc « Qualité » donne les règles de code, de design (deux thèmes) et de one-shot (README de 5 lignes). Le bloc « Usage des outils » dit qu'un serveur de dev écoute sur 0.0.0.0 (`--host 0.0.0.0` ou `--bind 0.0.0.0`), pour être joignable depuis un autre poste (budget estimé 7 726, plafond 7 800).
- `backend/outils/descriptions_reel.py` : descriptions des 10 outils délégués, 70 mots au plus (quoi, quand, quand
  pas, puis `Example:` avec un appel court aux arguments requis). `appliquer(descriptions)` les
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
Mesure réelle du texte de 81186c3 (`GET /chat/socle/contexte`, tokenizer Qwen, 2026-12-15) : **8 468 jetons**, dont
2 228 pour « Maison de l'agent » (skills de la machine, hors de ce module). Ce texte pèse 16 670 caractères (prompt
5 405 + définitions 11 265). Calibrage : 16 670 / (8 468 − 2 228) ≈ **2,67 caractères par jeton** (les définitions
JSON pèsent plus de jetons que la prose ; l'ancien facteur 2,94 était faux).

Itération 2 (mode réel, banc A : Qwen 6/10 contre Haiku 9/10) : prompt 4 128 + définitions 10 422 = 14 550 caractères,
soit **~7 680 jetons estimés**, cible ≤ 7 800. Non mesuré ici (pas de tokenizer dans l'environnement) : à remesurer.
Le test (`tests/test_socle_reel_v3.py`) applique ce calibrage : (caractères du prompt sans maison + définitions JSON)
/ 2,67 + 2 228 ≤ 7 800.

Consignes ajoutées (banc A) : rester dans le dossier de travail, jamais `find /` ni `find ~` ; explorer avec les outils,
agir, vérifier avant de conclure ; n'appeler que les outils déclarés. Jetons repris : redites (demande `ask_user`
répétée, compaction, recherche web, conseil `chercher_outil`), descriptions et exemples d'appel raccourcis (l'exemple
reste, le test l'exige).

Par bloc, jetons estimés (caractères × 1 / 2,67) :

| Bloc | caractères 81186c3 → it2 | jetons it2 (est.) |
|---|---|---|
| Règles de base (`socle.py`, hors module) | 1 458 → 1 458 | ~546 |
| Système | 460 → 210 | ~79 |
| Prudence | 833 → 693 | ~260 |
| Façon de travailler | 1 420 → 838 | ~314 |
| Usage des outils | 633 → 449 | ~168 |
| Qualité | 440 → 349 | ~131 |
| Environnement | 149 → 108 | ~40 |
| Maison de l'agent (hors module) | — | 2 228 (mesuré) |
| Définitions (14 outils, dont 4 hors `descriptions_reel.py`) | 11 265 → 10 422 | ~3 900 |
| **Total** | 16 670 → 14 550 | **~7 680 (est.)** |

Les 4 définitions hors `descriptions_reel.py` (`suivre_taches`, `recuperer_page`, `mcp_appeler`, `chercher_outil`)
et leurs paramètres, ainsi que les paramètres des outils délégués, ne se réduisent pas ici. Plus les définitions
externes de Noctis (≤ 600 caractères chacune).

## Branchement
`registre.session_reelle(conversation_id)` = la conversation a des outils délégués ou définis par Noctis
(`externes.configuration`). Alors `prompt_systeme(..., conversation_id)` rend `construire_reel` et
`registre.descriptions` applique `descriptions_reel.appliquer` ; sinon atelier inchangé.
Reste : `SuperviseurInference` n'a pas de `compter_tokens` public (`/outils` rend toujours `null`).
