/*
 * Espace de travail à droite du chat (direction Vercel, 2026-11-13) : ce que l'agent fait et construit.
 *
 * Onglets : Agent (tâches et contexte), Aperçu (l'app lancée), Terminal (les commandes), Moteur (plan de
 * chargement). Aperçu et Terminal n'existent qu'en mode projet. Le contenu de Agent et Moteur est fourni par
 * l'écran : ce module ne connaît ni le plan ni le contexte, il les dispose.
 */

import { motion } from 'framer-motion';
import { useEffect, useState, type ReactElement, type ReactNode } from 'react';
import { cn, transitionBase } from '../../shared/design';
import { OngletApercu } from './OngletApercu';
import { OngletTerminal } from './OngletTerminal';

type Onglet = 'agent' | 'apercu' | 'terminal' | 'moteur';

const LIBELLES: Record<Onglet, string> = { agent: 'Agent', apercu: 'Aperçu', terminal: 'Terminal', moteur: 'Moteur' };

export interface EspaceTravailProps {
  readonly projet: string | null;
  /** Contenus des réponses du fil, pour relire les commandes de l'agent. */
  readonly contenus: readonly string[];
  readonly agent: ReactNode;
  readonly moteur: ReactNode;
  /** Pastille de l'onglet Agent : tâches ouvertes, par exemple. */
  readonly badgeAgent?: string | null;
}

function BarreOnglets({ onglets, actif, onChoisir, badgeAgent }: {
  readonly onglets: readonly Onglet[];
  readonly actif: Onglet;
  readonly onChoisir: (onglet: Onglet) => void;
  readonly badgeAgent: string | null;
}): ReactElement {
  return (
    <div role="tablist" aria-label="Espace de travail" className="flex shrink-0 gap-1 border-b border-border px-3">
      {onglets.map((onglet) => (
        <button key={onglet} type="button" role="tab" aria-selected={onglet === actif} onClick={() => onChoisir(onglet)}
          className={cn('relative flex h-11 items-center gap-1.5 px-2 text-sm transition-colors duration-fast',
            onglet === actif ? 'text-text' : 'text-text-3 hover:text-text')}>
          {LIBELLES[onglet]}
          {onglet === 'agent' && badgeAgent && (
            <span className="rounded bg-surface-2 px-1.5 font-mono text-2xs text-text-2">{badgeAgent}</span>
          )}
          {onglet === actif && (
            <motion.span layoutId="onglet-espace" transition={transitionBase}
              className="absolute inset-x-1 -bottom-px h-[2px] rounded-full bg-text" />
          )}
        </button>
      ))}
    </div>
  );
}

export function EspaceTravail({ projet, contenus, agent, moteur, badgeAgent = null }: EspaceTravailProps): ReactElement {
  const onglets: readonly Onglet[] = projet === null ? ['agent', 'moteur'] : ['agent', 'apercu', 'terminal', 'moteur'];
  const [actif, setActif] = useState<Onglet>('agent');
  // Un onglet qui disparaît (projet retiré) ne laisse pas l'espace vide.
  useEffect((): void => {
    if (!onglets.includes(actif)) {
      setActif('agent');
    }
  }, [onglets, actif]);
  return (
    <div className="flex h-full min-h-0 w-full flex-col bg-surface">
      <BarreOnglets onglets={onglets} actif={actif} onChoisir={setActif} badgeAgent={badgeAgent} />
      {actif === 'apercu' && projet !== null && <OngletApercu key={projet} projet={projet} />}
      {actif === 'terminal' && <OngletTerminal projet={projet} contenus={contenus} />}
      {(actif === 'agent' || actif === 'moteur') && (
        <div key={actif} className="eh-entre flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto overflow-x-hidden p-3">
          {actif === 'agent' ? agent : moteur}
        </div>
      )}
    </div>
  );
}
