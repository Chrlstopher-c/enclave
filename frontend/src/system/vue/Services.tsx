/*
 * Services dont l'agent dépend, façon page de statut : un point d'état, le rôle, le détail. Relus toutes les 15 s.
 * Si le serveur ne sait pas encore les décrire (route absente), la section ne s'affiche pas.
 */

import { useCallback, type ReactElement } from 'react';
import { cn } from '../../shared/design';
import { obtenir } from '../api/client';
import { useSondage } from '../api/sondage';

interface EtatService {
  readonly nom: string;
  readonly role: string;
  readonly etat: 'ok' | 'degrade' | 'hors';
  readonly detail: string;
}

const POINT: Record<EtatService['etat'], string> = { ok: 'bg-ok', degrade: 'bg-caution', hors: 'bg-critical' };
const LIBELLE: Record<EtatService['etat'], string> = { ok: 'Opérationnel', degrade: 'Dégradé', hors: 'Hors service' };

export function Services(): ReactElement | null {
  const charger = useCallback((signal: AbortSignal) => obtenir<EtatService[]>('/system/services', signal), []);
  const { donnee } = useSondage<EtatService[]>({ charger, intervalleMs: 15_000 });
  if (donnee === null || donnee.length === 0) {
    return null;
  }
  const enPanne = donnee.filter((s) => s.etat !== 'ok').length;
  return (
    <section className="eh-entre space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-md font-semibold tracking-tight text-text">Services</h2>
        <span className="text-sm text-text-3">
          {enPanne === 0 ? 'Tout est opérationnel' : `${enPanne} service${enPanne > 1 ? 's' : ''} à surveiller`}
        </span>
      </div>
      <ul className="overflow-hidden rounded-xl border border-border bg-bg">
        {donnee.map((service) => (
          <li key={service.nom} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-border px-5 py-3.5
            transition-colors duration-fast last:border-b-0 hover:bg-surface">
            <span className={cn('h-2.5 w-2.5 shrink-0 rounded-full', POINT[service.etat],
              service.etat === 'ok' && 'eh-pouls text-ok')} />
            <span className="min-w-0 flex-1 basis-56">
              <span className="block font-medium text-text">{service.nom}</span>
              <span className="block text-xs text-text-3">{service.role}</span>
            </span>
            <span className="min-w-0 flex-1 basis-56 truncate font-mono text-xs text-text-2">{service.detail}</span>
            <span className={cn('text-xs', service.etat === 'ok' ? 'text-text-2' : service.etat === 'degrade'
              ? 'text-caution' : 'text-critical')}>{LIBELLE[service.etat]}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
