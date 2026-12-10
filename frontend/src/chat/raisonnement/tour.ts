/*
 * Lecture d'un tour d'agent pour l'affichage en suite lisible (épique 5.1) : fonctions pures, sans rendu.
 *
 * - réflexion implicite : avec `--reasoning-format none`, la réflexion d'une étape arrive SANS `<think>` et ne se
 *   referme qu'à `</think>`. Pendant le streaming d'une étape suivante, ce texte passerait pour la réponse puis
 *   sauterait dans un bloc de réflexion ; on le range tout de suite là où il finira ;
 * - durée, issue « en fond », diff : lues dans le texte enregistré, jamais estimées.
 */

import type { ReponseSegmentee, SegmentRaisonnement } from './extraction';

const MARQUEUR_FIN_ETAPE = '<etape-fin/>';
const BALISES_REFLEXION = ['<think>', '</think>', '<process>', '</process>'];

function derniereEtape(source: string): string {
  const position = source.lastIndexOf(MARQUEUR_FIN_ETAPE);
  return position < 0 ? '' : source.slice(position + MARQUEUR_FIN_ETAPE.length);
}

/**
 * Pendant le streaming, après au moins une étape réfléchie, un texte libre sans balise de réflexion dans l'étape
 * en cours EST une réflexion non encore refermée. Hors streaming, rien ne change : le texte enregistré fait foi.
 */
export function avecReflexionImplicite(source: string, segmentee: ReponseSegmentee, actif: boolean): ReponseSegmentee {
  const visible = segmentee.visible.trim();
  if (!actif || visible === '' || !source.includes(MARQUEUR_FIN_ETAPE)) {
    return segmentee;
  }
  const etape = derniereEtape(source);
  const dejaReflechi = segmentee.raisonnements.some((s) => s.convention === 'think' || s.convention === 'process');
  if (!dejaReflechi || BALISES_REFLEXION.some((balise) => etape.includes(balise))) {
    return segmentee;
  }
  const enCours: SegmentRaisonnement = { convention: 'think', texte: visible, complet: false };
  return { ...segmentee, visible: '', raisonnements: [...segmentee.raisonnements, enCours] };
}

/** Première phrase d'un texte, sur une ligne : l'aperçu d'une réflexion repliée. */
export function apercu(texte: string, limite = 180): string {
  const propre = texte.replace(/\s+/g, ' ').trim();
  const fin = propre.search(/[.!?](\s|$)/);
  return fin > 0 && fin < limite ? propre.slice(0, fin + 1) : propre.slice(0, limite);
}

const DUREE = /(?:durée|duration)\s*:\s*([\d]+(?:[.,]\d+)?)\s*s/i;

/** Durée d'exécution écrite par le harnais dans la sortie (`durée : 1.04 s`, `duration: 1.04s`), en secondes. */
export function dureeDepuisSortie(sortie: string): number | null {
  const trouve = DUREE.exec(sortie);
  const valeur = trouve?.[1];
  return valeur === undefined ? null : Number.parseFloat(valeur.replace(',', '.'));
}

export function formaterSecondes(secondes: number): string {
  if (secondes < 0.1) {
    return '< 0,1 s';
  }
  if (secondes < 10) {
    return `${secondes.toFixed(1).replace('.', ',')} s`;
  }
  if (secondes < 120) {
    return `${Math.round(secondes)} s`;
  }
  return `${Math.floor(secondes / 60)} min ${Math.round(secondes % 60)} s`;
}

/** La commande a été passée en fond (contrat 2.3 : `exit_code: none (moved to background, id …)`). */
export function estPasseeEnFond(sortie: string): boolean {
  return /moved to background|passée? en (fond|arrière-plan)/i.test(sortie);
}

export interface DiffEdition {
  readonly ancien: string;
  readonly nouveau: string;
}

const CLES_ANCIEN = ['ancien', 'old_string'];
const CLES_NOUVEAU = ['nouveau', 'new_string'];

function marque(entree: string, cles: readonly string[]): { debut: number; fin: number } | null {
  for (const cle of cles) {
    const debut = entree.indexOf(`${cle} : `);
    if (debut >= 0) {
      return { debut, fin: debut + cle.length + 3 };
    }
  }
  return null;
}

/** Ancien et nouveau texte d'une modification de fichier, lus dans l'annonce de l'appel ; `null` si absents. */
export function diffDepuisEntree(entree: string): DiffEdition | null {
  const ancien = marque(entree, CLES_ANCIEN);
  const nouveau = marque(entree, CLES_NOUVEAU);
  if (ancien === null || nouveau === null || nouveau.debut < ancien.fin) {
    return null;
  }
  const texteAncien = entree.slice(ancien.fin, nouveau.debut).replace(/,\s*$/, '');
  const brut = entree.slice(nouveau.fin);
  return { ancien: texteAncien.trimEnd(), nouveau: (brut.endsWith(')') ? brut.slice(0, -1) : brut).trimEnd() };
}

/** Arguments d'un appel sans le nom de l'outil : `nom(a : 1, b : 2)` → `a : 1, b : 2`. */
export function argumentsDeEntree(entree: string, nom: string): string {
  if (!entree.startsWith(`${nom}(`)) {
    return entree === nom ? '' : entree;
  }
  const reste = entree.slice(nom.length + 1);
  return reste.endsWith(')') ? reste.slice(0, -1) : reste;
}
