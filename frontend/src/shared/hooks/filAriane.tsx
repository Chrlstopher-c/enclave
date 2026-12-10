/*
 * Fil d'Ariane de l'application : ce que l'écran actif veut montrer dans la barre du haut (projet, conversation,
 * débit du modèle et sa série). L'écran le POSE, l'en-tête le LIT : aucun des deux ne connaît l'autre.
 */

import {
  createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactElement, type ReactNode,
} from 'react';

export interface FilAriane {
  readonly projet: string | null;
  readonly titre: string | null;
  /** Débit en jetons par seconde : en direct pendant une réponse, sinon celui de la dernière. */
  readonly debit: number | null;
  /** Débits des dernières réponses (et le direct en dernier point), pour la mini-courbe. */
  readonly serie: readonly number[];
  readonly enDirect: boolean;
}

interface ValeurFil {
  readonly fil: FilAriane;
  readonly poser: (fil: FilAriane) => void;
  /** Quitter l'écran efface le lieu (projet, titre) mais garde la dernière mesure de débit, que Système montre. */
  readonly quitter: () => void;
}

const VIDE: FilAriane = { projet: null, titre: null, debit: null, serie: [], enDirect: false };
const POINTS_MAX = 40;

const Contexte = createContext<ValeurFil>({ fil: VIDE, poser: () => undefined, quitter: () => undefined });

export function FournisseurFilAriane({ children }: { readonly children: ReactNode }): ReactElement {
  const [fil, setFil] = useState<FilAriane>(VIDE);
  // Pendant une réponse, chaque mesure en direct s'ajoute à la série : la courbe bouge au rythme du modèle.
  const poser = useCallback((suivant: FilAriane): void => setFil((precedent) => {
    if (!suivant.enDirect || suivant.debit === null) {
      return suivant;
    }
    const base = precedent.enDirect ? precedent.serie : suivant.serie.slice(0, -1);
    const serie = base[base.length - 1] === suivant.debit ? base : [...base, suivant.debit].slice(-POINTS_MAX);
    return { ...suivant, serie };
  }), []);
  const quitter = useCallback((): void => setFil((f) => ({ ...f, projet: null, titre: null, enDirect: false })), []);
  const valeur = useMemo(() => ({ fil, poser, quitter }), [fil, poser, quitter]);
  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>;
}

/** Lecture, pour la barre du haut et l'écran Système. */
export function useFilAriane(): FilAriane {
  return useContext(Contexte).fil;
}

/** Écriture, pour l'écran actif : le lieu est effacé quand l'écran disparaît, la mesure de débit reste. */
export function usePoserFilAriane(fil: FilAriane): void {
  const { poser, quitter } = useContext(Contexte);
  const cle = `${fil.projet}|${fil.titre}|${fil.debit}|${fil.enDirect}|${fil.serie.join(',')}`;
  useEffect((): void => {
    poser(fil);
  }, [poser, cle]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect((): (() => void) => () => quitter(), [quitter]);
}
