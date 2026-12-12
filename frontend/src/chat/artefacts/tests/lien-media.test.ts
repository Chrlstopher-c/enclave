/*
 * Tests purs de la détection d'un lien web (`show_file` avec `url`) et de la nature d'affichage d'un fichier.
 *
 * Lancement : `bun run frontend/src/chat/artefacts/tests/lien-media.test.ts`
 * Harnais recopié localement, comme dans `versions.test.ts` (même raison).
 */

import type { AppelOutil } from '../../raisonnement/appel-outil';
import { lienDepuisAppel } from '../detection';
import { typeDeMedia } from '../langage';

let echecs = 0;

function verifier(nom: string, obtenu: unknown, attendu: unknown): void {
  const gauche = JSON.stringify(obtenu);
  const droite = JSON.stringify(attendu);
  if (gauche === droite) {
    console.log(`ok    ${nom}`);
    return;
  }
  echecs += 1;
  console.error(`ÉCHEC ${nom}\n  obtenu  : ${gauche}\n  attendu : ${droite}`);
}

function appel(sortie: string, termine = true): AppelOutil {
  return { entree: 'show_file(url : https://exemple.org)', sortie, echec: false, termine };
}

verifier('lien https — carte', lienDepuisAppel(appel('{"url":"https://exemple.org/a","lien":true}')), {
  url: 'https://exemple.org/a',
});
verifier('lien javascript — refusé', lienDepuisAppel(appel('{"url":"javascript:alert(1)","lien":true}')), null);
verifier('lien sans marque lien — refusé', lienDepuisAppel(appel('{"url":"https://exemple.org"}')), null);
verifier('lien encore en cours — rien', lienDepuisAppel(appel('{"url":"https://exemple.org","lien":true}', false)), null);
verifier('fichier — pas un lien', lienDepuisAppel(appel('{"fichier_id":"x","nom_affiche":"a.png","type_mime":"image/png","taille_octets":1,"origine":"modele"}')), null);

verifier('mime vidéo', typeDeMedia('video/mp4'), 'video');
verifier('mime audio', typeDeMedia('audio/mpeg'), 'audio');
verifier('mime pdf', typeDeMedia('application/pdf'), 'pdf');
verifier('mime image', typeDeMedia('image/png'), 'image');
verifier('svg — pas un média', typeDeMedia('image/svg+xml'), null);
verifier('texte — pas un média', typeDeMedia('text/html'), null);

if (echecs > 0) {
  console.error(`${echecs} échec(s)`);
  process.exit(1);
}
