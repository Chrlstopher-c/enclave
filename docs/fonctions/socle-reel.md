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
  La liste « Available tools » a été retirée (les définitions la portent). Le bloc « Qualité » donne les règles de code, de design (deux thèmes) et de one-shot (README de 5 lignes).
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
Mesure réelle (`GET /chat/socle/contexte`, tokenizer Qwen, 2026-12-15) : **8 797 jetons avant**, dont « Maison de
l'agent » 2 228 (skills de la machine, hors de ce module). Cible : ≤ 8 000 au total.

Test de budget (`tests/test_socle_reel_v3.py`) : (caractères du prompt sans maison + définitions JSON) / facteur, plus
la maison, ≤ 8 000. Facteur = `CARACTERES_AVANT / (8797 - MAISON_JETONS)` = 19 323 / 6 569 ≈ 2,94 caractères par
jeton (calibré sur le texte d'avant). Pas de tokenizer dans l'environnement de test.

Par bloc, jetons mesurés avant (serveur) et estimés après (caractères × ratio du bloc avant ; **à remesurer** avec
`GET /chat/socle/contexte` après déploiement, le tokenizer n'étant pas joignable ici) :

| Bloc | caractères avant → après | jetons avant → après (est.) |
|---|---|---|
| Règles de base (`socle.py`, hors module) | 1 458 → 1 458 | 406 → 406 |
| Système | 602 → 460 | 139 → ~106 |
| Prudence | 1 095 → 833 | 265 → ~202 |
| Façon de travailler | 1 971 → 1 420 | 464 → ~334 |
| Usage des outils | 1 001 → 633 | 324 → ~205 |
| Qualité | 514 → 440 | 131 → ~112 |
| Environnement | 149 → 149 | 43 → 43 |
| Maison de l'agent (hors module) | — | 2 228 → 2 228 |
| Définitions des 14 outils | 12 521 → 11 265 | 4 899 → ~4 408 |
| **Total** | 19 323 → 16 670 | 8 797 → **~7 900 (est.)** |

Les blocs comptés seuls font 8 899 jetons avant (somme) contre 8 797 au total : le total serveur est la référence.
Marge après réduction : ~100 jetons seulement. Les définitions des 4 outils hors `descriptions_reel.py`
(`suivre_taches`, `recuperer_page`, `mcp_appeler`, `chercher_outil`) et leurs paramètres ne se réduisent pas ici.
Plus les définitions externes de Noctis (≤ 600 caractères chacune).

## Branchement
`registre.session_reelle(conversation_id)` = la conversation a des outils délégués ou définis par Noctis
(`externes.configuration`). Alors `prompt_systeme(..., conversation_id)` rend `construire_reel` et
`registre.descriptions` applique `descriptions_reel.appliquer` ; sinon atelier inchangé.
Reste : `SuperviseurInference` n'a pas de `compter_tokens` public (`/outils` rend toujours `null`).
