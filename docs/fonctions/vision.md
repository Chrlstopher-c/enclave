# Fonction — Vision (images vues par le modèle)

**Ce que ça fait** : le modèle regarde les images. Chris en joint ; ses outils en produisent (rendu Blender, fichier
montré par `show_file`, image écrite par `executer_python` ou `executer_commande`, capture d'un serveur MCP). Le
projecteur de vision (`mmproj*.gguf`, posé à côté des poids) est chargé sur le GPU avec le modèle.

**Comment ça marche aujourd'hui**

- **Chargement, llama-server** (`engines_adapters/adaptateur_llama_server.py`, `processus_llama_server.py`) : le projecteur
  du dossier du modèle (`inference/projecteur.py`, `projecteur_du_dossier`) donne `--mmproj <fichier> --mmproj-offload`.
  Sans projecteur, la ligne de commande est inchangée.
- **Budget VRAM** (`inference/planner/vision.py`) : le planificateur retire du budget la taille réelle du projecteur plus
  un tampon d'encodage de 4769 Mio (`TAMPON_ENCODAGE_IMAGE_OCTETS`). `DemandeDeChargement.octets_projecteur` est rempli
  par `inference/api.py` (`_avec_projecteur`) avant chaque `planifier` ou `degrader`.
- **Cache d'experts d'un plan éprouvé** : le `moe_cache_mib` stocké n'est pas modifié ; à l'exécution, le superviseur
  (`_avec_reserve_vision`) le diminue de la même réserve. Le plan stocké reste celui d'origine, donc un rechargement ne
  soustrait pas deux fois.
- **Envoi** (`inference/engines_adapters/images_moteur.py`, `messages_pour_moteur`) : chaque `PartieImageChemin` devient une
  partie `image_url` en data URI, encodée au dernier moment. Sans projecteur chargé, l'image devient une ligne factuelle
  dans le texte du message (repli, jamais un format refusé par le moteur).
- **Images d'outil** : `ContexteExecution.images_produites` (`outils/contrat.py`) reçoit les images produites pendant un
  appel : `presenter_fichier` (show_file), le balayage du bac de `executer_python`, `executer_commande` et `blender` (hors
  mode projet), et les captures MCP (écrites dans `<bac>/captures-mcp/`). `images_du_tour` (`inference/appels.py`) rend
  ensuite ces images dans un message `user` qui suit le message `tool` :
  « Image produite par l'outil X : » suivi des parties image. Le message `tool` reste du texte.
- **Taille** : seules les images de 3 Mo au plus (`TAILLE_IMAGE_MAX`) partent au modèle et au fil ; une plus grosse est
  journalisée et laissée de côté. Sans projecteur, le modèle ne reçoit qu'une ligne factuelle (repli de `messages_pour_moteur`).
- **Fil de Noctis** : `executer_appels` rend, sur l'événement de résultat, la clé `images` (pièces `{nom, mime, base64}`,
  `images_pour_fil`) ; `jouer_appels` la relaie, `MoteurChat._flux` (`inference/moteur.py`) la garde, puis
  `ImagesGeneration` (`chat/port_inference.py`, normalisé par `chat/adaptation_inference.py`) devient la trame SSE
  `event: images` (`EvenementImages`, `chat/modeles.py`), émise juste après le fragment qui porte le résultat texte.
  Côté Noctis, la trame `images` est rangée par `imagesOutil` (`poste/session/local/images-locales.ts`) en `image`
  `origine: 'outil'`, juste après le `resultat_outil`.
- Le navigateur MCP (`echohub-navigateur`) tourne avec `--image-responses allow` : la capture revient dans `mcp_appeler`.
- **Conscience** : `EtatMoteur.vision` ne vaut `True` que si le projecteur est chargé. Alors seulement, le prompt système
  reçoit `BLOC_VISION` (`outils/__init__.py`, `avec_bloc_vision`) ; `chat/generation.py` lit ce drapeau.
  Ce bloc envoie le modèle vers le navigateur `playwright` (`browser_take_screenshot` via `mcp_appeler`) pour voir une
  page web, jamais un script maison (12/12 : sans cette consigne, et avec « you cannot see images » dans la description
  de `mcp_appeler`, Qwen 4 écrivait son propre script Playwright : 258 s pour une capture).

**Limites connues**

- En mode projet, le balayage du bac est désactivé : une image produite par `executer_python`, `executer_commande` ou
  `blender` n'est pas rendue au modèle. `show_file` et les captures MCP le sont.
- Les captures MCP d'un projet sont écrites dans le dossier du projet (`captures-mcp/`).
- Les images ne reviennent que dans la génération en cours. Un tour suivant ne revoit que le texte de l'historique.
- Le chemin bindings (`adaptateur_llama_cpp.py`) garde son propre projecteur (`MTMDChatHandler`, marge de 6 Gio) et ne
  lève pas `vision` : le prompt n'annonce rien sur ce chemin.
- Le tampon d'encodage (4769 Mio) vient d'une mesure sur un autre projecteur. Il n'est pas mesuré pour ce modèle.
