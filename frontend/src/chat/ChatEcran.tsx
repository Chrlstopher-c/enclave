import { useCallback, useMemo, useState } from 'react';
import type { ReactElement } from 'react';
import { Feuille, Modal, useEstGrandEcran } from '../shared/design';
import { FournisseurActions, useActionsFil, type EtatActionsFil } from './actions';
import {
  FournisseurAtelier,
  useAtelier,
  type CapacitesAtelier,
  type EtatAtelier,
  type VersionArtefact,
} from './artefacts';
import { Composeur } from './conversation/Composeur';
import { useMessagesEnAttente } from './conversation/useMessagesEnAttente';
import { FilMessages } from './conversation/FilMessages';
import { ListeConversations } from './conversation/ListeConversations';
import { PanneauOutils } from './conversation/PanneauOutils';
import { useSelectionOutils } from './conversation/useSelectionOutils';
import { EnTeteChat, type EnTeteChatProps } from './EnTeteChat';
import { PanneauFichiers } from './projet';
import { ModaleReglages } from './reglages';
import type { CibleChargement } from './plan/cible';
import { CoteDroit } from './ColonneDroite';
import { debitConversation } from './debit';
import { useEcranChat, type EtatEcranChat } from './useEcranChat';
import { useProjetProfils } from './useProjetProfils';
import { useTiroirsChat, type EtatTiroirsChat } from './useTiroirsChat';

/*
 * Écran de conversation. Trois colonnes : les conversations, l'échange, et le plan de chargement.
 *
 * Le plan occupe une colonne permanente plutôt qu'une modale : ce n'est pas une étape qu'on
 * traverse avant de discuter, c'est l'état de la machine pendant qu'on discute. Le débit mesuré de
 * la dernière réponse remonte d'ailleurs du fil vers le plan — la conversation devient la mesure.
 *
 * Un artefact ouvert PREND LA PLACE du plan dans la colonne de droite, il ne s'y empile pas : le
 * plan dit l'état de la machine, l'artefact est ce qu'on regarde — deux moments différents, une
 * seule colonne, et la fermeture rend le plan tel qu'on l'avait laissé. Sous 1024 px, chacun des
 * trois panneaux latéraux devient un tiroir (`Feuille`) et l'échange prend tout l'écran.
 */

function FilVide({ cible }: { cible: CibleChargement | null }): ReactElement {
  return (
    <div className="mx-auto flex h-full max-w-md flex-col justify-center text-center">
      <p className="text-sm leading-relaxed text-text-2">
        {cible === null
          ? 'Sélectionnez un modèle pour voir le plan de chargement calculé pour cette machine.'
          : 'Le plan est calculé à droite. Chargez le modèle, puis écrivez votre premier message.'}
      </p>
    </div>
  );
}

/*
 * Le composeur (texte, pièces jointes) ne se bloque QUE faute de conversation : `!moteurPret` en
 * ferait une condition d'envoi, ce que la règle de l'opérateur interdit explicitement (Composeur.tsx)
 * — l'application transmet toujours, y compris sans modèle chargé ; c'est au modèle de répondre
 * qu'il ne voit rien, avec ses mots, jamais à l'interface de refuser à sa place.
 */
function empechementSaisie(conversationChoisie: boolean, moteurPret: boolean): string {
  if (!conversationChoisie) {
    return 'Créez une conversation pour commencer.';
  }
  if (!moteurPret) {
    // « à droite » n'existe plus sous 1024 px, où le plan est un tiroir : nommer le panneau, pas
    // sa position, sinon la remédiation désigne un endroit absent au doigt.
    return (
      'Aucun modèle chargé : la réponse ne pourra pas être générée tant que le panneau de plan '
      + 'n’en charge un.'
    );
  }
  return '';
}

interface ColonneProps {
  etat: EtatEcranChat;
  cible: CibleChargement | null;
}

interface ColonneEchangeProps extends ColonneProps {
  fil: EtatActionsFil;
  tiroirs: EtatTiroirsChat;
  capacites: CapacitesAtelier;
  onOutils: () => void;
  actionsProjet: ActionsProjetEntete;
}

/* Ce que l'en-tête montre du projet confié : le bouton de la modale et celui du panneau de fichiers. */
type ActionsProjetEntete = Pick<
  EnTeteChatProps, 'projet' | 'onProjet' | 'onFichiers' | 'fichiersOuverts' | 'hybride' | 'onHybride' | 'profil'
>;

