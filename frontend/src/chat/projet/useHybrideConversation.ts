/*
 * Mode hybride de la conversation : le modèle local pilote, Claude Haiku écrit le code.
 *
 * Coupé par défaut. Tant qu'il est actif, le harnais refuse au modèle local toute écriture au-delà d'un petit
 * correctif : d'où le bouton, pour lui rendre la main. L'état affiché est toujours celui que le serveur a écrit.
 */

import { useCallback, useEffect, useState } from 'react';
import { journal } from '../api/journal';
import { changerHybride, lireHybride } from './api-projet';

export interface EtatHybride {
  readonly hybride: boolean;
  readonly basculer: () => void;
}

export function useHybrideConversation(conversationId: string | null, revision = 0): EtatHybride {
  const [hybride, setHybride] = useState<boolean>(false);
  useEffect((): (() => void) | undefined => {
    setHybride(false);
    if (conversationId === null) {
      return undefined;
    }
    const controleur = new AbortController();
    lireHybride(conversationId, controleur.signal)
      .then(setHybride)
      .catch((cause: unknown): void => {
        if (!controleur.signal.aborted) {
          journal.avertissement('mode hybride de la conversation non servi', cause);
        }
      });
    return (): void => controleur.abort();
  }, [conversationId, revision]);
  const basculer = useCallback((): void => {
    if (conversationId === null) {
      return;
    }
    changerHybride(conversationId, !hybride)
      .then(setHybride)
      .catch((cause: unknown): void => journal.erreur('mode hybride refusé', cause));
  }, [conversationId, hybride]);
  return { hybride, basculer };
}
