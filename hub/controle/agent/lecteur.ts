// Lecture incrémentale des jsonl Claude Code : ne retient que les métadonnées d'usage, jamais le contenu.
import { open, readdir, stat } from 'node:fs/promises'
import { join } from 'node:path'
import { Signale } from 'signale'
import { coutMessage } from './tarifs'

const journal = new Signale({ scope: 'lecteur' })
const MODELE_SYNTHETIQUE = '<synthetic>'
const STOP_MAX = 30
const modelesSansTarif = new Set<string>()

export interface Message {
  id: string
  ts: number
  session: string
  agent: string | null
  projet: string
  modele: string
  entree: number
  sortie: number
  cacheLu: number
  cacheEcrit: number
  cout: number
  stop?: string
}

export interface CadreFichier {
  session: string
  agent: string | null
}

export interface FichierJsonl extends CadreFichier {
  chemin: string
  mtime: number
  principal: boolean
}

export type Objet = Record<string, unknown>

export function enObjet(v: unknown): Objet | null {
  return typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Objet) : null
}

export function nombre(v: unknown): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : 0
}

export function texte(v: unknown): string | null {
  return typeof v === 'string' ? v : null
}

/** Ligne jsonl → objet, ou null si la ligne est cassée ou partielle. */
export function parserLigne(ligne: string): Objet | null {
  if (ligne.trim() === '') return null
  try {
    return enObjet(JSON.parse(ligne))
  } catch {
    return null
  }
}

/** Message assistant avec usage → Message ; null pour tout autre événement. */
export function analyserLigne(ligne: string, cadre: CadreFichier): Message | null {
  const obj = parserLigne(ligne)
  if (obj === null || obj.type !== 'assistant') return null
  const message = enObjet(obj.message)
  const usage = enObjet(message?.usage)
  const id = texte(message?.id)
  const modele = texte(message?.model)
  const ts = Date.parse(texte(obj.timestamp) ?? '')
  if (message === null || usage === null || id === null || modele === null) return null
  if (modele === MODELE_SYNTHETIQUE || Number.isNaN(ts)) return null
  const requestId = texte(obj.requestId) ?? ''
  const cacheEcrit = nombre(usage.cache_creation_input_tokens)
  const entree = nombre(usage.input_tokens)
  const cacheLu = nombre(usage.cache_read_input_tokens)
  const sortie = nombre(usage.output_tokens)
  const creation = enObjet(usage.cache_creation)
  const cout = coutMessage(modele, {
    entree, sortie, cacheLu, cacheEcrit,
    cacheEcrit1h: nombre(creation?.ephemeral_1h_input_tokens),
    rapide: usage.speed === 'fast',
  })
  if (cout === null && !modelesSansTarif.has(modele)) {
    modelesSansTarif.add(modele)
    journal.warn(`modèle sans tarif, coût 0 $ : ${modele}`)
  }
  const stop = texte(message?.stop_reason)
  return {
    id: `${id}:${requestId}`, ts, session: cadre.session, agent: cadre.agent,
    projet: texte(obj.cwd) ?? '', modele, entree, sortie, cacheLu, cacheEcrit, cout: cout ?? 0,
    ...(stop === null ? {} : { stop: stop.slice(0, STOP_MAX) }),
  }
}

export interface LectureIncrementale {
  messages: Message[]
  fin: number
}

/** Lit les lignes complètes ajoutées après `offset`, au plus une fenêtre de `OCTETS_LECTURE_MAX` par appel. */
export async function lireNouveaux(chemin: string, offset: number, cadre: CadreFichier): Promise<LectureIncrementale> {
  try {
    const taille = (await stat(chemin)).size
    if (taille <= offset) return { messages: [], fin: offset }
    const tampon = await fenetreAvecLigne(chemin, offset, taille)
    const dernier = tampon.lastIndexOf(0x0a)
    if (dernier < 0) return { messages: [], fin: offset }
    const messages = extraireMessages(tampon.subarray(0, dernier + 1).toString('utf8'), cadre)
    return { messages, fin: offset + dernier + 1 }
  } catch (err) {
    journal.error(`lecture impossible ${chemin} : ${String(err)}`)
    return { messages: [], fin: offset }
  }
}

