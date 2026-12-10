/*
 * Sortie en direct d'une commande lancée par l'agent (`run_command`), émise dans le flux de génération (lot D,
 * docs/refonte-harnais-contrats.md § Commandes longues). Nommé `commande_shell` : `commande` est déjà l'état
 * d'une commande du chat (`/compact`).
 */

export type EtatCommandeAgent = 'en_cours' | 'en_fond' | 'terminee' | 'arretee';

export interface EvenementSortieCommande {
  type: 'commande_shell';
  commande_id: string;
  appel_id: string;
  etat: EtatCommandeAgent;
  /** Ajout incrémental depuis l'événement précédent, pas la sortie entière. */
  sortie: string;
  code: number | null;
}
