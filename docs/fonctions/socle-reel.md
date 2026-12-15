# Socle du mode réel (mode local v2, E4.1)

Prompt système d'une conversation qui travaille sur la vraie machine par les outils que Noctis exécute
(`controle/contrat/outils-externes.md`). Le socle de l'atelier (`backend/outils/socle.py`) ne change pas.

## Où
- `backend/outils/socle_reel.py` : `construire_reel(noms, modele, maison, dossier, prompt_conversation, aujourdhui)`.
  Blocs stables (règles de base, système, prudence, façon de travailler, usage des outils, maison, prompt de la
  conversation), puis `FRONTIERE`, puis l'environnement (dossier réel, git, date). Le mode de permission n'y est jamais :
  un changement de mode part en rappel `[harness]` au début du tour (préfixe en cache intact).
  Plus de « conteneur isolé » ni de « build here without asking ». `decouper(entete)` redonne les blocs par titre.
- `backend/outils/descriptions_reel.py` : descriptions des 10 outils délégués, 70 mots au plus (quoi, quand, quand
  pas, contrainte). `appliquer(descriptions)` les pose sur les déclarations.
- `backend/outils/socle_detail.py` : `detail_par_bloc` ; total = somme des blocs, `None` sans tokenizer.
- `backend/agent/socle_agent.py` : `bloc_socle(..., contexte_tokens=N)` : skills triés par récence (date du
  `SKILL.md`), 1 % du contexte, description à 120 caractères, reste compté ; sans `contexte_tokens`, comportement atelier.
- `GET /chat/conversations/{id}/contexte` : ajoute `blocs: [{nom, jetons}]` (dont « Définitions d'outils ») et
  `blocs_total`.

## Mesure (tokenizer de Qwen4-35B-A3B chargé, maison vide)
Règles de base 340, Système 139, Prudence 234, Travail 361, Outils 235, Maison 846, Environnement ~46, définitions de
14 outils (10 délégués + 4 internes) 3 071 : ~5,3 k jetons, plus les définitions externes de Noctis (≤ 600 caractères
chacune). Plafond 8 k respecté.

## Branchement
`registre.session_reelle(conversation_id)` = la conversation a des outils délégués ou définis par Noctis
(`externes.configuration`). Alors `prompt_systeme(..., conversation_id)` rend `construire_reel` et
`registre.descriptions` applique `descriptions_reel.appliquer` ; sinon atelier inchangé.
Reste : `SuperviseurInference` n'a pas de `compter_tokens` public (`/outils` rend toujours `null`).
