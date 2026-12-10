/*
 * Côté droit de l'écran de chat : l'espace de travail (Agent, Aperçu, Terminal, Moteur), ou l'artefact ouvert.
 *
 * Le plan dit ce que le chargement a COÛTÉ ; le contexte dit ce que la conversation CONSOMME. Sur grand écran ils
 * vivent dans deux onglets de l'espace de travail (Moteur, Agent) ; sous 1024 px, le tiroir les empile.
 *
 * La conversion `contenu` -> `content` est nécessaire et non cosmétique : le domaine `chat` persiste en français,
 * le contrat des moteurs est en anglais. Compter les tokens exige la forme qui repart réellement au modèle.
 */

import { useMemo, type ReactElement } from 'react';
import { cn, Feuille } from '../shared/design';
import { PanneauArtefact, type EtatAtelier } from './artefacts';
import { PanneauContexte } from './contexte';
import { EspaceTravail } from './espace/EspaceTravail';
import { PlanAgent } from './plan/PlanAgent';
import { PanneauPlan } from './plan/PanneauPlan';
import type { CibleChargement } from './plan/cible';
import { PlafondReponseRapide } from './reglages';
import type { EtatEcranChat } from './useEcranChat';
import type { EtatTiroirsChat } from './useTiroirsChat';

interface ColonneProps {
  readonly etat: EtatEcranChat;
  readonly cible: CibleChargement | null;
}

function PlafondDeConversation({ etat }: { etat: EtatEcranChat }): ReactElement | null {
  const detail = etat.courante.detail;
  if (detail === null || etat.conversationActive === null) {
    return null;
  }
  return (
    <PlafondReponseRapide conversationId={etat.conversationActive} reglages={detail.reglages}
      onEnregistre={etat.courante.appliquerReglages} />
  );
}

function Contexte({ etat, cible }: ColonneProps): ReactElement {
  const messagesMoteur = etat.courante.messages.map((message) => ({ role: message.role, content: message.contenu }));
  return (
    <PanneauContexte
      conversationId={etat.conversationActive}
      direct={etat.courante.genere ? (etat.courante.activite?.activite.contexte ?? null) : null}
      promptSysteme={etat.courante.detail?.reglages.prompt_systeme ?? ''}
      messages={messagesMoteur}
      modeleCharge={cible?.demande.metadonnees.identifiant ?? null}
      // Une génération en cours fait varier le décompte à chaque fragment : mesurer alors coûterait une
      // tokenisation par token reçu, sur le verrou du moteur qui génère.
      actif={!etat.courante.genere}
    />
  );
}

function Plan({ etat, cible }: ColonneProps): ReactElement {
  return (
    <PanneauPlan cible={cible} etatPlan={etat.etatPlan} chargement={etat.chargement}
      debitObserve={etat.courante.debitObserve} plafondReponse={<PlafondDeConversation etat={etat} />} />
  );
}

/* Tiroir sous 1024 px : tout empilé, la largeur vient du panneau (une largeur fixe déborderait à 390 px). */
function ColonnePlan({ etat, cible }: ColonneProps): ReactElement {
  return (
    <div className="flex w-full min-w-0 max-w-full flex-col gap-3 overflow-y-auto overflow-x-hidden p-3">
      <PlanAgent taches={etat.courante.taches} />
      <Plan etat={etat} cible={cible} />
      <Contexte etat={etat} cible={cible} />
    </div>
  );
}

/** « 3/5 » : tâches faites sur tâches posées, pour la pastille de l'onglet Agent. */
function avancementTaches(etat: EtatEcranChat): string | null {
  const taches = etat.courante.taches ?? [];
  const faites = taches.filter((t) => t.etat === 'done' || t.etat === 'fait').length;
  return taches.length === 0 ? null : `${faites}/${taches.length}`;
}

/*
 * La colonne de droite n'a qu'un occupant à la fois : l'artefact ouvert, sinon l'espace de travail. Elle garde SA
 * largeur dans les deux cas : un panneau qui redimensionne le fil ferait sauter le texte qu'on lit.
 */
function ColonneDroite({ etat, cible, atelier, projet }: ColonneProps & {
  readonly atelier: EtatAtelier;
  readonly projet: string | null;
}): ReactElement {
  const contenus = useMemo(
    () => etat.courante.messages.filter((m) => m.role === 'assistant').map((m) => m.contenu),
    [etat.courante.messages],
  );
  return (
    <aside className={cn('flex h-full w-full min-w-0 max-w-full flex-col',
      'lg:w-[28rem] lg:shrink-0 lg:border-l lg:border-border')}>
      {atelier.ouvert !== null ? (
        <div className="min-h-0 flex-1 p-3">
          <PanneauArtefact artefact={atelier.ouvert.artefact} version={atelier.ouvert.version}
            onChoisirVersion={atelier.choisirVersion} onFermer={atelier.fermer} />
        </div>
      ) : (
        <EspaceTravail projet={projet} contenus={contenus} badgeAgent={avancementTaches(etat)}
          agent={<><PlanAgent taches={etat.courante.taches} /><Contexte etat={etat} cible={cible} /></>}
          moteur={<Plan etat={etat} cible={cible} />} />
      )}
    </aside>
  );
}

/* Le tiroir d'artefact n'existe que sous le seuil ; au-dessus, la colonne de droite l'affiche. */
function TiroirArtefact({ atelier, tiroirs }: { atelier: EtatAtelier; tiroirs: EtatTiroirsChat }): ReactElement | null {
  if (atelier.ouvert === null) {
    return null;
  }
  return (
    <Feuille ouverte={tiroirs.tiroir === 'artefact'} onFermer={tiroirs.fermer} cote="droite" titre="Artefact">
      <div className="h-full min-h-0 p-3">
        <PanneauArtefact
          artefact={atelier.ouvert.artefact}
          version={atelier.ouvert.version}
          onChoisirVersion={atelier.choisirVersion}
          onFermer={() => {
            atelier.fermer();
            tiroirs.fermer();
          }}
        />
      </div>
    </Feuille>
  );
}

export interface CoteDroitProps extends ColonneProps {
  readonly atelier: EtatAtelier;
  readonly tiroirs: EtatTiroirsChat;
  readonly grandEcran: boolean;
  readonly projet: string | null;
}

/*
 * Deux tiroirs distincts à droite plutôt qu'un tiroir à contenu variable : fermer l'un ne fait pas surgir l'autre.
 * Au-dessus du seuil, la Feuille est un passe-plat et la colonne de droite arbitre seule.
 */
export function CoteDroit({ etat, cible, atelier, tiroirs, grandEcran, projet }: CoteDroitProps): ReactElement {
  return (
    <>
      <Feuille ouverte={tiroirs.tiroir === 'plan'} onFermer={tiroirs.fermer} cote="droite" titre="Espace de travail">
        {grandEcran ? (
          <ColonneDroite etat={etat} cible={cible} atelier={atelier} projet={projet} />
        ) : (
          <ColonnePlan etat={etat} cible={cible} />
        )}
      </Feuille>
      {!grandEcran && <TiroirArtefact atelier={atelier} tiroirs={tiroirs} />}
    </>
  );
}
