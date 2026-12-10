/* Interrupteur accessible (rôle `switch`) avec son libellé et une ligne d'aide. */

import { motion } from 'framer-motion';
import type { ReactElement } from 'react';
import { cn, transitionBase } from '../../shared/design';

export interface InterrupteurProps {
  readonly libelle: string;
  readonly aide: string;
  readonly actif: boolean;
  readonly onBasculer: () => void;
}

export function Interrupteur({ libelle, aide, actif, onBasculer }: InterrupteurProps): ReactElement {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={actif}
      onClick={onBasculer}
      className="flex min-h-[44px] w-full items-center justify-between gap-3 rounded-sm text-left lg:min-h-0"
    >
      <span className="min-w-0">
        <span className="block text-xs text-text">{libelle}</span>
        <span className="block text-2xs leading-snug text-text-3">{aide}</span>
      </span>
      <span className={cn('relative h-5 w-9 shrink-0 rounded-full transition-colors duration-fast',
        actif ? 'bg-accent' : 'bg-surface-2 ring-1 ring-inset ring-border')}>
        <motion.span
          layout
          transition={transitionBase}
          className={cn('absolute top-0.5 h-4 w-4 rounded-full bg-white shadow-1', actif ? 'right-0.5' : 'left-0.5')}
        />
      </span>
    </button>
  );
}
