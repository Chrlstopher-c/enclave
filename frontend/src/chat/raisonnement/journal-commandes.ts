/*
 * Journal des commandes de l'agent, relu dans ses réponses : ce que l'onglet Terminal de l'espace de travail
 * affiche. Rien n'est inventé — chaque ligne est un appel d'outil réellement enregistré dans le fil.
 */

import { segmenterReponse } from './extraction';
import { lireAppel } from './lecture-appel';

const OUTILS_SHELL = new Set(['executer_commande', 'run_command', 'executer_python', 'run_python', 'serveur_fond']);

export interface CommandeJournal {
  readonly commande: string;
  readonly sortie: string;
  readonly etat: 'termine' | 'en_cours' | 'echec' | 'interrompu';
  readonly python: boolean;
}

/** Les commandes des réponses données, de la plus ancienne à la plus récente, au plus `limite`. */
export function journalCommandes(contenus: readonly string[], limite = 40): CommandeJournal[] {
  const lignes: CommandeJournal[] = [];
  for (const contenu of contenus) {
    for (const segment of segmenterReponse(contenu).raisonnements) {
      if (segment.convention !== 'outil') {
        continue;
      }
      const appel = lireAppel(segment.texte, !segment.complet);
      if (appel === null || !OUTILS_SHELL.has(appel.nom)) {
        continue;
      }
      lignes.push({ commande: appel.cible ?? appel.entree.split('\n')[0] ?? '', sortie: appel.sortie,
        etat: appel.etat, python: appel.nom.includes('python') });
    }
  }
  return lignes.slice(-limite);
}
