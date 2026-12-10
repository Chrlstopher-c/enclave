/*
 * Une commande de l'agent qui tourne (3.3) : sa sortie défile en direct, et deux gestes discrets tant qu'elle
 * tourne — « Passer en fond » (l'agent reprend la main, la commande continue) et « Arrêter » (tuée dans l'atelier).
 */

import { useEffect, useRef, useState } from 'react';
import type { ReactElement } from 'react';
import { Button } from '../../shared/design';
import { messageErreur } from '../api/client';
import { marquerCommande, type CommandeVivante } from './commande-direct';
import { agirSurCommande, type GesteCommande } from './commandes-agent-api';

function useGestes(commande: CommandeVivante): {
  enVol: GesteCommande | null;
  erreur: string | null;
  agir: (geste: GesteCommande) => void;
} {
  const [enVol, setEnVol] = useState<GesteCommande | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const agir = (geste: GesteCommande): void => {
    setEnVol(geste);
    setErreur(null);
    agirSurCommande(commande.commandeId, geste)
      .then((): void => marquerCommande(commande.commandeId, geste === 'fond' ? 'en_fond' : 'arretee'))
      .catch((cause: unknown): void => setErreur(messageErreur(cause)))
      .finally((): void => setEnVol(null));
  };
  return { enVol, erreur, agir };
}

function Gestes({ commande }: { readonly commande: CommandeVivante }): ReactElement | null {
  const { enVol, erreur, agir } = useGestes(commande);
  if (commande.etat !== 'en_cours') {
    return null;
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button size="sm" variant="ghost" loading={enVol === 'fond'} disabled={enVol !== null}
        onClick={(): void => agir('fond')}>Passer en fond</Button>
      <Button size="sm" variant="ghost" loading={enVol === 'arreter'} disabled={enVol !== null}
        onClick={(): void => agir('arreter')}>Arrêter</Button>
      {erreur !== null && <span className="text-2xs text-caution">{erreur}</span>}
    </div>
  );
}

export function CommandeEnDirect({ commande }: { readonly commande: CommandeVivante }): ReactElement {
  const zone = useRef<HTMLPreElement | null>(null);
  useEffect((): void => {
    if (zone.current !== null) {
      zone.current.scrollTop = zone.current.scrollHeight;
    }
  }, [commande.sortie]);
  return (
    <div className="space-y-2">
      <pre ref={zone} className="max-h-64 overflow-auto overscroll-contain whitespace-pre-wrap break-words rounded-sm
        bg-bg px-2.5 py-2 font-mono text-2xs leading-relaxed text-text-2">
        {commande.sortie === '' ? 'En attente de sortie…' : commande.sortie}
      </pre>
      <Gestes commande={commande} />
    </div>
  );
}
