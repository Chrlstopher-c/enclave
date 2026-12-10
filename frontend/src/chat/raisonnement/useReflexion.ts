/*
 * Comportement d'un bloc de réflexion : ouvert tant qu'il s'écrit, replié à sa fin, et sa durée réelle.
 *
 * La durée n'existe pas dans le texte enregistré : elle est MESURÉE ici, du premier rendu en cours jusqu'à la
 * fermeture du bloc, et retenue pour la session (clé : début du texte) afin de survivre au remplacement du
 * brouillon par le message enregistré. Un bloc relu sans mesure n'affiche pas de durée — rien n'est estimé.
 */

import { useEffect, useRef, useState } from 'react';

const DUREES = new Map<string, number>();

function cleDe(texte: string): string {
  return texte.trimStart().slice(0, 120);
}

export interface EtatReflexion {
  readonly ouvert: boolean;
  readonly basculer: () => void;
  readonly secondes: number | null;
}

export function useReflexion(texte: string, enCours: boolean): EtatReflexion {
  const [choix, setChoix] = useState<boolean | null>(null);
  const debut = useRef<number | null>(enCours ? Date.now() : null);
  const [secondes, setSecondes] = useState<number | null>(() => DUREES.get(cleDe(texte)) ?? null);

  useEffect((): void => {
    if (enCours && debut.current === null) {
      debut.current = Date.now();
    }
    if (!enCours && debut.current !== null) {
      const mesure = (Date.now() - debut.current) / 1000;
      debut.current = null;
      DUREES.set(cleDe(texte), mesure);
      setSecondes(mesure);
      setChoix(null);
    }
  }, [enCours, texte]);

  const ouvert = choix ?? enCours;
  return { ouvert, basculer: (): void => setChoix(!ouvert), secondes };
}
