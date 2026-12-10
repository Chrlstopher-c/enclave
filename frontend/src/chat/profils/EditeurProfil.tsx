/*
 * Formulaire d'un profil : nom, style, mode projet, Haiku, outils, réglages du modèle. Contrôlé : le brouillon vit
 * dans la modale, qui seule enregistre.
 */

import type { ReactElement } from 'react';
import type { ParametresEchantillonnage } from '../api/contrats';
import {
  ChampCurseur,
  ChampEntier,
  ChampTexte,
  MIN_P,
  PENALITE_PRESENCE,
  PENALITE_REPETITION,
  TEMPERATURE,
  TOP_K,
  TOP_P,
} from '../reglages';
import type { EditionProfil } from './api-profils';
import { ChoixOutils } from './ChoixOutils';
import { Interrupteur } from './Interrupteur';

export interface EditeurProfilProps {
  readonly brouillon: EditionProfil;
  readonly onChanger: (brouillon: EditionProfil) => void;
}

const STYLE = {
  libelle: 'Style',
  effet: 'Consigne de ton et de comportement, placée en tête de chaque tour pour toutes les conversations du profil.',
  absence: '',
};

function Section({ titre, children }: { readonly titre: string; readonly children: ReactElement | ReactElement[] }) {
  return (
    <section className="eh-entre space-y-3 rounded-lg border border-border bg-bg p-4 lg:p-5">
      <h3 className="text-md font-semibold tracking-tight text-text">{titre}</h3>
      {children}
    </section>
  );
}

function Reglages({ parametres, onChanger }: {
  readonly parametres: ParametresEchantillonnage;
  readonly onChanger: (maj: Partial<ParametresEchantillonnage>) => void;
}): ReactElement {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <ChampCurseur id="profil-temperature" definition={TEMPERATURE} valeur={parametres.temperature}
        onChanger={(temperature) => onChanger({ temperature })} />
      <ChampCurseur id="profil-top-p" definition={TOP_P} valeur={parametres.top_p}
        onChanger={(top_p) => onChanger({ top_p })} />
      <ChampEntier id="profil-top-k" definition={TOP_K} valeur={parametres.top_k}
        onChanger={(top_k) => onChanger({ top_k })} />
      <ChampCurseur id="profil-min-p" definition={MIN_P} valeur={parametres.min_p}
        onChanger={(min_p) => onChanger({ min_p })} />
      <ChampCurseur id="profil-presence" definition={PENALITE_PRESENCE} valeur={parametres.penalite_presence}
        onChanger={(penalite_presence) => onChanger({ penalite_presence })} />
      <ChampCurseur id="profil-repetition" definition={PENALITE_REPETITION} valeur={parametres.penalite_repetition}
        onChanger={(penalite_repetition) => onChanger({ penalite_repetition })} />
    </div>
  );
}

function Identite({ brouillon, onChanger }: EditeurProfilProps): ReactElement {
  return (
    <>
      <div className="space-y-1">
        <label htmlFor="profil-nom" className="block text-xs text-text-2">Nom</label>
        <input id="profil-nom" value={brouillon.nom} maxLength={60}
          onChange={(e) => onChanger({ ...brouillon, nom: e.target.value })}
          className="min-h-[44px] w-full rounded-sm border border-border bg-surface-2 px-2 text-sm text-text
            outline-none focus:border-border-strong lg:min-h-[32px]" />
      </div>
      <ChampTexte id="profil-style" definition={STYLE} valeur={brouillon.style} lignes={5}
        exemple="Ex. : réponds en français, ton direct, sans remplissage."
        onChanger={(style) => onChanger({ ...brouillon, style })} />
    </>
  );
}

export function EditeurProfil({ brouillon, onChanger }: EditeurProfilProps): ReactElement {
  return (
    <div className="space-y-3">
      <Section titre="Identité">
        <Identite brouillon={brouillon} onChanger={onChanger} />
      </Section>
      <Section titre="Comportement au choix du profil">
        <Interrupteur libelle="Mode projet" actif={brouillon.mode_projet}
          aide="Travaille dans un dossier de projet. Coupé : le projet est retiré de la conversation."
          onBasculer={() => onChanger({ ...brouillon, mode_projet: !brouillon.mode_projet })} />
        <Interrupteur libelle="Haiku écrit le code" actif={brouillon.hybride}
          aide="Valeur de départ du bouton « Haiku » ; il reste réglable par conversation."
          onBasculer={() => onChanger({ ...brouillon, hybride: !brouillon.hybride })} />
      </Section>
      <Section titre="Outils">
        <ChoixOutils valeur={brouillon.outils} onChanger={(outils) => onChanger({ ...brouillon, outils })} />
      </Section>
      <Section titre="Réglages du modèle">
        <Reglages parametres={brouillon.parametres}
          onChanger={(maj) => onChanger({ ...brouillon, parametres: { ...brouillon.parametres, ...maj } })} />
      </Section>
    </div>
  );
}
