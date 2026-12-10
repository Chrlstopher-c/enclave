/*
 * Sélecteur de profil de l'en-tête : le profil de la conversation se lit en permanence, se change en deux clics,
 * et ouvre la gestion des profils. « Personnalisé » = réglages modifiés à la main, détachés de tout profil.
 */

import { AnimatePresence, motion } from 'framer-motion';
import { useEffect, useRef, useState, type ReactElement } from 'react';
import { cn, fadeUp } from '../../shared/design';
import type { Profil } from './api-profils';

export interface SelecteurProfilProps {
  readonly profils: readonly Profil[];
  readonly actif: string | null;
  readonly onChoisir: (id: string) => void;
  readonly onGerer: () => void;
}

function Chevron(): ReactElement {
  return (
    <svg viewBox="0 0 16 16" className="h-3 w-3 shrink-0" fill="none" aria-hidden="true">
      <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function useFermetureExterieure(ouvert: boolean, fermer: () => void) {
  const zone = useRef<HTMLDivElement | null>(null);
  useEffect((): (() => void) | undefined => {
    if (!ouvert) {
      return undefined;
    }
    const surClic = (evenement: MouseEvent): void => {
      if (zone.current !== null && !zone.current.contains(evenement.target as Node)) {
        fermer();
      }
    };
    const surTouche = (evenement: KeyboardEvent): void => {
      if (evenement.key === 'Escape') {
        fermer();
      }
    };
    document.addEventListener('mousedown', surClic);
    document.addEventListener('keydown', surTouche);
    return (): void => {
      document.removeEventListener('mousedown', surClic);
      document.removeEventListener('keydown', surTouche);
    };
  }, [ouvert, fermer]);
  return zone;
}

/* Icône d'un profil : chevrons de code pour un profil en mode projet, bulle pour une conversation. */
function IconeProfil({ projet }: { readonly projet: boolean }): ReactElement {
  return (
    <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 shrink-0" fill="none" aria-hidden="true"
      style={{ color: projet ? 'var(--accent)' : 'var(--ok)' }}>
      {projet
        ? <path d="M8 6l-6 6 6 6M16 6l6 6-6 6" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
        : <path d="M4 5h16v11H9l-5 4z" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />}
    </svg>
  );
}

function resume(profil: Profil): string {
  const outils = profil.outils === null ? 'tous les outils' : `${profil.outils.length} outils`;
  return `${profil.mode_projet ? 'Projet' : 'Sans fichiers'} · ${outils}${profil.hybride ? ' · Haiku' : ''}`;
}

function EntreeProfil({ profil, actif, onChoisir }: {
  readonly profil: Profil;
  readonly actif: boolean;
  readonly onChoisir: (id: string) => void;
}): ReactElement {
  return (
    <button type="button" role="menuitemradio" aria-checked={actif} onClick={() => onChoisir(profil.id)}
      className={cn('flex min-h-[44px] w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left',
        'text-text transition-colors duration-fast hover:bg-surface-2', actif && 'bg-surface-2')}>
      <span className="pt-0.5"><IconeProfil projet={profil.mode_projet} /></span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13px] font-medium">{profil.nom}</span>
        <span className="block truncate text-2xs text-text-3">{resume(profil)}</span>
      </span>
      {actif && (
        <svg viewBox="0 0 24 24" className="mt-0.5 h-3.5 w-3.5 shrink-0" fill="none" aria-hidden="true">
          <path d="M5 12l5 5 9-10" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        </svg>
      )}
    </button>
  );
}

function Liste({ profils, actif, onChoisir, onGerer }: SelecteurProfilProps): ReactElement {
  return (
    <motion.div
      variants={fadeUp}
      initial="hidden"
      animate="visible"
      exit="exit"
      role="menu"
      className="absolute left-0 top-full z-30 mt-1.5 w-72 origin-top-left rounded-xl border border-border-strong bg-bg p-1.5 shadow-3"
    >
      {profils.map((profil) => (
        <EntreeProfil key={profil.id} profil={profil} actif={profil.id === actif} onChoisir={onChoisir} />
      ))}
      <div className="my-1 border-t border-border" />
      <button
        type="button"
        role="menuitem"
        onClick={onGerer}
        className="flex min-h-[44px] w-full items-center justify-between rounded-lg px-2.5 text-left text-[13px]
          text-text-2 transition-colors duration-fast hover:bg-surface-2 hover:text-text lg:min-h-[34px]"
      >
        Gérer les profils
        <svg viewBox="0 0 16 16" className="h-3 w-3" fill="none" aria-hidden="true">
          <path d="M6 4l4 4-4 4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>
    </motion.div>
  );
}

export function SelecteurProfil(props: SelecteurProfilProps): ReactElement {
  const [ouvert, setOuvert] = useState<boolean>(false);
  const zone = useFermetureExterieure(ouvert, () => setOuvert(false));
  const courant = props.profils.find((p) => p.id === props.actif);
  const nom = courant?.nom ?? 'Personnalisé';
  return (
    <div ref={zone} className="relative">
      <button type="button" aria-haspopup="menu" aria-expanded={ouvert} aria-label={`Profil : ${nom}`}
        onClick={() => setOuvert((o) => !o)}
        className={cn('flex h-11 items-center gap-2 rounded-md border px-2.5 text-xs text-text transition-colors',
          'duration-fast lg:h-8', ouvert ? 'border-border-strong bg-surface-2' : 'border-border hover:border-border-strong')}>
        <IconeProfil projet={courant?.mode_projet ?? false} />
        <span className="max-w-[9rem] truncate font-medium">{nom}</span>
        <Chevron />
      </button>
      <AnimatePresence>
        {ouvert && (
          <Liste
            {...props}
            onChoisir={(id) => {
              setOuvert(false);
              props.onChoisir(id);
            }}
            onGerer={() => {
              setOuvert(false);
              props.onGerer();
            }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
