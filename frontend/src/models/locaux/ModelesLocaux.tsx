/*
 * Modèles présents sur le disque, en tableau (direction Vercel, 2026-11-13) : favoris d'abord, puis les autres.
 * Chaque ligne se déplie sur son détail ; l'inventaire du disque (dossiers non inscrits) suit le tableau.
 */

import type { ReactElement } from 'react';
import { cn } from '../../shared/design';
import type { ModeleEnregistre } from '../api/types';
import type { BudgetMemoire } from '../faisabilite/evaluation';
import { DossiersNonInscrits } from './DossiersNonInscrits';
import { COLONNES, LigneModele } from './LigneModele';
import { useInventaireDisque } from './useInventaireDisque';
import type { EtatModelesLocaux } from './useModelesLocaux';

export interface ModelesLocauxProps {
  etat: EtatModelesLocaux;
  budget: BudgetMemoire;
  /**
   * Le chargement appartient au domaine `inference` : cet écran délègue et ne construit aucun plan.
   * Absent, le bouton n'apparaît pas — mieux vaut pas d'action qu'une action qui ne mène nulle part.
   */
  onCharger?: (modele: ModeleEnregistre) => void;
}

function Tableau({ titre, modeles, ligne }: {
  titre: string;
  modeles: readonly ModeleEnregistre[];
  ligne: (modele: ModeleEnregistre) => ReactElement;
}): ReactElement | null {
  if (modeles.length === 0) {
    return null;
  }
  return (
    <section className="eh-entre space-y-3">
      <h2 className="text-md font-semibold tracking-tight text-text">
        {titre} <span className="font-normal text-text-3">· {modeles.length}</span>
      </h2>
      <div className="overflow-x-auto rounded-lg border border-border bg-bg shadow-1">
        <div className="min-w-[760px]">
          <div className={cn(COLONNES, 'border-b border-border bg-surface px-4 py-2.5 text-xs text-text-3')}>
            <span /><span>Modèle</span><span>Format</span><span>Taille</span><span>Sur ta carte</span>
            <span className="text-right">Action</span>
          </div>
          {modeles.map(ligne)}
        </div>
      </div>
    </section>
  );
}

export function ModelesLocaux({ etat, budget, onCharger }: ModelesLocauxProps): ReactElement {
  // L'inventaire du disque vit à côté du registre : il montre ce qui OCCUPE, là où le registre montre ce qui est
  // CHARGEABLE. Un dossier refusé restait sinon invisible et indestructible.
  const disque = useInventaireDisque();
  const supprimerDuDisque = (modele: ModeleEnregistre): void => {
    const dossier = disque.dossiers.find((candidat) => candidat.depot === modele.depot);
    disque.supprimerDossier(dossier?.dossier ?? modele.depot);
    etat.rafraichir();
  };
  if (etat.liste.length === 0 && disque.dossiers.length === 0) {
    return (
      <p className="py-10 text-center text-sm text-text-2">
        {etat.chargement ? 'Lecture du registre…' : 'Aucun modèle sur le disque. La recherche est à côté.'}
      </p>
    );
  }
  const ligne = (modele: ModeleEnregistre): ReactElement => (
    <LigneModele key={modele.id} modele={modele} budget={budget} onCharger={onCharger} onOublier={etat.oublier}
      onSupprimerDisque={supprimerDuDisque} onBasculerFavori={etat.basculerFavori} />
  );
  // Les favoris sont SÉPARÉS, pas seulement triés en tête : un ordre différent ne se remarque plus en défilant.
  return (
    <div className="space-y-8">
      <Tableau titre="Favoris" modeles={etat.liste.filter((m) => m.favori)} ligne={ligne} />
      <Tableau titre={etat.liste.some((m) => m.favori) ? 'Autres modèles' : 'Sur ce disque'}
        modeles={etat.liste.filter((m) => !m.favori)} ligne={ligne} />
      {disque.erreur !== null && <p className="text-xs text-critical">{disque.erreur}</p>}
      <DossiersNonInscrits dossiers={disque.dossiers} onSupprimer={disque.supprimerDossier} />
    </div>
  );
}
