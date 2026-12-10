/*
 * État des profils sur l'écran du chat : le catalogue, le profil de la conversation active, et les gestes
 * (choisir, créer, modifier, supprimer). L'état affiché est toujours celui que le serveur a écrit.
 *
 * `revision` augmente à chaque choix de profil : le projet et Haiku de la conversation ont pu changer
 * (un profil sans mode projet retire le projet), les panneaux qui les lisent se rechargent sur ce signal.
 */

import { useCallback, useEffect, useState } from 'react';
import { messageErreur } from '../api/client';
import { journal } from '../api/journal';
import {
  choisirProfilConversation,
  creerProfil,
  listerProfils,
  lireProfilConversation,
  modifierProfil,
  supprimerProfil,
  type EditionProfil,
  type Profil,
} from './api-profils';

const CLE_DERNIER = 'echohub.profil.dernier';
const PROFIL_PAR_DEFAUT = 'conversation';

export interface EtatProfils {
  readonly profils: readonly Profil[];
  /** Profil lié à la conversation active, `null` = réglages propres (« Personnalisé »). */
  readonly actif: string | null;
  readonly revision: number;
  readonly erreur: string | null;
  readonly choisir: (id: string | null) => Promise<Profil | null>;
  readonly creer: (edition: EditionProfil) => Promise<Profil | null>;
  readonly modifier: (id: string, edition: EditionProfil) => Promise<boolean>;
  readonly supprimer: (id: string) => Promise<boolean>;
}

/** Dernier profil choisi : celui que prend une nouvelle conversation (« Conversation » au tout premier usage). */
export function dernierProfil(): string {
  try {
    return window.localStorage.getItem(CLE_DERNIER) ?? PROFIL_PAR_DEFAUT;
  } catch {
    return PROFIL_PAR_DEFAUT;
  }
}

function retenir(id: string): void {
  try {
    window.localStorage.setItem(CLE_DERNIER, id);
  } catch (cause) {
    journal.avertissement('dernier profil non mémorisé', cause);
  }
}

function useActif(conversationId: string | null, revision: number): [string | null, (id: string | null) => void] {
  const [actif, setActif] = useState<string | null>(null);
  useEffect((): (() => void) | undefined => {
    setActif(null);
    if (conversationId === null) {
      return undefined;
    }
    const controleur = new AbortController();
    lireProfilConversation(conversationId, controleur.signal)
      .then(setActif)
      .catch((cause: unknown): void => {
        if (!controleur.signal.aborted) {
          journal.avertissement('profil de la conversation non servi', cause);
        }
      });
    return (): void => controleur.abort();
  }, [conversationId, revision]);
  return [actif, setActif];
}

/* Exécute un geste, rend son erreur lisible, et recharge le catalogue après coup. */
function useGeste(recharger: () => Promise<void>, setErreur: (e: string | null) => void) {
  return useCallback(
    async <T,>(action: () => Promise<T>, repli: T): Promise<T> => {
      setErreur(null);
      try {
        const resultat = await action();
        await recharger();
        return resultat;
      } catch (cause) {
        journal.erreur('geste sur les profils refusé', cause);
        setErreur(messageErreur(cause));
        return repli;
      }
    },
    [recharger, setErreur],
  );
}

/* Lier la conversation à un profil : met à jour le profil actif, signale la révision, retient le choix. */
function useChoisir(
  conversationId: string | null,
  geste: ReturnType<typeof useGeste>,
  profils: readonly Profil[],
  setActif: (id: string | null) => void,
  setRevision: (maj: (r: number) => number) => void,
): (id: string | null) => Promise<Profil | null> {
  return useCallback(
    (id: string | null): Promise<Profil | null> =>
      geste(async (): Promise<Profil | null> => {
        if (conversationId === null) {
          return null;
        }
        const lie = await choisirProfilConversation(conversationId, id);
        setActif(lie);
        setRevision((r) => r + 1);
        if (lie !== null) {
          retenir(lie);
        }
        return profils.find((p) => p.id === lie) ?? null;
      }, null),
    [geste, conversationId, setActif, setRevision, profils],
  );
}

export function useProfils(conversationId: string | null): EtatProfils {
  const [profils, setProfils] = useState<readonly Profil[]>([]);
  const [revision, setRevision] = useState<number>(0);
  const [erreur, setErreur] = useState<string | null>(null);
  const [actif, setActif] = useActif(conversationId, revision);

  const recharger = useCallback(async (): Promise<void> => setProfils(await listerProfils()), []);
  useEffect((): void => {
    recharger().catch((cause: unknown): void => journal.avertissement('profils non servis', cause));
  }, [recharger]);
  const geste = useGeste(recharger, setErreur);

  const choisir = useChoisir(conversationId, geste, profils, setActif, setRevision);

  return {
    profils, actif, revision, erreur, choisir,
    creer: useCallback((e: EditionProfil) => geste(() => creerProfil(e), null), [geste]),
    modifier: useCallback(
      (id: string, e: EditionProfil) => geste(async () => (await modifierProfil(id, e), true), false), [geste]),
    supprimer: useCallback((id: string) => geste(async () => (await supprimerProfil(id), true), false), [geste]),
  };
}
