import type { ReactElement } from 'react';
import { cn } from '../../shared/design';
import type { LienPresente } from './detection';
import { IconeLien } from './icones';

export interface CarteLienProps {
  lien: LienPresente;
}

/**
 * Carte cliquable d'un lien web présenté par le modèle (outil `show_file` avec `url`). Ouverte dans un
 * nouvel onglet ; le schéma a déjà été contrôlé (http/https) par `lienDepuisAppel`.
 */
export function CarteLien({ lien }: CarteLienProps): ReactElement {
  return (
    <a
      href={lien.url}
      target="_blank"
      rel="noopener noreferrer"
      data-testid="carte-lien"
      className={cn(
        'flex w-full min-h-[44px] max-w-full items-center gap-2.5 rounded-md border border-border',
        'bg-surface px-3 py-2 lg:max-w-sm',
        'text-left transition-colors duration-fast hover:border-border-strong hover:bg-surface-2',
      )}
    >
      <span className="text-text-3">
        <IconeLien />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm text-text">{lien.url}</span>
        <span className="block text-2xs text-text-3">Lien web</span>
      </span>
    </a>
  );
}
