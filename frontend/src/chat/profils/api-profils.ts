/*
 * Profils de conversation — routes du backend (`backend/chat/routes_profils.py`) :
 *   GET    /chat/profils                        -> Profil[]
 *   POST   /chat/profils                        <- EditionProfil -> Profil
 *   PATCH  /chat/profils/{id}                   <- EditionProfil -> Profil   (remplacement complet)
 *   DELETE /chat/profils/{id}                   -> { supprime: true }        (409 sur le dernier)
 *   GET    /chat/conversations/{id}/profil      -> { profil_id: string | null }
 *   PATCH  /chat/conversations/{id}/profil      <- { profil_id: string | null }
 *
 * Style, outils et réglages du modèle sont un lien vivant ; mode projet et Haiku sont des valeurs de départ.
 */

import { deleteJson, getJson, patchJson, postJson } from '../api/client';
import type { ParametresEchantillonnage } from '../api/contrats';

export interface EditionProfil {
  readonly nom: string;
  readonly style: string;
  /** `null` = tous les outils, `[]` = aucun. */
  readonly outils: readonly string[] | null;
  readonly parametres: ParametresEchantillonnage;
  readonly mode_projet: boolean;
  readonly hybride: boolean;
}

export interface Profil extends EditionProfil {
  readonly id: string;
}

interface Liaison {
  readonly profil_id: string | null;
}

const RACINE = '/chat/profils';

export function listerProfils(signal?: AbortSignal): Promise<Profil[]> {
  return getJson<Profil[]>(RACINE, signal);
}

export function creerProfil(edition: EditionProfil): Promise<Profil> {
  return postJson<Profil>(RACINE, edition);
}

export function modifierProfil(id: string, edition: EditionProfil): Promise<Profil> {
  return patchJson<Profil>(`${RACINE}/${encodeURIComponent(id)}`, edition);
}

export async function supprimerProfil(id: string): Promise<void> {
  await deleteJson<{ supprime: boolean }>(`${RACINE}/${encodeURIComponent(id)}`);
}

export async function lireProfilConversation(conversationId: string, signal?: AbortSignal): Promise<string | null> {
  return (await getJson<Liaison>(`/chat/conversations/${conversationId}/profil`, signal)).profil_id;
}

export async function choisirProfilConversation(
  conversationId: string,
  profilId: string | null,
): Promise<string | null> {
  return (await patchJson<Liaison>(`/chat/conversations/${conversationId}/profil`, { profil_id: profilId })).profil_id;
}
