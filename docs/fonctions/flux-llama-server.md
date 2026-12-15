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
