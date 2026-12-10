/*
 * Gestes de l'utilisateur sur une commande de l'agent en cours (3.3) — routes du lot D :
 * `POST /commandes/{id}/fond` (passer en fond) et `POST /commandes/{id}/arreter` (tuer son groupe de processus).
 * `fetch` direct plutôt que `postJson` : la réponse peut être un 204 sans corps, que `postJson` lirait en JSON.
 */

import { ErreurApi, lireErreur } from '../api/client';
import { journal } from '../api/journal';

export type GesteCommande = 'fond' | 'arreter';

export async function agirSurCommande(commandeId: string, geste: GesteCommande): Promise<void> {
  let reponse: Response;
  try {
    reponse = await fetch(`/api/commandes/${encodeURIComponent(commandeId)}/${geste}`, { method: 'POST' });
  } catch (cause) {
    journal.erreur(`commande ${commandeId} : geste « ${geste} » non envoyé`, cause);
    throw new ErreurApi(0, 'reseau_indisponible', 'Le backend est injoignable.', 'Vérifier que le service tourne.');
  }
  if (!reponse.ok) {
    const erreur = await lireErreur(reponse);
    journal.erreur(`commande ${commandeId} : geste « ${geste} » refusé (${reponse.status})`, erreur.message);
    throw erreur;
  }
}
