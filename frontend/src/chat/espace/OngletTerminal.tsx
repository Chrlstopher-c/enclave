/*
 * Terminal de l'agent : les commandes réellement lancées dans l'atelier, relues dans le fil, avec leur sortie.
 * Toujours sombre, quel que soit le thème : c'est un terminal, et la lecture d'une sortie le demande.
 */

import { useEffect, useMemo, useRef, type ReactElement } from 'react';
import { journalCommandes, type CommandeJournal } from '../raisonnement';

const LIGNES_MAX = 14;

function couper(sortie: string): string {
  const lignes = sortie.trimEnd().split('\n');
  return lignes.length <= LIGNES_MAX ? lignes.join('\n') : `… ${lignes.length - LIGNES_MAX} lignes plus haut\n`
    + lignes.slice(-LIGNES_MAX).join('\n');
}

const COULEUR_ETAT: Record<CommandeJournal['etat'], string> = {
  termine: '#45dc7c', en_cours: '#52a8ff', echec: '#f5a623', interrompu: '#f5a623',
};

function Bloc({ commande, invite }: { readonly commande: CommandeJournal; readonly invite: string }): ReactElement {
  return (
    <div className="eh-entre">
      <div className="flex gap-2">
        <span style={{ color: COULEUR_ETAT[commande.etat] }}>{commande.etat === 'en_cours' ? '●' : '$'}</span>
        <span className="min-w-0 break-all text-[#ededed]">
          <span className="text-[#52a8ff]">{invite}</span> {commande.python ? 'python ' : ''}{commande.commande}
        </span>
      </div>
      {commande.sortie.trim() !== '' && (
        <pre className="m-0 mt-1 whitespace-pre-wrap break-words pl-4 text-[#a1a1a1]">{couper(commande.sortie)}</pre>
      )}
    </div>
  );
}

export interface OngletTerminalProps {
  readonly projet: string | null;
  readonly contenus: readonly string[];
}

export function OngletTerminal({ projet, contenus }: OngletTerminalProps): ReactElement {
  const commandes = useMemo(() => journalCommandes(contenus), [contenus]);
  const bas = useRef<HTMLDivElement | null>(null);
  // Corps en bloc : `scrollIntoView` renvoie une promesse dans les Chrome récents, et un effet qui renvoie autre
  // chose qu'une fonction fait planter React au démontage (« n is not a function », constaté le 2026-11-13).
  useEffect((): void => {
    bas.current?.scrollIntoView({ block: 'end' });
  }, [commandes.length]);
  const invite = projet === null ? 'atelier' : `atelier ~/${projet}`;
  return (
    <div className="flex min-h-0 flex-1 flex-col p-3">
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border border-[#1f1f1f] bg-[#0a0a0a]
        shadow-2">
        <div className="flex items-center justify-between border-b border-[#1f1f1f] px-3 py-2 font-mono text-2xs
          text-[#8f8f8f]">
          <span>{invite}</span>
          <span>{commandes.length} commande{commandes.length > 1 ? 's' : ''}</span>
        </div>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3 font-mono text-[12px] leading-relaxed">
          {commandes.length === 0 ? (
            <p className="text-[#8f8f8f]">L'agent n'a encore lancé aucune commande dans cette conversation.</p>
          ) : (
            commandes.map((commande, i) => <Bloc key={i} commande={commande} invite={invite} />)
          )}
          <div ref={bas} />
        </div>
      </div>
    </div>
  );
}