/** Octets lus d'un coup au plus : un jsonl de plusieurs centaines de Mo n'est jamais chargé d'un bloc. */
export const OCTETS_LECTURE_MAX = 4_194_304

/** Fenêtre à partir de `offset` contenant un retour à la ligne (doublée si une ligne dépasse), ou la fin du fichier. */
async function fenetreAvecLigne(chemin: string, offset: number, taille: number): Promise<Buffer> {
  let longueur = Math.min(taille - offset, OCTETS_LECTURE_MAX)
  for (;;) {
    const tampon = await lireOctets(chemin, offset, longueur)
    if (tampon.includes(0x0a) || offset + longueur >= taille) return tampon
    longueur = Math.min(taille - offset, longueur * 2)
  }
}

export async function lireOctets(chemin: string, position: number, longueur: number): Promise<Buffer> {
  const fichier = await open(chemin, 'r')
  try {
    const tampon = Buffer.alloc(longueur)
    await fichier.read(tampon, 0, longueur, position)
    return tampon
  } finally {
    await fichier.close()
  }
}

function extraireMessages(bloc: string, cadre: CadreFichier): Message[] {
  const vus = new Map<string, Message>()
  for (const ligne of bloc.split('\n')) {
    const m = analyserLigne(ligne, cadre)
    if (m === null) continue
    const deja = vus.get(m.id)
    if (deja === undefined) vus.set(m.id, m)
    else if (m.stop !== undefined) deja.stop = m.stop
  }
  return [...vus.values()]
}

/** Fin d'un fichier (dernières `octets` octets) sous forme d'objets, lignes partielles ignorées. */
export async function queueDeFichier(chemin: string, octets = 65_536): Promise<Objet[]> {
  try {
    const taille = (await stat(chemin)).size
    const debut = Math.max(0, taille - octets)
    const tampon = await lireOctets(chemin, debut, taille - debut)
    const lignes = tampon.toString('utf8').split('\n')
    const complet = debut === 0 ? lignes : lignes.slice(1)
    return complet.slice(0, -1).map(parserLigne).filter((o): o is Objet => o !== null)
  } catch (err) {
    journal.error(`queue illisible ${chemin} : ${String(err)}`)
    return []
  }
}

/** Liste tous les jsonl : <projet>/<session>.jsonl et <projet>/<session>/subagents/agent-*.jsonl. */
export async function listerJsonl(dossierProjets: string): Promise<FichierJsonl[]> {
  const fichiers: FichierJsonl[] = []
  for (const projet of await lireDossier(dossierProjets)) {
    const dossier = join(dossierProjets, projet)
    for (const entree of await lireDossier(dossier)) {
      if (entree.endsWith('.jsonl')) {
        const session = entree.slice(0, -'.jsonl'.length)
        const f = await fichierAvecDate(join(dossier, entree), { session, agent: null, principal: true })
        if (f !== null) fichiers.push(f)
      } else {
        fichiers.push(...(await sousAgents(join(dossier, entree, 'subagents'), entree)))
      }
    }
  }
  return fichiers
}

async function sousAgents(dossier: string, session: string): Promise<FichierJsonl[]> {
  const sortie: FichierJsonl[] = []
  for (const nom of await lireDossier(dossier)) {
    if (!nom.endsWith('.jsonl')) continue
    const agent = nom.slice(0, -'.jsonl'.length)
    const f = await fichierAvecDate(join(dossier, nom), { session, agent, principal: false })
    if (f !== null) sortie.push(f)
  }
  return sortie
}

async function fichierAvecDate(
  chemin: string,
  base: { session: string; agent: string | null; principal: boolean },
): Promise<FichierJsonl | null> {
  try {
    return { chemin, mtime: (await stat(chemin)).mtimeMs, ...base }
  } catch (err) {
    journal.warn(`fichier disparu ${chemin} : ${String(err)}`)
    return null
  }
}

async function lireDossier(dossier: string): Promise<string[]> {
  try {
    return await readdir(dossier)
  } catch {
    return []
  }
}
