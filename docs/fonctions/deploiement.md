# Déploiement d'EchoHub sur la tour

Le backend en service est monté en direct dans le conteneur `echohub-v2` depuis `/mnt/projects/echohub-v2`
(branche `mode-projet`). Pour déployer : fusionner la branche de travail dans `mode-projet`, puis `docker restart echohub-v2`.

## Un redémarrage décharge le modèle
`docker restart echohub-v2` arrête llama-server : le modèle chargé quitte la mémoire GPU (`/api/inference/etat` → `inactif`).
Chris doit pouvoir ouvrir une session locale à tout moment : **recharger le modèle juste après le redémarrage**, avant toute autre étape.

1. Avant : vérifier qu'aucune génération ne tourne (`nvidia-smi` à 0 %, aucun `POST …/generer` récent dans `docker logs`) ;
   noter le modèle actif (`/api/inference/etat`, champ `modele`).
2. Redémarrer le conteneur, attendre « Application startup complete » dans les journaux.
3. Recharger le même modèle par son plan éprouvé : `POST /api/inference/plans-eprouves/{identifiant encodé}/charger` (sans corps).
   Un plan éprouvé n'est pas un `PlanDeChargement` : ne pas le renvoyer à `/inference/charger` (422).
4. Attendre `etat: pret` sur `/api/inference/etat` (environ 3 min pour un 35B).
