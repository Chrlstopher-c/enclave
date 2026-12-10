/*
 * Ce qu'un modèle occupe sur la machine, en une barre : la part qui tient en VRAM (bleu), la part qui déborde en
 * RAM (ambre), et rien de rouge tant que tout rentre. Le verdict et sa comparaison chiffrée restent au survol.
 */

import type { ReactElement } from 'react';
import { Tooltip } from '../../shared/design';
import { LIBELLE_VERDICT, RESERVE, type Faisabilite } from './evaluation';

function parts(faisabilite: Faisabilite): { vram: number; ram: number } {
  const { poidsOctets, budget, verdict } = faisabilite;
  if (poidsOctets === null || poidsOctets <= 0 || verdict === 'indeterminee') {
    return { vram: 0, ram: 0 };
  }
  const vram = Math.min(1, budget.vramLibreOctets / poidsOctets);
  const ram = verdict === 'ne_tient_pas' ? 0 : 1 - vram;
  return { vram: Math.round(vram * 100), ram: Math.round(ram * 100) };
}

const COULEUR_TEXTE: Record<Faisabilite['verdict'], string> = {
  tient_vram: 'text-mem-vram', deborde_ram: 'text-mem-ram', ne_tient_pas: 'text-critical', indeterminee: 'text-text-3',
};

export function BarreCarte({ faisabilite, grande = false }: {
  faisabilite: Faisabilite;
  grande?: boolean;
}): ReactElement {
  const { vram, ram } = parts(faisabilite);
  const hors = faisabilite.verdict === 'ne_tient_pas';
  return (
    <Tooltip content={<span><span className="font-mono">{faisabilite.comparaison}</span>
      <span className="mt-1 block text-text-2">{RESERVE}</span></span>}>
      <span className="flex min-w-0 flex-col gap-1.5">
        <span className={`flex overflow-hidden rounded-full bg-surface-2 ${grande ? 'h-2' : 'h-1.5'}`}>
          <span className="h-full bg-mem-vram transition-[width] duration-slow" style={{ width: `${vram}%` }} />
          <span className="h-full bg-mem-ram transition-[width] duration-slow" style={{ width: `${ram}%` }} />
          {hors && <span className="h-full w-full bg-critical opacity-60" />}
        </span>
        <span className={`truncate text-xs ${COULEUR_TEXTE[faisabilite.verdict]}`}>
          {LIBELLE_VERDICT[faisabilite.verdict]}
          {vram > 0 && ram > 0 && <span className="text-text-3"> · {vram} % sur la carte</span>}
        </span>
      </span>
    </Tooltip>
  );
}