function ColonneEchange(props: ColonneEchangeProps): ReactElement {
  const { etat, cible, fil, tiroirs, capacites, onOutils } = props;
  const { courante, moteurPret } = etat;
  // Deux flux peuvent alimenter le fil : le composeur et un rejeu lancé depuis un message. Le
  // moteur n'en sert qu'un à la fois (le backend refuse le second), donc l'écran n'en montre qu'un.
  const genere = courante.genere || fil.genere;
  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col">
      <EnTeteChat
        titre={courante.detail?.conversation.titre ?? 'Conversation'}
        modele={etat.chargement.statut?.modele ?? cible?.nomModele ?? null}
        pret={moteurPret}
        debit={debitConversation(courante.messages, fil.activite ?? courante.activite, genere)}
        onReglages={() => etat.ouvrirReglages(true)}
        onOutils={onOutils}
        {...props.actionsProjet}
        onOuvrirConversations={() => tiroirs.ouvrir('conversations')}
        onOuvrirPlan={() => tiroirs.ouvrir('plan')}
      />
      <LigneErreur texte={courante.erreur ?? fil.erreur} />
      {/* `fil.messages` est le chemin de branche servi par le serveur ; tant qu'il n'est pas
          arrivé il vaut `null` et l'historique déjà chargé fait foi — aucun chemin n'est déduit. */}
      <FournisseurActions valeur={fil.actions}>
        <FournisseurAtelier valeur={capacites}>
          <FilMessages
            messages={fil.messages ?? courante.messages}
            brouillon={fil.brouillon ?? courante.brouillon}
            compactionEnCours={courante.compactionEnCours}
            activite={fil.activite ?? courante.activite}
            vide={<FilVide cible={cible} />}
          />
        </FournisseurAtelier>
      </FournisseurActions>
      <ComposeurEchange etat={etat} fil={fil} genere={genere} />
    </section>
  );
}

function ComposeurEchange({
  etat,
  fil,
  genere,
}: {
  etat: EtatEcranChat;
  fil: EtatActionsFil;
  genere: boolean;
}): ReactElement {
  const { courante, conversationActive, moteurPret } = etat;
  const file = useMessagesEnAttente(conversationActive, genere, fil.brouillon ?? courante.brouillon, (texte) =>
    envoyer(courante, fil, texte, []),
  );
  return (
    <Composeur
      genere={genere}
      desactive={conversationActive === null}
      empechement={empechementSaisie(conversationActive !== null, moteurPret)}
      conversationId={conversationActive}
      onEnvoyer={(contenu, fichierIds) => envoyer(courante, fil, contenu, fichierIds)}
      onAnnuler={() => interrompre(courante, fil)}
      onGlisser={file.glisser}
      enAttente={file.enAttente}
    />
  );
}

function LigneErreur({ texte }: { texte: string | null }): ReactElement | null {
  if (texte === null) {
    return null;
  }
  return <p className="shrink-0 border-b border-border px-3 py-2 text-xs text-critical lg:px-6">{texte}</p>;
}

/*
 * L'envoi est signalé aux deux états. Le fil de branche affiche le chemin servi par le serveur : il
 * ignore l'optimisme local de `useConversation`, et sans ce signal le message parti resterait
 * invisible jusqu'à la fin de la génération.
 */
function envoyer(
  courante: EtatEcranChat['courante'],
  fil: EtatActionsFil,
  contenu: string,
  fichierIds: string[],
): void {
  fil.noterEnvoi(contenu);
  void courante.envoyer(contenu, fichierIds);
}

/* L'arrêt vise le tour réellement en cours ; chaque flux ignore la demande s'il n'a rien à couper. */
function interrompre(courante: EtatEcranChat['courante'], fil: EtatActionsFil): void {
  void courante.annuler();
  void fil.annuler();
}

/*
 * Modale de sélection des outils. Une modale et non un volet des réglages : les réglages vivent
 * dans `chat/reglages/` (hors du périmètre de cette refonte), et la sélection d'outils est un
 * choix de CAPACITÉS qui mérite d'être atteignable en un geste depuis l'entête — voir le rapport
 * pour la fusion éventuelle des deux surfaces.
 */
function ModaleOutils({
  conversationId,
  ouvert,
  onFermer,
}: {
  conversationId: string | null;
  ouvert: boolean;
  onFermer: () => void;
}): ReactElement {
  const selection = useSelectionOutils(conversationId);
  return (
    <Modal open={ouvert} onClose={onFermer} title="Outils du modèle" size="md">
      <PanneauOutils
        catalogue={selection.catalogue}
        actifs={selection.actifs}
        persistee={selection.persistee}
        onBasculer={selection.basculer}
        onBasculerGroupe={selection.basculerGroupe}
      />
    </Modal>
  );
}

/*
 * Modale de réglages complète : prompt système, échantillonnage, plafond de réponse, séquences
 * d'arrêt. Elle remplace l'ancien panneau en lecture partielle — c'est elle qui adosse le plafond
 * de réponse aux mesures réelles de la conversation, ce que réclamait la troncature systématique
 * des réponses des modèles de raisonnement.
 */
function PanneauDeReglages({ etat }: { etat: EtatEcranChat }): ReactElement | null {
  const detail = etat.courante.detail;
  if (detail === null || etat.conversationActive === null) {
    return null;
  }
  return (
    <ModaleReglages
      ouvert={etat.reglagesOuverts}
      conversationId={etat.conversationActive}
      reglages={detail.reglages}
      messages={etat.courante.messages}
      onFermer={() => etat.ouvrirReglages(false)}
    />
  );
}

/*
 * Ouvrir ou créer une conversation change l'écran DERRIÈRE le voile : garder le tiroir ouvert
 * masquerait le résultat de l'action qu'on vient de déclencher. Au-dessus du seuil, `fermer` porte
 * sur un état déjà nul — le comportement de la colonne en flux est inchangé.
 */
