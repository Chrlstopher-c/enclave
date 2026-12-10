/*
 * Morceaux vivants de la barre du haut : le fil d'Ariane de la session (projet / conversation) et la courbe du
 * débit dans la pastille du moteur. Les valeurs viennent de l'écran actif via `shared/hooks/filAriane`.
 */

import type { ReactElement } from 'react';
import { degradeProjet } from './chat/conversation/groupes-conversations';
import { useFilAriane } from './shared/hooks/filAriane';

function Barre(): ReactElement {
  return <span className="select-none text-border-strong" aria-hidden="true">/</span>;
}

/** `/ projet / titre` : où l'on est, sans avoir à lire la colonne des conversations. */
export function FilAriane(): ReactElement | null {
  const fil = useFilAriane();
  if (fil.titre === null) {
    return null;
  }
  return (
    <nav aria-label="Fil d'Ariane" className="eh-entre flex min-w-0 items-center gap-2 text-sm">
      {fil.projet !== null && (
        <>
          <Barre />
          <span className="flex min-w-0 shrink items-center gap-2 font-medium text-text">
            <span className="h-[18px] w-[18px] shrink-0 rounded-[5px]" style={{ background: degradeProjet(fil.projet) }} />
            <span className="max-w-[12rem] truncate">{fil.projet}</span>
          </span>
        </>
      )}
      <Barre />
      <span className="min-w-0 max-w-[22rem] truncate text-text-2">{fil.titre}</span>
    </nav>
  );
}

/** Mini-courbe et débit de la dernière réponse, dans la pastille du moteur. */
export function DebitMoteur(): ReactElement | null {
  const fil = useFilAriane();
  if (fil.debit === null) {
    return null;
  }
  const points = fil.serie;
  // Une seule mesure ne fait pas une courbe : on montre la valeur seule plutôt qu'un trait plat qui ne dit rien.
  const courbe = new Set(points).size > 1;
  const max = Math.max(...points);
  const min = Math.min(...points);
  const ecart = max - min || 1;
  const trace = points.map((v, i) => `${(i / (points.length - 1)) * 54},${14 - ((v - min) / ecart) * 11}`).join(' ');
  return (
    <span className="hidden items-center gap-2 border-l border-border pl-2.5 lg:flex">
      {courbe && <svg width="54" height="16" viewBox="0 0 54 16" fill="none" aria-hidden="true">
        <polyline points={trace} stroke="var(--ok)" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
        {fil.enDirect && <circle cx="54" cy={trace.split(' ').pop()?.split(',')[1] ?? 8} r="2" fill="var(--ok)" />}
      </svg>}
      {fil.enDirect && <span className="eh-pouls h-1.5 w-1.5 rounded-full bg-ok text-ok" />}
      <span className={`font-mono text-xs tabular-nums ${fil.enDirect ? 'text-ok' : 'text-text-2'}`}
        title={fil.enDirect ? 'Réponse en cours' : 'Dernière réponse'}>
        {fil.debit.toFixed(1)} tok/s
      </span>
    </span>
  );
}
