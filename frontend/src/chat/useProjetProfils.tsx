/*
 * Projet et profils de la conversation, assemblés pour l'écran du chat : le choix d'un profil peut retirer le
 * projet ou ouvrir sa modale, et l'en-tête reçoit le sélecteur de profil avec les actions du projet.
 */

import type { ReactElement } from 'react';
import { ModaleProfils, SelecteurProfil, useProfilsEcran } from './profils';
import { ModaleProjet, useProjetEcran, type EtatProjetEcran } from './projet';

export interface EtatProjetProfils extends EtatProjetEcran {
  readonly actions: EtatProjetEcran['actions'] & { readonly profil: ReactElement };
  /** Modales du projet et des profils, rendues ensemble par l'écran. */
  readonly modales: ReactElement;
}

export function useProjetProfils(conversationId: string | null): EtatProjetProfils {
  const { profils, brancher } = useProfilsEcran(conversationId);
  const projet = useProjetEcran(conversationId, profils.revision);
  const ecran = brancher({ projet: projet.liaison.projet, ouvrirProjet: projet.actions.onProjet });
  const selecteur = (
    <SelecteurProfil profils={profils.profils} actif={profils.actif} onChoisir={ecran.choisir}
      onGerer={ecran.ouvrirModale} />
  );
  const modales = (
    <>
      <ModaleProjet etat={projet.liaison} ouvert={projet.modaleOuverte} onFermer={projet.fermerModale} />
      <ModaleProfils etat={profils} ouvert={ecran.modaleOuverte} onFermer={ecran.fermerModale}
        onUtiliser={ecran.choisir} />
    </>
  );
  return { ...projet, actions: { ...projet.actions, profil: selecteur }, modales };
}
