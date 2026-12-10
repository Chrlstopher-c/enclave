/*
 * Aperçu de l'app du projet, dans un cadre de navigateur : la page que l'agent a lancée, sans quitter le chat.
 * Les ports en écoute dans l'atelier sont proposés en pastilles ; l'URL vient du relais d'aperçu du backend.
 */

import { useEffect, useState, type ReactElement } from 'react';
import { cn } from '../../shared/design';
import { useApercuProjet } from '../projet';

function Pastilles(): ReactElement {
  return (
    <span className="flex gap-[5px]" aria-hidden="true">
      <span className="h-[9px] w-[9px] rounded-full bg-border-strong" />
      <span className="h-[9px] w-[9px] rounded-full bg-border-strong" />
      <span className="h-[9px] w-[9px] rounded-full bg-border-strong" />
    </span>
  );
}

function BoutonIcone({ libelle, onClick, children }: {
  readonly libelle: string;
  readonly onClick: () => void;
  readonly children: ReactElement;
}): ReactElement {
  return (
    <button type="button" aria-label={libelle} title={libelle} onClick={onClick}
      className="flex h-7 w-7 items-center justify-center rounded-md text-text-2 transition-colors duration-fast
        hover:bg-surface-2 hover:text-text active:scale-95">
      {children}
    </button>
  );
}

function SansServeur({ onActualiser }: { readonly onActualiser: () => void }): ReactElement {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-14 text-center">
      <span className="flex h-10 w-10 items-center justify-center rounded-full border border-border text-text-3">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">
          <rect x="3" y="4" width="18" height="16" rx="2" stroke="currentColor" strokeWidth="1.6" />
          <path d="M3 9h18" stroke="currentColor" strokeWidth="1.6" />
        </svg>
      </span>
      <p className="text-sm text-text">Aucune app en écoute</p>
      <p className="max-w-[16rem] text-xs leading-relaxed text-text-3">
        Quand l'agent lance un serveur dans l'atelier, il apparaît ici.
      </p>
      <button type="button" onClick={onActualiser}
        className="h-8 rounded-md border border-border-strong px-3 text-xs text-text transition-colors hover:bg-surface-2">
        Actualiser
      </button>
    </div>
  );
}

/* Barre d'un navigateur : pastilles, adresse vivante, recharger, ouvrir dans un onglet. */
function BarreNavigateur({ url, port, onRecharger }: {
  readonly url: string | null;
  readonly port: number | null;
  readonly onRecharger: () => void;
}): ReactElement {
  return (
    <div className="flex items-center gap-2 border-b border-border px-2.5 py-2">
      <Pastilles />
      <span className="flex h-6 min-w-0 flex-1 items-center gap-1.5 rounded-md bg-surface-2 px-2 font-mono text-2xs
        text-text-2">
        {port !== null && <span className="eh-pouls h-1.5 w-1.5 shrink-0 rounded-full bg-ok text-ok" />}
        <span className="truncate">{port === null ? 'aucune page' : `atelier:${port}`}</span>
      </span>
      <BoutonIcone libelle="Recharger l'aperçu" onClick={onRecharger}>
        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" aria-hidden="true">
          <path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </BoutonIcone>
      {url !== null && port !== null && (
        <a href={url} target="_blank" rel="noreferrer" aria-label="Ouvrir dans un onglet"
          className="flex h-7 w-7 items-center justify-center rounded-md text-text-2 hover:bg-surface-2">
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" aria-hidden="true">
            <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" stroke="currentColor"
              strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </a>
      )}
    </div>
  );
}

/* Plusieurs serveurs en écoute : un port par pastille, l'actif en inverse. */
function Ports({ ports, actif, onChoisir }: {
  readonly ports: readonly number[];
  readonly actif: number | null;
  readonly onChoisir: (port: number) => void;
}): ReactElement | null {
  if (ports.length <= 1) {
    return null;
  }
  return (
    <div className="flex flex-wrap gap-1.5">
      {ports.map((port) => (
        <button key={port} type="button" onClick={() => onChoisir(port)}
          className={cn('h-7 rounded-full border px-2.5 font-mono text-2xs transition-colors',
            port === actif ? 'border-text bg-inverse text-on-inverse' : 'border-border-strong text-text-2 hover:text-text')}>
          :{port}
        </button>
      ))}
    </div>
  );
}

export function OngletApercu({ projet }: { readonly projet: string }): ReactElement {
  const { apercu, erreur, chercher, pointer } = useApercuProjet(projet);
  const [rechargement, setRechargement] = useState<number>(0);
  useEffect((): void => chercher(), [chercher]);
  const ports = apercu?.ports ?? [];
  // Un seul serveur en écoute : on l'affiche d'office, sans demander de choisir.
  useEffect((): void => {
    if (apercu !== null && apercu.port === null && ports.length === 1 && ports[0] !== undefined) {
      pointer(ports[0]);
    }
  }, [apercu, ports, pointer]);
  const actif = apercu?.port ?? null;
  return (
    <div className="eh-entre flex min-h-0 flex-1 flex-col gap-3 p-3">
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border border-border bg-bg shadow-2">
        <BarreNavigateur url={apercu?.url ?? null} port={actif}
          onRecharger={() => { chercher(); setRechargement((n) => n + 1); }} />
        {apercu !== null && actif !== null ? (
          <iframe key={`${apercu.url}-${rechargement}`} src={apercu.url} title={`Aperçu de ${projet}`}
            className="min-h-[320px] w-full flex-1 border-0 bg-white" />
        ) : (
          <SansServeur onActualiser={chercher} />
        )}
      </div>
      <Ports ports={ports} actif={actif} onChoisir={pointer} />
      {erreur !== null && <p className="text-2xs text-critical">{erreur}</p>}
    </div>
  );
}
