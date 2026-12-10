/*
 * Détail d'une action, ouvert au clic sur sa ligne : les arguments exacts, le diff d'une modification, puis la
 * sortie — en direct pour une commande qui tourne. Une recherche hors sujet s'explique presque toujours par une
 * demande mal formulée : les arguments restent donc lisibles en entier.
 */

import type { ReactElement, ReactNode } from 'react';
import { cn } from '../../shared/design';
import type { CommandeVivante } from './commande-direct';
import { CommandeEnDirect } from './CommandeEnDirect';
import type { AppelLisible } from './lecture-appel';
import { argumentsDeEntree, diffDepuisEntree, type DiffEdition } from './tour';

const CLASSE_BLOC = 'max-h-64 overflow-auto overscroll-contain whitespace-pre-wrap break-words font-mono text-2xs ' +
  'leading-relaxed';

function Rubrique({ titre, children }: { readonly titre: string; readonly children: ReactNode }): ReactElement {
  return (
    <div className="min-w-0 space-y-1">
      <span className="font-mono text-2xs uppercase tracking-wide text-text-3">{titre}</span>
      {children}
    </div>
  );
}

function Diff({ diff }: { readonly diff: DiffEdition }): ReactElement {
  const lignes = (texte: string, signe: string): string[] => texte.split('\n').map((l) => `${signe} ${l}`);
  return (
    <div className={cn(CLASSE_BLOC, 'rounded-sm bg-bg py-1')}>
      {lignes(diff.ancien, '−').map((ligne, i) => <div key={`a${i}`} className="px-2.5 text-text-3">{ligne}</div>)}
      {lignes(diff.nouveau, '+').map((ligne, i) => (
        <div key={`n${i}`} className="bg-surface-2 px-2.5 text-text">{ligne}</div>
      ))}
    </div>
  );
}

function Sortie({ appel }: { readonly appel: AppelLisible }): ReactElement {
  if (appel.sortie === '') {
    return (
      <p className="text-2xs text-text-3">
        {appel.etat === 'en_cours' ? 'Exécution en cours…' : "L'outil n'a rien rendu."}
      </p>
    );
  }
  return (
    <pre className={cn(CLASSE_BLOC, 'rounded-sm bg-bg px-2.5 py-2',
      appel.etat === 'echec' ? 'text-caution' : 'text-text-2')}>
      {appel.sortie}
    </pre>
  );
}

export interface DetailActionProps {
  readonly appel: AppelLisible;
  readonly vivante: CommandeVivante | null;
}

export function DetailAction({ appel, vivante }: DetailActionProps): ReactElement {
  const args = argumentsDeEntree(appel.entree, appel.nom);
  const diff = diffDepuisEntree(appel.entree);
  return (
    <div className="ml-[13px] space-y-2.5 border-l border-border py-1.5 pl-3 pr-1">
      {args !== '' && diff === null && (
        <Rubrique titre="arguments"><pre className={cn(CLASSE_BLOC, 'text-text-2')}>{args}</pre></Rubrique>
      )}
      {diff !== null && <Rubrique titre="modification"><Diff diff={diff} /></Rubrique>}
      <Rubrique titre={vivante !== null ? 'sortie en direct' : 'sortie'}>
        {vivante !== null ? <CommandeEnDirect commande={vivante} /> : <Sortie appel={appel} />}
      </Rubrique>
    </div>
  );
}
