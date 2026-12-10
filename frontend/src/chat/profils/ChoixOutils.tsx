/*
 * Outils d'un profil : « tous » (le défaut, `null`) ou une sélection par familles. Le catalogue vient du serveur,
 * avec repli sur le catalogue local s'il ne répond pas.
 */

import { useEffect, useState, type ReactElement } from 'react';
import { journal } from '../api/journal';
import { listerOutilsDisponibles } from '../conversation/api-outils';
import {
  CATALOGUE_OUTILS,
  LIBELLE_GROUPE,
  type GroupeOutils,
  type OutilDisponible,
} from '../conversation/outils-catalogue';
import { Interrupteur } from './Interrupteur';

export interface ChoixOutilsProps {
  readonly valeur: readonly string[] | null;
  readonly onChanger: (valeur: readonly string[] | null) => void;
}

function useCatalogue(): readonly OutilDisponible[] {
  const [catalogue, setCatalogue] = useState<readonly OutilDisponible[]>(CATALOGUE_OUTILS);
  useEffect((): (() => void) => {
    const controleur = new AbortController();
    listerOutilsDisponibles(controleur.signal)
      .then(setCatalogue)
      .catch((cause: unknown): void => {
        if (!controleur.signal.aborted) {
          journal.avertissement('catalogue d’outils non servi, repli local', cause);
        }
      });
    return (): void => controleur.abort();
  }, []);
  return catalogue;
}

function parGroupe(catalogue: readonly OutilDisponible[]): [GroupeOutils, OutilDisponible[]][] {
  const groupes = new Map<GroupeOutils, OutilDisponible[]>();
  for (const outil of catalogue) {
    groupes.set(outil.groupe, [...(groupes.get(outil.groupe) ?? []), outil]);
  }
  return [...groupes.entries()];
}

function CaseOutil({ outil, coche, onBasculer }: {
  readonly outil: OutilDisponible;
  readonly coche: boolean;
  readonly onBasculer: () => void;
}): ReactElement {
  return (
    <label className="flex min-h-[36px] cursor-pointer items-start gap-2 rounded-sm px-1 py-1 hover:bg-surface-2">
      <input type="checkbox" checked={coche} onChange={onBasculer} className="mt-0.5 accent-[var(--accent)]" />
      <span className="min-w-0">
        <span className="block font-mono text-2xs text-text">{outil.nom}</span>
        <span className="block text-2xs leading-snug text-text-3">{outil.description}</span>
      </span>
    </label>
  );
}

function GrilleOutils({ catalogue, choisis, onBasculer }: {
  readonly catalogue: readonly OutilDisponible[];
  readonly choisis: ReadonlySet<string>;
  readonly onBasculer: (nom: string) => void;
}): ReactElement {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {parGroupe(catalogue).map(([groupe, outils]) => (
        <div key={groupe} className="space-y-1">
          <h4 className="text-2xs font-semibold uppercase tracking-wide text-text-3">{LIBELLE_GROUPE[groupe]}</h4>
          {outils.map((outil) => (
            <CaseOutil key={outil.nom} outil={outil} coche={choisis.has(outil.nom)}
              onBasculer={() => onBasculer(outil.nom)} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ChoixOutils({ valeur, onChanger }: ChoixOutilsProps): ReactElement {
  const catalogue = useCatalogue();
  const tous = valeur === null;
  const choisis = new Set(valeur ?? []);
  const basculer = (nom: string): void => {
    const suivant = new Set(choisis);
    if (suivant.has(nom)) {
      suivant.delete(nom);
    } else {
      suivant.add(nom);
    }
    onChanger(catalogue.map((o) => o.nom).filter((n) => suivant.has(n)));
  };
  return (
    <section className="space-y-2">
      <Interrupteur
        libelle="Tous les outils"
        aide="Coupé : seuls les outils cochés sont proposés au modèle."
        actif={tous}
        onBasculer={() => onChanger(tous ? catalogue.map((o) => o.nom) : null)}
      />
      {!tous && <GrilleOutils catalogue={catalogue} choisis={choisis} onBasculer={basculer} />}
    </section>
  );
}
