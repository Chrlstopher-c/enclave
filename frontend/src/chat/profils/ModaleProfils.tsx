/*
 * Gestion des profils : liste à gauche, éditeur à droite. Créer, modifier, supprimer, et appliquer un profil à la
 * conversation ouverte. Modifier un profil change toutes ses conversations dès leur tour suivant.
 */

import { useEffect, useState, type ReactElement } from 'react';
import { Button, Modal, cn } from '../../shared/design';
import type { EditionProfil, Profil } from './api-profils';
import { degradeProjet } from '../conversation/groupes-conversations';
import { EditeurProfil } from './EditeurProfil';
import type { EtatProfils } from './useProfils';

const NOUVEAU = '__nouveau__';

export interface ModaleProfilsProps {
  readonly etat: EtatProfils;
  readonly ouvert: boolean;
  readonly onFermer: () => void;
  /** Appliquer le profil à la conversation ouverte (gère aussi l'ouverture du projet si besoin). */
  readonly onUtiliser: (id: string) => void;
}

function edition(profil: Profil): EditionProfil {
  const { id: _id, ...reste } = profil;
  return reste;
}

function vierge(modele: Profil | undefined): EditionProfil {
  return { ...(modele === undefined ? DEFAUT : edition(modele)), nom: 'Nouveau profil' };
}

const DEFAUT: EditionProfil = {
  nom: 'Nouveau profil', style: '', outils: null, mode_projet: false, hybride: false,
  parametres: { temperature: 0.6, top_p: 0.95, top_k: 20, min_p: 0, penalite_repetition: 1, penalite_presence: 0.5,
    max_tokens: null, sequences_arret: [], graine: null },
};

function ListeProfils({ etat, selection, onSelection }: {
  readonly etat: EtatProfils;
  readonly selection: string;
  readonly onSelection: (id: string) => void;
}): ReactElement {
  return (
    <nav className="flex shrink-0 flex-col gap-1 lg:w-60">
      {etat.profils.map((profil) => (
        <button key={profil.id} type="button" onClick={() => onSelection(profil.id)}
          className={cn('flex min-h-[44px] items-center gap-2.5 rounded-lg border px-2 py-1.5 text-left',
            'transition-colors duration-fast',
            selection === profil.id ? 'border-border-strong bg-surface' : 'border-transparent hover:bg-surface')}>
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-xs font-semibold text-white"
            style={{ background: degradeProjet(profil.nom) }}>{profil.nom.charAt(0).toUpperCase()}</span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-medium text-text">{profil.nom}</span>
            <span className="block truncate text-2xs text-text-3">
              {profil.mode_projet ? 'Projet' : 'Conversation'} · {profil.outils === null ? 'tous les outils'
                : `${profil.outils.length} outils`}
            </span>
          </span>
          {etat.actif === profil.id && <span className="shrink-0 rounded-full bg-accent-soft px-1.5 text-2xs text-accent">ici</span>}
        </button>
      ))}
      <button type="button" onClick={() => onSelection(NOUVEAU)}
        className={cn('flex min-h-[44px] items-center gap-2.5 rounded-lg border border-dashed border-border-strong px-2',
          'py-1.5 text-[13px] text-text-2 transition-colors hover:bg-surface hover:text-text',
          selection === NOUVEAU && 'bg-surface text-text')}>
        <span className="flex h-7 w-7 items-center justify-center rounded-md bg-surface-2">+</span>
        Nouveau profil
      </button>
    </nav>
  );
}

function Pied({ selection, sale, valide, actif, onSupprimer, onUtiliser, onEnregistrer }: {
  readonly selection: string;
  readonly sale: boolean;
  readonly valide: boolean;
  readonly actif: boolean;
  readonly onSupprimer: () => void;
  readonly onUtiliser: () => void;
  readonly onEnregistrer: () => void;
}): ReactElement {
  const [confirmer, setConfirmer] = useState<boolean>(false);
  useEffect((): void => setConfirmer(false), [selection]);
  const existant = selection !== NOUVEAU;
  return (
    <div className="flex w-full flex-wrap items-center justify-between gap-2">
      <div>
        {existant && (
          <Button size="sm" variant={confirmer ? 'danger' : 'ghost'} onBlur={() => setConfirmer(false)}
            onClick={() => (confirmer ? onSupprimer() : setConfirmer(true))}>
            {confirmer ? 'Confirmer la suppression' : 'Supprimer'}
          </Button>
        )}
      </div>
      <div className="flex gap-2">
        {existant && !actif && (
          <Button size="sm" variant="secondary" disabled={sale} onClick={onUtiliser}
            title={sale ? 'Enregistrer d’abord' : undefined}>Utiliser ici</Button>
        )}
        <Button size="sm" variant="primary" disabled={!sale || !valide} onClick={onEnregistrer}>
          {existant ? 'Enregistrer' : 'Créer'}
        </Button>
      </div>
    </div>
  );
}

function useBrouillon(etat: EtatProfils, ouvert: boolean) {
  const [selection, setSelection] = useState<string>(NOUVEAU);
  const [brouillon, setBrouillon] = useState<EditionProfil>(DEFAUT);
  const choisir = (id: string): void => {
    const profil = etat.profils.find((p) => p.id === id);
    setSelection(profil === undefined ? NOUVEAU : id);
    setBrouillon(profil === undefined ? vierge(etat.profils.find((p) => p.id === selection)) : edition(profil));
  };
  useEffect((): void => {
    if (ouvert) {
      choisir(etat.actif ?? etat.profils[0]?.id ?? NOUVEAU);
    }
    // Réinitialiser à l'ouverture seulement : le brouillon en cours ne doit pas sauter à chaque rechargement.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ouvert]);
  const reference = etat.profils.find((p) => p.id === selection);
  const sale = reference === undefined || JSON.stringify(edition(reference)) !== JSON.stringify(brouillon);
  return { selection, brouillon, setBrouillon, choisir, sale };
}

export function ModaleProfils({ etat, ouvert, onFermer, onUtiliser }: ModaleProfilsProps): ReactElement {
  const { selection, brouillon, setBrouillon, choisir, sale } = useBrouillon(etat, ouvert);
  const enregistrer = async (): Promise<void> => {
    if (selection === NOUVEAU) {
      const cree = await etat.creer(brouillon);
      if (cree !== null) {
        choisir(cree.id);
      }
    } else {
      await etat.modifier(selection, brouillon);
    }
  };
  const supprimer = async (): Promise<void> => {
    if (await etat.supprimer(selection)) {
      choisir(etat.profils.find((p) => p.id !== selection)?.id ?? NOUVEAU);
    }
  };
  const pied = (
    <Pied selection={selection} sale={sale} valide={brouillon.nom.trim().length > 0} actif={etat.actif === selection}
      onSupprimer={() => void supprimer()} onUtiliser={() => onUtiliser(selection)}
      onEnregistrer={() => void enregistrer()} />
  );
  return (
    <Modal open={ouvert} onClose={onFermer} title="Profils" size="xl" footer={pied}>
      {etat.erreur !== null && <p className="mb-3 text-2xs text-critical">{etat.erreur}</p>}
      <div className="flex flex-col gap-4 lg:flex-row">
        <ListeProfils etat={etat} selection={selection} onSelection={choisir} />
        <div className="min-w-0 flex-1 lg:max-h-[65vh] lg:overflow-y-auto lg:pr-2">
          <EditeurProfil brouillon={brouillon} onChanger={setBrouillon} />
        </div>
      </div>
    </Modal>
  );
}
