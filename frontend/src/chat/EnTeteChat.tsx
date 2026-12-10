/*
 * Barre d'outils de la conversation (direction Vercel, 2026-11-13).
 *
 * Le titre et le projet montent dans le fil d'Ariane de la barre du haut ; l'état du moteur y est déjà. Ici ne
 * restent que les leviers de la conversation : profil, Haiku, projet, puis fichiers, outils et réglages en icônes.
 * Sous 1024 px, le titre reste ici (le fil d'Ariane est replié) et deux boutons ouvrent les tiroirs : un geste
 * que rien n'annonce est une action absente.
 */

import type { ReactElement, ReactNode } from 'react';
import { cn } from '../shared/design';
import { usePoserFilAriane } from '../shared/hooks/filAriane';
import { degradeProjet } from './conversation/groupes-conversations';
import type { DebitConversation } from './debit';

export interface EnTeteChatProps {
  readonly titre: string;
  readonly modele: string | null;
  readonly pret: boolean;
  /** Débit du modèle (direct ou dernière réponse) et sa série : remontent dans la pastille du moteur. */
  readonly debit?: DebitConversation;
  readonly onReglages: () => void;
  readonly onOutils: () => void;
  /** Projet confié à la conversation (mode projet), `null` si aucun. */
  readonly projet: string | null;
  readonly onProjet: () => void;
  /** Affiche ou masque le panneau des fichiers du projet (présent seulement avec un projet). */
  readonly onFichiers: () => void;
  readonly fichiersOuverts: boolean;
  /** Mode hybride (projet seulement) : Haiku écrit le code, le modèle local ne fait que des correctifs. */
  readonly hybride: boolean;
  readonly onHybride: () => void;
  /** Sélecteur de profil, posé en tête des actions. */
  readonly profil?: ReactNode;
  readonly onOuvrirConversations: () => void;
  readonly onOuvrirPlan: () => void;
}

const TRAIT = { stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;

const ICONES: Record<string, ReactElement> = {
  liste: <path d="M4 7h16M4 12h16M4 17h10" {...TRAIT} />,
  plan: <path d="M5 19v-5M10 19V9M15 19V5M20 19H3" {...TRAIT} />,
  fichiers: <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5" {...TRAIT} />,
  outils: <path d="M14.7 6.3a4 4 0 0 0-5.4 5.4l-6 6 2.8 2.8 6-6a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.3-.5-.5-2.3z" {...TRAIT} />,
  reglages: (
    <>
      <path d="M4 6h16M4 12h16M4 18h16" {...TRAIT} />
      <circle cx="9" cy="6" r="2" fill="var(--bg)" {...TRAIT} />
      <circle cx="15" cy="12" r="2" fill="var(--bg)" {...TRAIT} />
      <circle cx="8" cy="18" r="2" fill="var(--bg)" {...TRAIT} />
    </>
  ),
};

function BoutonIcone({ icone, libelle, onClick, actif = false, className }: {
  readonly icone: keyof typeof ICONES;
  readonly libelle: string;
  readonly onClick: () => void;
  readonly actif?: boolean;
  readonly className?: string;
}): ReactElement {
  return (
    <button type="button" onClick={onClick} aria-label={libelle} title={libelle} aria-pressed={actif}
      className={cn('flex h-11 w-11 items-center justify-center rounded-md border transition-[background-color,'
        + 'border-color,color,transform] duration-fast active:scale-95 lg:h-8 lg:w-8',
        actif ? 'border-border-strong bg-surface-2 text-text' : 'border-transparent text-text-2 hover:bg-surface-2 '
          + 'hover:text-text', className)}>
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">{ICONES[icone]}</svg>
    </button>
  );
}

/* Le projet confié reste visible en permanence : savoir que le modèle écrit dans un dossier ne dépend d'aucune modale. */
function PuceProjet({ projet, onProjet }: Pick<EnTeteChatProps, 'projet' | 'onProjet'>): ReactElement {
  return (
    <button type="button" onClick={onProjet} title={projet === null ? 'Confier un projet' : `Projet ${projet}`}
      className="flex h-11 min-w-0 items-center gap-2 rounded-md border border-border px-2.5 text-xs text-text-2
        transition-colors duration-fast hover:border-border-strong hover:text-text lg:h-8">
      {projet === null ? (
        <span className="h-3 w-3 rounded-[3px] border border-dashed border-text-3" />
      ) : (
        <span className="h-3 w-3 shrink-0 rounded-[3px]" style={{ background: degradeProjet(projet) }} />
      )}
      <span className="max-w-[11rem] truncate font-mono">{projet ?? 'Projet'}</span>
    </button>
  );
}

/* Interrupteur du mode hybride : actif, le modèle local ne fait que des correctifs et Haiku écrit le code. */
function InterrupteurHaiku({ hybride, onHybride }: Pick<EnTeteChatProps, 'hybride' | 'onHybride'>): ReactElement {
  return (
    <button type="button" role="switch" aria-checked={hybride} onClick={onHybride}
      title={hybride ? 'Haiku écrit le code. Cliquer pour rendre la main au modèle local.'
        : 'Le modèle local écrit lui-même. Cliquer pour confier le code à Haiku.'}
      className="flex h-11 items-center gap-2 rounded-md border border-border px-2.5 text-xs text-text-2
        transition-colors duration-fast hover:border-border-strong hover:text-text lg:h-8">
      <span className={cn('relative h-[15px] w-[26px] shrink-0 rounded-full transition-colors duration-base',
        hybride ? 'bg-accent' : 'bg-border-strong')}>
        <span className={cn('absolute top-[2px] h-[11px] w-[11px] rounded-full bg-white shadow-1',
          'transition-[left] duration-base ease-out', hybride ? 'left-[13px]' : 'left-[2px]')} />
      </span>
      Haiku écrit le code
    </button>
  );
}

export function EnTeteChat(props: EnTeteChatProps): ReactElement {
  const { titre, projet } = props;
  usePoserFilAriane({ projet, titre, debit: null, serie: [], enDirect: false, ...props.debit });
  return (
    <header className="flex shrink-0 flex-wrap items-center gap-1.5 border-b border-border bg-bg px-2 py-2 lg:gap-2
      lg:px-5">
      <BoutonIcone icone="liste" libelle="Conversations" onClick={props.onOuvrirConversations} className="lg:hidden" />
      <h1 className="min-w-0 flex-1 truncate text-sm font-semibold text-text lg:hidden">{titre}</h1>
      {props.profil}
      {projet !== null && <InterrupteurHaiku hybride={props.hybride} onHybride={props.onHybride} />}
      <PuceProjet projet={projet} onProjet={props.onProjet} />
      <span className="hidden flex-1 lg:block" />
      {projet !== null && (
        <BoutonIcone icone="fichiers" libelle="Fichiers du projet" onClick={props.onFichiers}
          actif={props.fichiersOuverts} />
      )}
      <BoutonIcone icone="outils" libelle="Outils de la conversation" onClick={props.onOutils} />
      <BoutonIcone icone="reglages" libelle="Réglages de la conversation" onClick={props.onReglages} />
      <BoutonIcone icone="plan" libelle="Espace de travail" onClick={props.onOuvrirPlan} className="lg:hidden" />
    </header>
  );
}
