/*
 * Un modèle du disque, en ligne de tableau (direction Vercel, 2026-11-13) : nom, format, taille, ce qui tient sur
 * la carte, l'action. Un clic déplie le détail (quantification, architecture, contexte, cohérence, oublier,
 * supprimer). Le clic droit garde toutes les actions.
 *
 * Un champ vide veut dire « pas encore mesuré », jamais « estimé » : `nb_couches` absent signifie que l'en-tête
 * n'a pas été lu, et l'interface le dit avec ces mots-là.
 */

import { AnimatePresence, motion } from 'framer-motion';
import { useState, type ReactElement, type ReactNode } from 'react';
import { Badge, Button, cn, MenuContextuel, type ApiMenuContextuel, type EntreeMenu } from '../../shared/design';
import { journal } from '../api/client';
import { verifierCoherence } from '../api/registre';
import type { ModeleEnregistre, RapportCoherence } from '../api/types';
import { BarreCarte } from '../faisabilite/BarreCarte';
import { evaluer, type BudgetMemoire } from '../faisabilite/evaluation';
import { entier, octetsLisibles } from '../format';

/** Gabarit des colonnes, partagé par l'en-tête du tableau et chaque ligne. */
export const COLONNES = 'grid grid-cols-[1.4rem_minmax(0,2.4fr)_4.5rem_5.5rem_minmax(0,2fr)_6.5rem] items-center gap-3';

function Etoile({ marque }: { marque: boolean }): ReactElement {
  return (
    <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden="true" fill={marque ? 'currentColor' : 'none'}
      stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round">
      <path d="M8 2l1.8 3.9 4.2.5-3.1 2.9.8 4.2L8 11.6 4.3 13.5l.8-4.2L2 6.4l4.2-.5L8 2z" />
    </svg>
  );
}

function Champ({ libelle, children }: { libelle: string; children: ReactNode }): ReactElement {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-xs text-text-3">{libelle}</dt>
      <dd className="min-w-0 truncate text-right font-mono text-xs tabular-nums text-text">{children}</dd>
    </div>
  );
}

function Rapport({ rapport }: { rapport: RapportCoherence }): ReactElement {
  if (rapport.incoherences.length === 0) {
    return <p className="text-xs text-ok">Cohérence vérifiée : le fichier contient ce qu'il déclare.</p>;
  }
  return (
    <ul className="space-y-1">
      {rapport.incoherences.map((incoherence) => (
        <li key={incoherence.code} className="text-xs leading-relaxed">
          <Badge tone={incoherence.niveau === 'bloquant' ? 'critical' : 'caution'}>{incoherence.niveau}</Badge>{' '}
          <span className="text-text-2">{incoherence.message}</span>
        </li>
      ))}
    </ul>
  );
}

export interface LigneModeleProps {
  readonly modele: ModeleEnregistre;
  readonly budget: BudgetMemoire;
  readonly onCharger?: (modele: ModeleEnregistre) => void;
  readonly onOublier: (identifiant: string) => void;
  readonly onSupprimerDisque?: (modele: ModeleEnregistre) => void;
  readonly onBasculerFavori?: (modele: ModeleEnregistre) => void;
}

function ActionsDetail({ modele, onVerifier, props }: {
  modele: ModeleEnregistre;
  onVerifier: () => void;
  props: LigneModeleProps;
}): ReactElement {
  return (
    <div className="mt-auto flex flex-wrap gap-1.5">
      <Button size="sm" variant="secondary" onClick={onVerifier}>Vérifier la cohérence</Button>
      <Button size="sm" variant="ghost" title="Retire du registre sans effacer les fichiers"
        onClick={(): void => props.onOublier(modele.id)}>Oublier</Button>
      {props.onSupprimerDisque !== undefined && (
        <Button size="sm" variant="danger" onClick={(): void => props.onSupprimerDisque?.(modele)}>
          Supprimer du disque
        </Button>
      )}
    </div>
  );
}

