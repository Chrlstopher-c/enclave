/*
 * Débit du modèle pour la barre du haut : la mesure EN DIRECT pendant qu'une réponse s'écrit, sinon celle de la
 * dernière réponse ; et la série des dernières réponses de la conversation pour la courbe. Tout vient des mesures
 * réelles (messages enregistrés, activité du moteur), rien n'est lissé ni inventé.
 */

import type { MessageChat } from './api/contrats';
import type { ActiviteRecue } from './conversation/useGeneration';

const POINTS = 14;

export interface DebitConversation {
  readonly debit: number | null;
  readonly serie: readonly number[];
  readonly enDirect: boolean;
}

export function debitConversation(
  messages: readonly MessageChat[],
  activite: ActiviteRecue | null,
  genere: boolean,
): DebitConversation {
  const mesures = messages
    .map((m) => m.tokens_par_seconde)
    .filter((v): v is number => v !== null && v > 0)
    .slice(-POINTS);
  const direct = genere ? activite?.activite.tokens_par_seconde ?? null : null;
  const enDirect = direct !== null && direct > 0;
  return {
    debit: enDirect ? direct : mesures[mesures.length - 1] ?? null,
    serie: enDirect ? [...mesures, direct].slice(-POINTS) : mesures,
    enDirect,
  };
}
