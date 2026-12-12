# Fonction — Blender (outil `blender`)

**Ce que ça fait** : le modèle écrit du code `bpy` ; il est exécuté par Blender en fond dans l'atelier, dans le bac de
la conversation. Les fichiers produits (PNG, MP4, `.blend`, `.glb`…) sont balayés et déposés dans le magasin, avec leur id.

**Comment ça marche aujourd'hui** (`backend/outils/blender.py`) :
- Arguments : `script` (obligatoire, code Python bpy), `blend_file` (optionnel, un `.blend` du bac), `timeout_s`
  (défaut 600, borné à 3600).
- Commande envoyée à l'atelier : `blender -b [fichier.blend] --python-exit-code 1 --python-expr <script>`, chaque argument
  cité par `shlex` (le script n'est jamais interpolé dans un shell).
- Le script passe `garde_fous.verifier_code_python`, comme `executer_python`.
- Exécution : `bac_a_sable.executer_commande_confinee(commande, racine, timeout_s)` → client `atelier.py` → conteneur
  `echohub-atelier`. Un atelier injoignable rend `exit_code: -1` et un message actionnable, sans plantage.
- Sortie : `exit_code`, `duration`, stdout/stderr tronqués, `files_produced: <nom> (id …)`.
- Profil projet : pas de balayage (les fichiers restent dans le dossier du projet, comme `executer_python`).

**Rendu** : CPU seulement (le GPU est tenu par le LLM). Cycles avec `device='CPU'`, ou Workbench. Pas d'Eevee (OpenGL).
Vidéo : `file_format='FFMPEG'`, `ffmpeg.format='MPEG4'`, `ffmpeg.codec='H264'`, puis `render(animation=True)`.

**Binaire** : `atelier/Dockerfile`, Blender officiel (`BLENDER_VERSION`, 5.3.1) + ffmpeg. Build : voir le rapport de
la modification ; le conteneur n'est pas reconstruit par cette modification.

**Présentation** : `show_file` (`presenter_fichier.py`) avec `fichier_id`, ou avec `url` (lien http/https, carte cliquable).
Types whitelistés dans `fichiers/politique.py` : `video/mp4`, `video/webm`, `audio/mpeg`, `audio/wav`, `audio/ogg`,
`model/gltf-binary`, `application/x-blender`, en plus des types existants.

**Limites connues** : pas de test contre un vrai Blender (atelier simulé dans les tests). `.blend` n'a pas de type MIME
dans `mimetypes` : `blender.py` l'enregistre (`application/x-blender`) et la liste blanche l'accepte.