function Detail({ modele, rapport, onVerifier, props }: {
  modele: ModeleEnregistre;
  rapport: RapportCoherence | null;
  onVerifier: () => void;
  props: LigneModeleProps;
}): ReactElement {
  return (
    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }}
      exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
      className="overflow-hidden">
      <div className="grid gap-3 px-4 pb-4 pt-1 lg:grid-cols-2 lg:pl-[3.4rem]">
        <dl className="space-y-1.5 rounded-lg border border-border bg-surface p-3.5">
          <Champ libelle="Quantification">{modele.quantification ?? 'non lue'}</Champ>
          <Champ libelle="Architecture">{modele.architecture ?? 'non lue'}</Champ>
          <Champ libelle="Couches">{modele.nb_couches === null ? 'en-tête non lu' : entier(modele.nb_couches)}</Champ>
          <Champ libelle="Contexte natif">
            {modele.contexte_max === null ? 'non lu' : `${entier(modele.contexte_max)} jetons`}
          </Champ>
        </dl>
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-3.5">
          <span className="text-xs text-text-3">Ce que la carte peut tenir</span>
          <BarreCarte faisabilite={evaluer(modele.taille_octets, props.budget)} grande />
          {rapport !== null && <Rapport rapport={rapport} />}
          <ActionsDetail modele={modele} onVerifier={onVerifier} props={props} />
        </div>
      </div>
    </motion.div>
  );
}

function entreesMenu(props: LigneModeleProps, verifier: () => void): EntreeMenu[] {
  const { modele } = props;
  return [
    ...(props.onCharger ? [{ libelle: 'Charger', onChoisir: (): void => props.onCharger?.(modele) }] : []),
    ...(props.onBasculerFavori ? [{ libelle: modele.favori ? 'Retirer des favoris' : 'Mettre en favori',
      onChoisir: (): void => props.onBasculerFavori?.(modele) }] : []),
    { libelle: 'Vérifier la cohérence', onChoisir: verifier },
    { libelle: "Copier l'identifiant", onChoisir: (): void => void navigator.clipboard?.writeText(modele.id) },
    { libelle: 'Oublier (garder les fichiers)', onChoisir: (): void => props.onOublier(modele.id) },
    ...(props.onSupprimerDisque ? [{ libelle: 'Supprimer du disque', destructive: true,
      onChoisir: (): void => props.onSupprimerDisque?.(modele) }] : []),
  ];
}

function Ligne({ props, ouvert, onBasculer }: { props: LigneModeleProps; ouvert: boolean; onBasculer: () => void }) {
  const { modele } = props;
  return (
    <div className={cn(COLONNES, 'px-4 py-3 transition-colors duration-fast hover:bg-surface')}>
      <button type="button" onClick={(): void => props.onBasculerFavori?.(modele)} aria-pressed={modele.favori}
        title={modele.favori ? 'Retirer des favoris' : 'Mettre en favori'}
        className={cn('flex h-6 w-6 items-center justify-center rounded transition-colors',
          modele.favori ? 'text-caution' : 'text-text-3 hover:text-text-2')}>
        <Etoile marque={modele.favori} />
      </button>
      <button type="button" onClick={onBasculer} aria-expanded={ouvert} className="min-w-0 text-left">
        <span className="block truncate text-sm text-text">{modele.fichier ?? modele.depot}</span>
        <span className="block truncate font-mono text-xs text-text-3">{modele.depot}</span>
      </button>
      <span className="font-mono text-xs text-text-2">{modele.format}</span>
      <span className="font-mono text-xs tabular-nums text-text-2">{octetsLisibles(modele.taille_octets)}</span>
      <button type="button" onClick={onBasculer} className="min-w-0 text-left" tabIndex={-1}>
        <BarreCarte faisabilite={evaluer(modele.taille_octets, props.budget)} />
      </button>
      <span className="flex justify-end">
        {props.onCharger !== undefined && (
          <Button size="sm" variant="secondary" onClick={(): void => props.onCharger?.(modele)}>Charger</Button>
        )}
      </span>
    </div>
  );
}

export function LigneModele(props: LigneModeleProps): ReactElement {
  const [ouvert, setOuvert] = useState(false);
  const [rapport, setRapport] = useState<RapportCoherence | null>(null);
  const verifier = (): void => {
    setOuvert(true);
    verifierCoherence(props.modele.id).then(setRapport)
      .catch((cause: unknown) => journal.erreur(`vérification de ${props.modele.id}`, cause));
  };
  return (
    <MenuContextuel entrees={entreesMenu(props, verifier)}>
      {(_menu: ApiMenuContextuel): ReactElement => (
        <div className="border-b border-border last:border-b-0">
          <Ligne props={props} ouvert={ouvert} onBasculer={(): void => setOuvert(!ouvert)} />
          <AnimatePresence initial={false}>
            {ouvert && <Detail modele={props.modele} rapport={rapport} onVerifier={verifier} props={props} />}
          </AnimatePresence>
        </div>
      )}
    </MenuContextuel>
  );
}
