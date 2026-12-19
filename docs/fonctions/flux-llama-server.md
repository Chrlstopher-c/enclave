# Flux de génération llama-server

Entrée : `backend/inference/engines_adapters/adaptateur_llama_server.py` (`_lire_flux`), décodage d'un événement SSE dans
`evenements_llama_server.py`.

## Comment ça marche
- Le serveur tourne avec `--reasoning-format none` : la réflexion reste dans `content`, entre `<think>` et `</think>`.
- Le gabarit de chat Qwen écrit `<think>` à la fin du prompt ; c'est llama-server qui le rend en tête du flux, dans le
  premier événement de contenu.
- Ce premier événement porte aussi `prompt_progress` (`return_progress`). `_lire_flux` émet la progression ET laisse passer
  le contenu du même événement. Perdre cet événement supprime le `<think>` ouvrant : la réflexion est alors stockée
  comme réponse, collée au titre, et seul le `</think>` orphelin la trahit (constaté le 2026-12-15, tous les tours
  d'une conversation Qwen 4, effort `high`).
- Test : `inference/tests/test_relecture_contexte.py::test_le_think_ouvrant_porte_par_prompt_progress_n_est_pas_perdu`.
- Un message déjà stocké sans `<think>` ouvrant reste lisible : `visible()` et `extraction.ts` traitent le `</think>` orphelin.
- Décodage spéculatif MTP : `construire_commande` (`processus_llama_server.py`, `_arguments_mtp`) ajoute
  `--spec-type draft-mtp --spec-draft-n-max 2` quand l'en-tête GGUF déclare `qwen4exp.nextn_predict_layers > 0` (Qwen 4).
  Autre architecture ou fichier illisible : rien. Coût ~850 Mio de VRAM, gain mesuré dans `docs/bancs/2026-12-18-mtp-qwen4.md`.
  Test : `engines_adapters/tests/test_mtp_llama_server.py`.

## Binaire et balises selon le modèle (19/12/2026)
- Trois binaires : standard (`/opt/llama-server/llama-server`), hotexperts (plan avec `moe_cache_mib`), et
  `llama-server-recent` (llama.cpp amont compilé dans l'image, source dans `/data/models/.echohub/src-recent`) pour les
  architectures de `ARCHITECTURES_BINAIRE_RECENT` (aujourd'hui `nemochonk`, Mistral 5 Nano). Choix dans `construire_commande`.
- Mistral écrit `[THINK]…[/THINK]` : `evenements_llama_server._baliser_reflexion` les rend en `<think>…</think>`.
- Plan éprouvé Mistral 5 Nano UD-IQ3_XXS : 3 blocs d'experts en VRAM (9, 18, 20), paquets 512, 100K q8_0,
  `LLAMA_ARG_LOAD_MODE=none` (en mmap la RAM ne suffit pas, le SSD est relu à chaque jeton : 2 tok/s).
  Mesuré : 4,8 tok/s en écriture, ~117 tok/s en lecture sur 1 000 jetons, 11,1 Go de VRAM.
