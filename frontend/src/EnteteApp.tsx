/*
 * En-tête de l'application (direction Vercel, 2026-11-13) : marque, écrans, état du moteur, thème.
 *
 * L'état d'inférence vit ici parce qu'il est vrai partout : le GPU est exclusif, un seul modèle est chargé à la
 * fois, et l'éjection doit rester atteignable depuis n'importe quel écran. Sous 1024 px les écrans passent dans
 * une barre basse (au pouce) ; la barre n'est rendue qu'à un endroit à la fois, sinon le fond de l'onglet actif
 * (`layoutId`) courrait entre deux parents.
 */

import { motion } from 'framer-motion';
import { useCallback, useState, type ReactElement } from 'react';
import { Button, cn, TONE_VAR, transitionBase, type Tone } from './shared/design';
import { dechargerModele, type EtatChargement, type StatutInference } from './shared/api';
import { DebitMoteur, FilAriane } from './EnteteFil';

export type Ecran = 'modeles' | 'chat' | 'systeme';
export type Theme = 'dark' | 'light';

const ONGLETS: readonly { readonly cle: Ecran; readonly libelle: string }[] = [
  { cle: 'chat', libelle: 'Sessions' },
  { cle: 'modeles', libelle: 'Modèles' },
  { cle: 'systeme', libelle: 'Système' },
];

const TONE_ETAT: Record<EtatChargement, Tone> = {
  inactif: 'neutral', en_cours: 'accent', pret: 'ok', echoue: 'critical',
};
const LIBELLE_ETAT: Record<EtatChargement, string> = {
  inactif: 'Aucun modèle', en_cours: 'Chargement…', pret: 'Prêt', echoue: 'Échec du chargement',
};

/** `depot/Nom-du-modele-GGUF::fichier.Q4_K_M.gguf` → `fichier.Q4_K_M` : le nom lisible, sans le chemin. */
function nomCourt(identifiant: string): string {
  const fichier = identifiant.split('::').pop() ?? identifiant;
  return (fichier.split('/').pop() ?? fichier).replace(/\.gguf$/i, '');
}

function Marque(): ReactElement {
  return (
    <div className="flex shrink-0 items-center gap-2 pr-3">
      <svg viewBox="0 0 24 24" className="h-[22px] w-[22px]" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="12" cy="12" r="5.5" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="12" cy="12" r="1.6" fill="currentColor" />
      </svg>
      <span className="text-md font-semibold tracking-tight">EchoHub</span>
    </div>
  );
}

interface OngletProps {
  readonly libelle: string;
  readonly actif: boolean;
  readonly enBas: boolean;
  readonly onClick: () => void;
}

function Onglet({ libelle, actif, enBas, onClick }: OngletProps): ReactElement {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={actif}
      onClick={onClick}
      className={cn(
        'relative flex min-h-[44px] flex-1 items-center justify-center px-3 text-sm',
        'transition-colors duration-fast ease-out lg:h-8 lg:min-h-0 lg:flex-none lg:rounded-md',
        'focus-visible:outline-none focus-visible:shadow-[inset_0_0_0_2px_var(--ring)]',
        actif ? 'text-text' : 'text-text-2 hover:text-text',
      )}
    >
      {actif && (
        // Le fond suit l'onglet actif : la continuité du mouvement dit d'où l'on vient.
        <motion.span
          layoutId="onglet-actif"
          transition={transitionBase}
          className={cn(enBas ? 'absolute inset-x-3 top-0 h-px bg-text' : 'absolute inset-0 rounded-md bg-surface-2')}
        />
      )}
      <span className="relative">{libelle}</span>
    </button>
  );
}

export interface BarreOngletsProps {
  readonly ecran: Ecran;
  readonly enBas: boolean;
  readonly onChoisir: (ecran: Ecran) => void;
}

export function BarreOnglets({ ecran, enBas, onChoisir }: BarreOngletsProps): ReactElement {
  return (
    <nav
      role="tablist"
      aria-label="Écrans"
      className={cn('flex items-stretch gap-0.5',
        enBas && 'eh-marge-sure-bas shrink-0 border-t border-border bg-bg px-1')}
    >
      {ONGLETS.map((onglet) => (
        <Onglet key={onglet.cle} libelle={onglet.libelle} actif={onglet.cle === ecran} enBas={enBas}
          onClick={() => onChoisir(onglet.cle)} />
      ))}
    </nav>
  );
}

