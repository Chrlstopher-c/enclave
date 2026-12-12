/*
 * Une réponse de modèle telle qu'elle doit se lire (5.1, à la manière de Claude Desktop) : une SUITE dans l'ordre
 * où le travail s'est fait, sans carte englobante —
 *   - réflexion : bloc repliable, ouvert pendant qu'il s'écrit, replié à sa fin avec sa première phrase ;
 *   - note visible du modèle (texte écrit entre deux actions) : texte normal ;
 *   - action : une ligne compacte (`LigneAction`), détail au clic ; artefact créé ou fichier présenté : sa carte ;
 *   - message glissé par l'utilisateur pendant le travail : à sa place, comme ses autres messages ;
 *   - réponse finale : Markdown en clair, après le reste, hors de toute carte.
 *
 * C'est ici que chaque segment reçoit sa forme, et UNIQUEMENT ici : une seule table de routage par balisage.
 * Le cas « rien hors du raisonnement » est nommé au lieu d'être laissé vide.
 */

import { useMemo } from 'react';
import type { ReactElement } from 'react';
import {
  CarteArtefact,
  CarteLien,
  CarteVersionArtefact,
  artefactDepuisSegment,
  lienDepuisSegment,
  versionDepuisSegment,
} from '../artefacts';
import { RenduMarkdown } from '../markdown';
import { BlocRaisonnement } from './BlocRaisonnement';
import { BlocReflexion } from './BlocReflexion';
import { LigneAction } from './LigneAction';
import { lireAppel } from './lecture-appel';
import { segmenterReponse, type ReponseSegmentee, type SegmentRaisonnement } from './extraction';
import { avecReflexionImplicite } from './tour';

function SansReponse({ segmentee, actif }: { readonly segmentee: ReponseSegmentee; readonly actif: boolean }) {
  // Pendant la génération, « pas encore de réponse » n'est pas une information : la suite montre déjà l'activité.
  if (actif || segmentee.raisonnements.length === 0) {
    return null;
  }
  const dernier = segmentee.raisonnements[segmentee.raisonnements.length - 1];
  const coupe = dernier !== undefined && !dernier.complet;
  return (
    <p className="pt-1 text-xs text-caution">
      {coupe
        ? "La génération s'est arrêtée en plein raisonnement : aucune réponse n'a été écrite."
        : "Le modèle n'a rien écrit en dehors de son raisonnement."}
    </p>
  );
}

/** Message envoyé par l'utilisateur pendant le travail : il s'affiche dans le fil, comme ses autres messages. */
function ConsigneGlissee({ texte }: { readonly texte: string }): ReactElement {
  const message = texte.replace(/^id:[\w-]+\n/, '');
  return (
    <div className="eh-entre flex justify-end py-2">
      <div className="max-w-[92%] lg:max-w-[80%]">
        <div className="rounded-2xl rounded-br-md border border-border bg-surface-2 px-4 py-2.5">
          <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-text">{message}</p>
        </div>
        <p className="mt-1 text-right text-2xs text-text-3">Envoyé pendant le travail · lu par l'agent ici</p>
      </div>
    </div>
  );
}

/* L'ordre compte : la forme la plus spécifique d'abord — un artefact créé porte aussi la forme d'un appel réussi. */
function Action({ segment, actif }: { readonly segment: SegmentRaisonnement; readonly actif: boolean }) {
  const version = versionDepuisSegment(segment);
  if (version !== null) {
    return <div className="py-1.5"><CarteVersionArtefact version={version} /></div>;
  }
  const artefact = artefactDepuisSegment(segment);
  if (artefact !== null) {
    return <div className="py-1.5"><CarteArtefact artefact={artefact} /></div>;
  }
  const lien = lienDepuisSegment(segment);
  if (lien !== null) {
    return <div className="py-1.5"><CarteLien lien={lien} /></div>;
  }
  const appel = lireAppel(segment.texte, actif && !segment.complet);
  if (appel === null) {
    return <BlocRaisonnement segment={segment} rang={null} actif={actif && !segment.complet} />;
  }
  return <LigneAction appel={appel} />;
}

function SegmentRendu({ segment, actif }: { readonly segment: SegmentRaisonnement; readonly actif: boolean }) {
  switch (segment.convention) {
    case 'appel':
      // L'appel brut du modèle double la ligne d'action : la trace reste dans le message, pas à l'écran.
      return null;
    case 'consigne':
      return <ConsigneGlissee texte={segment.texte} />;
    case 'outil':
      return <Action segment={segment} actif={actif} />;
    case 'etape':
      return segment.texte.trim() === '' ? null : (
        <div className="min-w-0 py-1.5"><RenduMarkdown source={segment.texte.trim()} /></div>
      );
    default:
      return <BlocReflexion texte={segment.texte} enCours={actif && !segment.complet} />;
  }
}

export interface ReponseModeleProps {
  source: string;
  /** `true` pendant le streaming : seul moyen de distinguer un bloc qui grandit d'un bloc figé. */
  actif?: boolean;
}

export function ReponseModele({ source, actif = false }: ReponseModeleProps): ReactElement {
  // Le streaming remplace `source` à chaque fragment : la séparation est mémoïsée sur le texte reçu.
  const segmentee = useMemo(() => avecReflexionImplicite(source, segmenterReponse(source), actif), [source, actif]);
  const visible = segmentee.visible.trim();
  return (
    <div className="min-w-0">
      {segmentee.raisonnements.length > 0 && (
        <div className="min-w-0 space-y-0.5">
          {segmentee.raisonnements.map((segment, index) => (
            <SegmentRendu key={index} segment={segment} actif={actif} />
          ))}
        </div>
      )}
      {visible !== '' ? (
        <div className={segmentee.raisonnements.length > 0 ? 'pt-3' : undefined}>
          <RenduMarkdown source={visible} />
        </div>
      ) : (
        <SansReponse segmentee={segmentee} actif={actif} />
      )}
    </div>
  );
}
