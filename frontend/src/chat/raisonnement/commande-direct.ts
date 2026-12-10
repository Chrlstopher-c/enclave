/*
 * Sortie en direct des commandes de l'agent (3.3), reçue par le flux de génération et lue par la ligne d'action.
 *
 * Magasin externe (`useSyncExternalStore`) : le flux (`useGeneration`) et la ligne d'action ne partagent aucun
 * parent. Le balisage `<outil>` ne porte pas d'identifiant d'appel : la commande vivante est rattachée à l'action
 * `run_command` en cours, qui est unique (les outils s'exécutent l'un après l'autre). Sans événement (backend
 * antérieur), rien ne s'affiche de plus : la ligne garde son rendu ordinaire.
 */

import { useSyncExternalStore } from 'react';
import type { EtatCommandeAgent, EvenementSortieCommande } from '../api/contrats-commandes-agent';

export interface CommandeVivante {
  readonly commandeId: string;
  readonly appelId: string;
  readonly etat: EtatCommandeAgent;
  readonly sortie: string;
  readonly code: number | null;
}

/* Une sortie sans fin (`tail -f`) ne doit pas faire grossir la page sans borne : on garde la fin. */
const SORTIE_MAX = 200_000;

let derniere: CommandeVivante | null = null;
const abonnes = new Set<() => void>();

function publier(suivante: CommandeVivante | null): void {
  derniere = suivante;
  abonnes.forEach((rappel) => rappel());
}

export function recevoirSortieCommande(evenement: EvenementSortieCommande): void {
  const meme = derniere !== null && derniere.commandeId === evenement.commande_id;
  const sortie = `${meme && derniere !== null ? derniere.sortie : ''}${evenement.sortie ?? ''}`;
  publier({
    commandeId: evenement.commande_id,
    appelId: evenement.appel_id,
    etat: evenement.etat,
    sortie: sortie.length > SORTIE_MAX ? sortie.slice(-SORTIE_MAX) : sortie,
    code: evenement.code ?? null,
  });
}

/** Nouveau tour ou flux coupé : la commande précédente n'appartient plus à l'écran. */
export function oublierCommandeVivante(): void {
  if (derniere !== null) {
    publier(null);
  }
}

/** Mise à jour locale après un geste de l'utilisateur, sans attendre l'événement du serveur. */
export function marquerCommande(commandeId: string, etat: EtatCommandeAgent): void {
  if (derniere !== null && derniere.commandeId === commandeId) {
    publier({ ...derniere, etat });
  }
}

function abonner(rappel: () => void): () => void {
  abonnes.add(rappel);
  return (): void => {
    abonnes.delete(rappel);
  };
}

/** La commande vivante, seulement pour une action réellement en cours ; `null` sinon. */
export function useCommandeVivante(actionEnCours: boolean): CommandeVivante | null {
  const commande = useSyncExternalStore(abonner, () => derniere, () => null);
  return actionEnCours ? commande : null;
}