function useEjection(onEjecter: () => void): [boolean, () => void] {
  const [ejection, setEjection] = useState(false);
  const ejecter = useCallback((): void => {
    setEjection(true);
    void dechargerModele()
      .catch((cause: unknown) => console.warn('Éjection refusée :', cause))
      .finally(() => {
        setEjection(false);
        onEjecter();
      });
  }, [onEjecter]);
  return [ejection, ejecter];
}

interface EtatInferenceProps {
  readonly statut: StatutInference | null;
  readonly onEjecter: () => void;
}

function EtatInference({ statut, onEjecter }: EtatInferenceProps): ReactElement {
  const etat: EtatChargement = statut?.etat ?? 'inactif';
  const couleur = statut === null ? TONE_VAR.neutral : TONE_VAR[TONE_ETAT[etat]];
  const [ejection, ejecter] = useEjection(onEjecter);
  return (
    <div className="flex min-w-0 items-center gap-1" title={statut?.message ?? undefined}>
      <div className="flex h-[30px] min-w-0 items-center gap-2 rounded-full border border-border bg-surface px-3">
        <span aria-hidden="true" style={{ color: couleur, background: couleur }}
          className={cn('h-[7px] w-[7px] shrink-0 rounded-full',
            (etat === 'pret' || etat === 'en_cours') && 'eh-pouls')} />
        <span className="shrink-0 text-xs text-text">
          {statut === null ? 'Backend injoignable' : LIBELLE_ETAT[etat]}
        </span>
        {/* Le nom du modèle est un détail : sur téléphone il mangerait la place de l'éjection. */}
        {statut?.modele && (
          <span className="hidden min-w-0 max-w-[16rem] truncate font-mono text-xs text-text-3 lg:inline">
            {nomCourt(statut.modele)}
          </span>
        )}
        {etat === 'pret' && <DebitMoteur />}
      </div>
      {etat === 'pret' && (
        <Button variant="ghost" size="sm" onClick={ejecter} disabled={ejection} title="Libérer la VRAM">
          {ejection ? 'Éjection…' : 'Éjecter'}
        </Button>
      )}
    </div>
  );
}

const TRAIT = { stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round' } as const;

function IconeTheme({ theme }: { readonly theme: Theme }): ReactElement {
  return (
    <svg viewBox="0 0 24 24" className="h-[15px] w-[15px]" fill="none" aria-hidden="true">
      {theme === 'dark' ? (
        <>
          <circle cx="12" cy="12" r="4" {...TRAIT} />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
            {...TRAIT} />
        </>
      ) : (
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" {...TRAIT} strokeLinejoin="round" />
      )}
    </svg>
  );
}

export interface EnteteAppProps {
  readonly ecran: Ecran;
  readonly grandEcran: boolean;
  readonly statut: StatutInference | null;
  readonly theme: Theme;
  readonly onEjecter: () => void;
  readonly onBasculerTheme: () => void;
  readonly onChoisirEcran: (ecran: Ecran) => void;
}

export function EnteteApp(props: EnteteAppProps): ReactElement {
  const { ecran, grandEcran, statut, theme, onEjecter, onBasculerTheme, onChoisirEcran } = props;
  return (
    <header className="eh-marge-sure-x flex min-h-[52px] shrink-0 items-center gap-2 border-b border-border bg-bg">
      <Marque />
      {grandEcran && ecran === 'chat' && <FilAriane />}
      {grandEcran && (
        <div className="ml-2 pl-2">
          <BarreOnglets ecran={ecran} enBas={false} onChoisir={onChoisirEcran} />
        </div>
      )}
      <div className="flex min-w-0 flex-1 items-center justify-end gap-2">
        <EtatInference statut={statut} onEjecter={onEjecter} />
        <button
          type="button"
          onClick={onBasculerTheme}
          aria-label={theme === 'dark' ? 'Passer au thème clair' : 'Passer au thème sombre'}
          className="flex h-11 w-11 items-center justify-center rounded-md border border-border text-text
            transition-[background-color,transform] duration-fast hover:bg-surface-2 active:scale-95 lg:h-8 lg:w-8"
        >
          <IconeTheme theme={theme} />
        </button>
      </div>
    </header>
  );
}
