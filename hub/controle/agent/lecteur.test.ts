import { afterAll, beforeAll, expect, test } from 'bun:test'
import { mkdtemp, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { lireNouveaux, OCTETS_LECTURE_MAX } from './lecteur'

let dossier = ''

beforeAll(async () => {
  dossier = await mkdtemp(join(tmpdir(), 'lecteur-test-'))
})

afterAll(async () => {
  await rm(dossier, { recursive: true, force: true })
})

function messageLigne(i: number, remplissage: number): string {
  const obj = {
    type: 'assistant',
    timestamp: new Date(Date.UTC(2026, 11, 3, 12, 0, i)).toISOString(),
    requestId: `req-${i}`,
    message: {
      id: `msg-${i}`,
      model: 'claude-sonnet-4-5',
      stop_reason: 'end_turn',
      usage: { input_tokens: 10, output_tokens: 5 },
      content: [{ type: 'text', text: 'x'.repeat(remplissage) }],
    },
  }
  return JSON.stringify(obj)
}

test('une lecture ne dépasse jamais la fenêtre et reprend là où elle s’est arrêtée', async () => {
  const chemin = join(dossier, 'gros.jsonl')
  const lignes = Array.from({ length: 12 }, (_, i) => messageLigne(i, 1_200_000))
  await writeFile(chemin, `${lignes.join('\n')}\n`)
  const taille = Bun.file(chemin).size
  const cadre = { session: 's', agent: null }

  let offset = 0
  let appels = 0
  const ids: string[] = []
  while (offset < taille) {
    const lu = await lireNouveaux(chemin, offset, cadre)
    expect(lu.fin - offset).toBeLessThanOrEqual(OCTETS_LECTURE_MAX)
    expect(lu.fin).toBeGreaterThan(offset)
    ids.push(...lu.messages.map((m) => m.id))
    offset = lu.fin
    appels++
  }
  expect(appels).toBeGreaterThan(1)
  expect(ids).toEqual(lignes.map((_, i) => `msg-${i}:req-${i}`))
})

test('une ligne plus longue que la fenêtre reste lisible en entier', async () => {
  const chemin = join(dossier, 'ligne-enorme.jsonl')
  const enorme = messageLigne(0, OCTETS_LECTURE_MAX + 500_000)
  await writeFile(chemin, `${enorme}\n${messageLigne(1, 10)}\n`)
  const lu = await lireNouveaux(chemin, 0, { session: 's', agent: null })
  expect(lu.messages.map((m) => m.id)).toEqual(['msg-0:req-0', 'msg-1:req-1'])
  expect(lu.fin).toBe(Bun.file(chemin).size)
})
