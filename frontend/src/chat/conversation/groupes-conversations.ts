/*
 * Rangement de la colonne des conversations (direction Vercel, 2026-11-13) : d'abord les projets, chacun avec ses
 * sessions, puis les conversations libres groupées par période. Fonctions pures, testables sans rendu.
 */

import type { ResumeConversation } from '../api/contrats';

export interface GroupeProjet {
  readonly projet: string;
  readonly conversations: readonly ResumeConversation[];
}

export interface GroupePeriode {
  readonly libelle: string;
  readonly conversations: readonly ResumeConversation[];
}

export interface Rangement {
  readonly projets: readonly GroupeProjet[];
  readonly periodes: readonly GroupePeriode[];
}

const JOUR_MS = 86_400_000;

function periode(horodatage: string, maintenant: number): string {
  const date = new Date(horodatage);
  const minuit = new Date(maintenant);
  minuit.setHours(0, 0, 0, 0);
  const ecart = minuit.getTime() - date.getTime();
  if (ecart <= 0) {
    return "Aujourd'hui";
  }
  if (ecart <= JOUR_MS) {
    return 'Hier';
  }
  return ecart <= 7 * JOUR_MS ? 'Cette semaine' : 'Plus ancien';
}

/** Filtre sur le titre et le projet, insensible à la casse et aux accents. */
export function filtrer(conversations: readonly ResumeConversation[], requete: string): ResumeConversation[] {
  const normaliser = (s: string): string => s.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
  const cible = normaliser(requete.trim());
  if (cible === '') {
    return [...conversations];
  }
  return conversations.filter((c) => normaliser(`${c.titre} ${c.projet ?? ''}`).includes(cible));
}

/** Projets dans l'ordre de leur session la plus récente ; conversations libres par période. */
export function ranger(conversations: readonly ResumeConversation[], maintenant: number = Date.now()): Rangement {
  const parProjet = new Map<string, ResumeConversation[]>();
  const libres = new Map<string, ResumeConversation[]>();
  for (const conversation of conversations) {
    if (conversation.projet) {
      parProjet.set(conversation.projet, [...(parProjet.get(conversation.projet) ?? []), conversation]);
    } else {
      const cle = periode(conversation.maj_le, maintenant);
      libres.set(cle, [...(libres.get(cle) ?? []), conversation]);
    }
  }
  const ordre = ["Aujourd'hui", 'Hier', 'Cette semaine', 'Plus ancien'];
  return {
    projets: [...parProjet.entries()].map(([projet, liste]) => ({ projet, conversations: liste })),
    periodes: ordre.filter((l) => libres.has(l)).map((libelle) => ({ libelle, conversations: libres.get(libelle) ?? [] })),
  };
}

const DEGRADES: readonly (readonly [string, string])[] = [
  ['#7928ca', '#ff0080'], ['#0070f3', '#00dfd8'], ['#f5a623', '#f81ce5'], ['#16a34a', '#84cc16'],
  ['#ef4444', '#f97316'], ['#6366f1', '#0ea5e9'], ['#d946ef', '#8b5cf6'], ['#14b8a6', '#3b82f6'],
];

/** Dégradé stable d'un projet, tiré de son nom : le même projet garde sa couleur d'une session à l'autre. */
export function degradeProjet(projet: string): string {
  let h = 0;
  for (const caractere of projet) {
    h = (h * 31 + caractere.charCodeAt(0)) >>> 0;
  }
  const [a, b] = DEGRADES[h % DEGRADES.length] ?? ['#888', '#555'];
  return `linear-gradient(135deg, ${a}, ${b})`;
}
