/*
 * La réflexion du modèle dans un tour (5.1, à la manière de Claude Desktop) : ouverte et défilante pendant
 * qu'elle s'écrit, repliée à sa fin en « Réflexion · 4,2 s » suivie de sa première phrase — rien n'est caché
 * derrière un simple libellé, le dépliage ne sert qu'au texte entier.
 */

import { AnimatePresence, motion } from 'framer-motion';
import { useEffect, useId, useRef } from 'react';
import type { ReactElement } from 'react';
import { cn, fadeUp } from '../../shared/design';
import { Chevron } from './Chevron';
import { apercu, formaterSecondes } from './tour';
import { useReflexion } from './useReflexion';

const NOMBRE = new Intl.NumberFormat('fr-FR');

interface EnteteProps {
  readonly texte: string;
  readonly enCours: boolean;
  readonly ouvert: boolean;
  readonly secondes: number | null;
  readonly cible: string;
  readonly onBasculer: () => void;
}

function Entete({ texte, enCours, ouvert, secondes, cible, onBasculer }: EnteteProps): ReactElement {
  const mesure = secondes !== null ? formaterSecondes(secondes) : `${NOMBRE.format(texte.length)} car.`;
  return (
    <button type="button" onClick={onBasculer} aria-expanded={ouvert} aria-controls={cible}
      className={cn('flex w-full min-h-[44px] items-center gap-2 rounded-sm px-2 py-1 text-left text-xs',
        'text-text-3 transition-colors duration-fast ease-out hover:bg-surface hover:text-text-2 lg:min-h-0',
        'focus-visible:outline-none focus-visible:shadow-[0_0_0_3px_var(--ring)]')}>
      <Chevron ouvert={ouvert} />
      <span className={cn('shrink-0 font-medium', enCours && 'eh-reflet')}>{enCours ? 'Réfléchit' : 'Réflexion'}</span>
      {!enCours && <span className="shrink-0 font-mono text-2xs tabular-nums">{mesure}</span>}
      {!ouvert && <span className="min-w-0 flex-1 truncate text-text-2">{apercu(texte)}</span>}
    </button>
  );
}

function Corps({ texte, enCours }: { readonly texte: string; readonly enCours: boolean }): ReactElement {
  const zone = useRef<HTMLDivElement | null>(null);
  useEffect((): void => {
    if (enCours && zone.current !== null) {
      zone.current.scrollTop = zone.current.scrollHeight;
    }
  }, [texte, enCours]);
  return (
    <div ref={zone} className="ml-[13px] max-h-72 overflow-y-auto overscroll-contain border-l border-border pl-3 pr-2">
      <p className="whitespace-pre-wrap break-words py-1 text-xs leading-relaxed text-text-2">
        {texte.trim() === '' ? 'Bloc vide : le modèle a ouvert puis refermé sa réflexion.' : texte.trim()}
      </p>
    </div>
  );
}

export interface BlocReflexionProps {
  readonly texte: string;
  /** La réflexion s'écrit en ce moment (génération active, bloc non refermé). */
  readonly enCours: boolean;
}

export function BlocReflexion({ texte, enCours }: BlocReflexionProps): ReactElement {
  const { ouvert, basculer, secondes } = useReflexion(texte, enCours);
  const cible = useId();
  return (
    <section className="max-w-full">
      <Entete texte={texte} enCours={enCours} ouvert={ouvert} secondes={secondes} cible={cible}
        onBasculer={basculer} />
      <AnimatePresence initial={false}>
        {ouvert && (
          <motion.div id={cible} variants={fadeUp} initial="hidden" animate="visible" exit="exit">
            <Corps texte={texte} enCours={enCours} />
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
