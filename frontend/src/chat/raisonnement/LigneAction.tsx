/*
 * Une action de l'agent sur UNE ligne (5.1) : icône, verbe, cible, durée, issue. Le clic déplie le détail
 * (arguments, diff, sortie). Une commande qui tourne se déplie d'elle-même, sa sortie défilant en direct.
 *
 * L'issue est un glyphe, pas un badge : coche verte quand l'action a abouti, croix ambre quand elle a échoué
 * (erreur récupérable, DESIGN.md). Seuls les états qui durent — en cours, en fond — prennent un badge.
 */

import { AnimatePresence, motion } from 'framer-motion';
import { useId, useState } from 'react';
import type { ReactElement } from 'react';
import { Badge, cn, fadeUp } from '../../shared/design';
import { Chevron } from './Chevron';
import { useCommandeVivante, type CommandeVivante } from './commande-direct';
import { DetailAction } from './DetailAction';
import { IconeDeCarte } from './icones-outils';
import { estCommande, type AppelLisible } from './lecture-appel';
import { dureeDepuisSortie, estPasseeEnFond, formaterSecondes } from './tour';

function Glyphe({ chemin, classe }: { readonly chemin: string; readonly classe: string }): ReactElement {
  return (
    <svg viewBox="0 0 16 16" className={cn('h-3.5 w-3.5 shrink-0', classe)} fill="none" aria-hidden="true">
      <path d={chemin} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Issue({ appel, vivante }: { readonly appel: AppelLisible; readonly vivante: CommandeVivante | null }) {
  if (vivante?.etat === 'en_fond' || (appel.etat === 'termine' && estPasseeEnFond(appel.sortie))) {
    return <Badge tone="accent" dot>en fond</Badge>;
  }
  if (appel.etat === 'en_cours') {
    return <Badge tone="accent" pulse>en cours</Badge>;
  }
  if (appel.etat === 'termine') {
    return <span title="Terminé"><Glyphe chemin="m3.5 8.5 3 3 6-7" classe="text-ok" /></span>;
  }
  return (
    <span className="flex shrink-0 items-center gap-1 text-2xs text-caution" title={appel.etat}>
      <Glyphe chemin="m4.5 4.5 7 7m0-7-7 7" classe="" />
      {appel.etat === 'interrompu' ? 'interrompu' : 'échec'}
    </span>
  );
}

interface EnTeteProps {
  readonly appel: AppelLisible;
  readonly vivante: CommandeVivante | null;
  readonly ouvert: boolean;
  readonly cible: string;
  readonly onBasculer: () => void;
}

function EnTete({ appel, vivante, ouvert, cible, onBasculer }: EnTeteProps): ReactElement {
  const duree = dureeDepuisSortie(appel.sortie);
  return (
    <button type="button" onClick={onBasculer} aria-expanded={ouvert} aria-controls={cible}
      className={cn('flex w-full min-h-[44px] items-center gap-2 rounded-sm px-2 py-1 text-left lg:min-h-0',
        'transition-colors duration-fast ease-out hover:bg-surface',
        'focus-visible:outline-none focus-visible:shadow-[0_0_0_3px_var(--ring)]')}>
      <span className="text-text-3"><Chevron ouvert={ouvert} /></span>
      <span className="text-text-3"><IconeDeCarte icone={appel.icone} /></span>
      <span className="shrink-0 text-xs font-medium text-text-2">{appel.libelle}</span>
      <span className="min-w-0 flex-1 truncate font-mono text-2xs text-text-3" title={appel.cible ?? undefined}>
        {appel.cible ?? ''}
      </span>
      {duree !== null && (
        <span className="shrink-0 font-mono text-2xs tabular-nums text-text-3">{formaterSecondes(duree)}</span>
      )}
      <Issue appel={appel} vivante={vivante} />
    </button>
  );
}

export function LigneAction({ appel }: { readonly appel: AppelLisible }): ReactElement {
  const vivante = useCommandeVivante(appel.etat === 'en_cours' && estCommande(appel.nom));
  const [choix, setChoix] = useState<boolean | null>(null);
  const cible = useId();
  const ouvert = choix ?? vivante?.etat === 'en_cours';
  return (
    <section className="max-w-full">
      <EnTete appel={appel} vivante={vivante} ouvert={ouvert} cible={cible}
        onBasculer={(): void => setChoix(!ouvert)} />
      <AnimatePresence initial={false}>
        {ouvert && (
          <motion.div id={cible} variants={fadeUp} initial="hidden" animate="visible" exit="exit">
            <DetailAction appel={appel} vivante={vivante} />
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
