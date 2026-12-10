/*
 * Journal des chargements de modèle : quand, quoi, combien de temps, et l'issue. Les six derniers, le plus récent
 * en haut, lus dans le journal du moteur (`GET /inference/journal`).
 */

import { useCallback, type ReactElement } from 'react';
import { cn } from '../../shared/design';
import { obtenir } from '../api/client';
import { useSondage } from '../api/sondage';

interface SessionChargement {
  readonly identifiant: string;
  readonly debut: string;
  readonly duree_s: number | null;
  readonly modele: string;
  readonly etat: string;
  readonly message: string;
}

const HEURE = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

function nom(modele: string): string {
  return ((modele.split('::').pop() ?? modele).split('/').pop() ?? modele).replace(/\.gguf$/i, '');
}

const PUCE: Record<string, string> = { pret: 'bg-ok', echoue: 'bg-critical', en_cours: 'bg-accent' };
const ISSUE: Record<string, string> = { pret: 'chargé', echoue: 'échec', en_cours: 'en cours', inactif: 'déchargé' };

export function JournalChargements(): ReactElement | null {
  const charger = useCallback(
    (signal: AbortSignal) => obtenir<SessionChargement[]>('/inference/journal?limite=6', signal), [],
  );
  const { donnee } = useSondage<SessionChargement[]>({ charger, intervalleMs: 20_000 });
  if (donnee === null || donnee.length === 0) {
    return null;
  }
  const sessions = [...donnee].sort((a, b) => b.debut.localeCompare(a.debut)).slice(0, 6);
  return (
    <section className="eh-entre rounded-xl border border-border bg-bg p-5">
      <h2 className="mb-3 text-md font-semibold tracking-tight text-text">Journal des chargements</h2>
      <ol className="space-y-2.5">
        {sessions.map((s) => (
          <li key={s.identifiant} className="flex items-start gap-3 text-sm" title={s.message || undefined}>
            <span className="w-28 shrink-0 font-mono text-xs leading-5 text-text-3">{HEURE.format(new Date(s.debut))}</span>
            <span className={cn('mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full', PUCE[s.etat] ?? 'bg-text-3')} />
            <span className="min-w-0 flex-1 truncate text-text-2">{nom(s.modele)}</span>
            <span className="shrink-0 font-mono text-xs text-text-3">
              {ISSUE[s.etat] ?? s.etat}{s.duree_s !== null ? ` · ${Math.round(s.duree_s)} s` : ''}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
