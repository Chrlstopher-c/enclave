/*
 * Vue d'ensemble de la machine (direction Vercel, 2026-11-13) : quatre cartes vivantes, relues à chaque sondage.
 * Carte graphique (occupation, température), mémoire vive, utilisation du GPU avec son historique, et débit du
 * modèle (repris du fil d'Ariane, alimenté par le chat). Une valeur non mesurée est dite telle, jamais inventée.
 */

import { useEffect, useState, type ReactElement, type ReactNode } from 'react';
import { useFilAriane } from '../../shared/hooks/filAriane';
import type { ProfilMachine } from '../api/types';

const POINTS = 24;
const GO = 1024 ** 3;

function go(octets: number): string {
  return (octets / GO).toLocaleString('fr-FR', { maximumFractionDigits: 1 });
}

function Courbe({ points, couleur }: { points: readonly number[]; couleur: string }): ReactElement {
  if (points.length < 2) {
    return <p className="flex h-11 items-end text-xs text-text-3">La courbe se trace au fil des relevés.</p>;
  }
  const max = Math.max(...points, 1);
  const trace = points.map((v, i) => `${(i / (points.length - 1)) * 240},${40 - (v / max) * 34}`).join(' ');
  return (
    <svg viewBox="0 0 240 44" preserveAspectRatio="none" className="h-11 w-full" aria-hidden="true">
      <polyline points={`${trace} 240,44 0,44`} fill={couleur} opacity="0.08" stroke="none" />
      <polyline points={trace} fill="none" stroke={couleur} strokeWidth="1.8" strokeLinejoin="round"
        vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

function Carte({ titre, aside, valeur, unite, children }: {
  titre: string;
  aside?: string;
  valeur: string;
  unite: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div className="eh-souleve flex flex-col gap-3 rounded-xl border border-border bg-bg p-5">
      <span className="flex justify-between gap-2 text-xs text-text-3"><span>{titre}</span><span>{aside}</span></span>
      <span className="text-[26px] font-semibold leading-none tracking-[-0.02em] text-text">
        {valeur} <span className="text-sm font-normal tracking-normal text-text-3">{unite}</span>
      </span>
      {children}
    </div>
  );
}

function Jauge({ ratio, couleur }: { ratio: number; couleur: string }): ReactElement {
  return (
    <span className="flex h-2 overflow-hidden rounded-full bg-surface-2">
      <span className="h-full rounded-full transition-[width] duration-slow"
        style={{ width: `${Math.round(Math.min(1, ratio) * 100)}%`, background: couleur }} />
    </span>
  );
}

/** Historique local de l'utilisation GPU : un point par sondage, les plus anciens tombent. */
function useHistorique(valeur: number | null, cle: string): readonly number[] {
  const [points, setPoints] = useState<readonly number[]>([]);
  useEffect((): void => {
    if (valeur !== null) {
      setPoints((p) => [...p, valeur].slice(-POINTS));
    }
  }, [valeur, cle]);
  return points;
}

function CarteGpu({ profil }: { profil: ProfilMachine }): ReactElement {
  const gpu = profil.gpu_principal;
  const occupee = gpu === null ? 0 : gpu.vram_utilisee_octets / Math.max(gpu.vram_totale_octets, 1);
  return (
    <Carte titre="Carte graphique" aside={gpu?.nom.replace(/^NVIDIA (GeForce )?/, '') ?? 'absente'}
      valeur={gpu === null ? '—' : go(gpu.vram_utilisee_octets)}
      unite={gpu === null ? '' : `/ ${go(gpu.vram_totale_octets)} Go`}>
      <Jauge ratio={occupee} couleur={occupee > 0.85 ? 'var(--caution)' : 'var(--mem-vram)'} />
      <span className="text-xs text-text-3">
        {gpu?.temperature_c != null ? `${gpu.temperature_c} °C` : 'température non lue'}
        {' · '}{go(profil.vram_libre_octets)} Go libres
      </span>
    </Carte>
  );
}

export function CartesVivantes({ profil }: { profil: ProfilMachine }): ReactElement {
  const gpu = profil.gpu_principal;
  const utilisation = useHistorique(gpu?.utilisation_pct ?? null, profil.mesure_le);
  const fil = useFilAriane();
  const memoire = profil.memoire;
  return (
    <section className="eh-entre grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <CarteGpu profil={profil} />
      <Carte titre="Mémoire vive" aside={memoire === null ? 'non mesurée' : `${go(memoire.totale_octets)} Go`}
        valeur={memoire === null ? '—' : go(memoire.utilisee_octets)} unite="Go utilisés">
        <Jauge ratio={(memoire?.pourcentage_utilise ?? 0) / 100} couleur="var(--text-2)" />
        <span className="text-xs text-text-3">{go(profil.ram_disponible_octets)} Go disponibles pour les experts</span>
      </Carte>
      <Carte titre="Calcul du GPU" aside="relevé toutes les 12 s"
        valeur={gpu?.utilisation_pct != null ? String(gpu.utilisation_pct) : '—'} unite="%">
        <Courbe points={utilisation} couleur="var(--mem-vram)" />
      </Carte>
      <Carte titre="Débit du modèle" aside={fil.enDirect ? 'en direct' : 'dernières réponses'}
        valeur={fil.debit === null ? '—' : fil.debit.toFixed(1)} unite="tok/s">
        <Courbe points={fil.serie} couleur="var(--ok)" />
      </Carte>
    </section>
  );
}
