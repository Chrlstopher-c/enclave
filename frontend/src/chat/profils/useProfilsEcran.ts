/*
 * Câblage des profils sur l'écran du chat : état, modale de gestion, et choix d'un profil qui ouvre le projet
 * quand le profil travaille en mode projet et que la conversation n'en a pas encore.
 */

import { useState } from 'react';
import { useProfils, type EtatProfils } from './useProfils';

export interface EtatProfilsEcran {
  readonly etat: EtatProfils;
  readonly modaleOuverte: boolean;
  readonly ouvrirModale: () => void;
  readonly fermerModale: () => void;
  readonly choisir: (id: string) => void;
}

export interface LienProjet {
  readonly projet: string | null;
  readonly ouvrirProjet: () => void;
}

export function useProfilsEcran(conversationId: string | null): {
  readonly profils: EtatProfils;
  readonly brancher: (lien: LienProjet) => EtatProfilsEcran;
} {
  const profils = useProfils(conversationId);
  const [modaleOuverte, setModaleOuverte] = useState<boolean>(false);
  const brancher = ({ projet, ouvrirProjet }: LienProjet): EtatProfilsEcran => ({
    etat: profils,
    modaleOuverte,
    ouvrirModale: () => setModaleOuverte(true),
    fermerModale: () => setModaleOuverte(false),
    choisir: (id: string): void => {
      void profils.choisir(id).then((profil): void => {
        if (profil?.mode_projet === true && projet === null) {
          setModaleOuverte(false);
          ouvrirProjet();
        }
      });
    },
  });
  return { profils, brancher };
}