function TiroirConversations({ etat, tiroirs }: { etat: EtatEcranChat; tiroirs: EtatTiroirsChat }): ReactElement {
  return (
    <Feuille
      ouverte={tiroirs.tiroir === 'conversations'}
      onFermer={tiroirs.fermer}
      cote="gauche"
      titre="Conversations"
    >
      <ListeConversations
        conversations={etat.liste.conversations}
        archivees={etat.liste.archivees}
        conversationActive={etat.conversationActive}
        erreur={etat.liste.erreur}
        onOuvrir={(id) => {
          etat.choisirConversation(id);
          tiroirs.fermer();
        }}
        onCreer={() => {
          etat.creerConversation();
          tiroirs.fermer();
        }}
        onSupprimer={etat.supprimerConversation}
        onRenommer={etat.renommerConversation}
        // L'archivage passe directement par l'état de liste : `useEcranChat` n'a pas à connaître
        // un geste qui ne change ni la conversation courante ni le moteur.
        onArchiver={(id, archivee) => void etat.liste.archiver(id, archivee)}
        onChargerArchivees={() => void etat.liste.chargerArchivees()}
      />
    </Feuille>
  );
}

/* Panneau des fichiers du projet : colonne en flux sur grand écran, tiroir en dessous du seuil. */
function TiroirFichiers({ projet, onFermer }: { projet: string | null; onFermer: () => void }): ReactElement | null {
  if (projet === null) {
    return null;
  }
  return (
    <Feuille ouverte onFermer={onFermer} cote="droite" titre="Fichiers du projet">
      <PanneauFichiers key={projet} projet={projet} onFermer={onFermer} />
    </Feuille>
  );
}

export interface ChatEcranProps {
  /**
   * Modèle sélectionné et entrées mesurées du planificateur, fournis par les domaines `models` et
   * `system`. La référence doit être stable entre deux rendus : elle déclenche la replanification.
   */
  cible: CibleChargement | null;
}

/*
 * Câblage de l'atelier sur l'écran : mêmes messages que le fil, et ouverture qui déclenche le
 * tiroir sous le seuil — la carte cliquée doit MONTRER l'artefact, pas seulement changer un état.
 */
function useAtelierEcran(
  etat: EtatEcranChat,
  fil: EtatActionsFil,
  tiroirs: EtatTiroirsChat,
  grandEcran: boolean,
): { atelier: EtatAtelier; capacites: CapacitesAtelier } {
  // L'atelier lit le MÊME chemin que le fil : une version créée dans une branche abandonnée
  // n'existe pas ici, et une version tout juste fermée dans le brouillon est déjà ouvrable.
  const atelier = useAtelier(fil.messages ?? etat.courante.messages, fil.brouillon ?? etat.courante.brouillon);
  const ouvrirVersion = useCallback(
    (version: VersionArtefact): void => {
      atelier.ouvrir(version);
      if (!grandEcran) {
        tiroirs.ouvrir('artefact');
      }
    },
    [atelier, grandEcran, tiroirs],
  );
  const capacites = useMemo(
    () => ({ ouvrirVersion, artefactOuvert: atelier.ouvert?.artefact.artefact_id ?? null }),
    [ouvrirVersion, atelier.ouvert],
  );
  return { atelier, capacites };
}

export function ChatEcran({ cible }: ChatEcranProps): ReactElement {
  const etat = useEcranChat(cible);
  const [outilsOuverts, setOutilsOuverts] = useState<boolean>(false);
  const projet = useProjetProfils(etat.conversationActive);
  // `courante.genere` est passé au fil de branche : c'est le seul signal qui dit qu'un tour occupe
  // déjà le moteur, et sa fin est le moment où la feuille active a pu changer sans qu'on l'ait
  // demandé — donc le moment où la vue de branche doit être relue.
  const fil = useActionsFil(etat.conversationActive, etat.courante.genere);
  const tiroirs = useTiroirsChat();
  const grandEcran = useEstGrandEcran();
  const { atelier, capacites } = useAtelierEcran(etat, fil, tiroirs, grandEcran);
  return (
    <div className="flex h-full min-h-0 overflow-x-hidden bg-bg">
      <TiroirConversations etat={etat} tiroirs={tiroirs} />
      <ColonneEchange
        etat={etat}
        cible={cible}
        fil={fil}
        tiroirs={tiroirs}
        capacites={capacites}
        onOutils={() => setOutilsOuverts(true)}
        actionsProjet={projet.actions}
      />
      <TiroirFichiers projet={projet.projetPanneau} onFermer={projet.fermerPanneau} />
      <CoteDroit {...{ etat, cible, atelier, tiroirs, grandEcran }} projet={projet.liaison.projet} />
      <ModaleOutils
        conversationId={etat.conversationActive}
        ouvert={outilsOuverts}
        onFermer={() => setOutilsOuverts(false)}
      />
      {projet.modales}
      <PanneauDeReglages etat={etat} />
    </div>
  );
}
