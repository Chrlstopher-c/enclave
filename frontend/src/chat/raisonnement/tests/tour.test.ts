/*
 * Tests purs de la lecture d'un tour d'agent (5.1).
 * Lancement : `bun run frontend/src/chat/raisonnement/tests/tour.test.ts` — lève s'il reste un échec.
 */

import { segmenterReponse } from '../extraction';
import {
  apercu,
  argumentsDeEntree,
  avecReflexionImplicite,
  diffDepuisEntree,
  dureeDepuisSortie,
  estPasseeEnFond,
} from '../tour';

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

const ETAPE_1 = 'Je regarde le dossier.\n</think>\n\n<tool_call>{}</tool_call><etape-fin/>' +
  '<outil><entree>lister_fichiers</entree><sortie>vide</sortie></outil>\n\n';

/* ---- réflexion implicite : en direct, le texte d'une étape suivante sans balise est une réflexion ---- */
{
  const source = `${ETAPE_1}Dossier vide, je crée`;
  const brute = segmenterReponse(source);
  verifier('sans correction, le texte passe pour la réponse', brute.visible.trim(), 'Dossier vide, je crée');
  const corrigee = avecReflexionImplicite(source, brute, true);
  verifier('en direct — visible vidé', corrigee.visible, '');
  const derniere = corrigee.raisonnements[corrigee.raisonnements.length - 1];
  verifier('en direct — réflexion non refermée', [derniere?.convention, derniere?.complet], ['think', false]);
  verifier('hors direct — inchangé', avecReflexionImplicite(source, brute, false), brute);
}

/* ---- après `</think>`, la réponse finale reste la réponse ---- */
{
  const source = `${ETAPE_1}Fini.\n</think>\n\nVoici le résultat.`;
  const corrigee = avecReflexionImplicite(source, segmenterReponse(source), true);
  verifier('réponse finale visible', corrigee.visible.trim(), 'Voici le résultat.');
}

/* ---- durée, fond, aperçu, arguments ---- */
verifier('durée française', dureeDepuisSortie('Code de retour : 0 (succès, durée : 1.04 s)'), 1.04);
verifier('durée anglaise', dureeDepuisSortie('exit_code: 0 (ok)\nduration: 12s'), 12);
verifier('sans durée', dureeDepuisSortie('rien'), null);
verifier('en fond', estPasseeEnFond('exit_code: none (moved to background, id c1)'), true);
verifier('aperçu = première phrase', apercu('Bon. Ensuite autre chose.'), 'Bon.');
verifier('arguments sans le nom', argumentsDeEntree('lire_fichier(chemin : a.py)', 'lire_fichier'), 'chemin : a.py');
verifier('outil sans argument', argumentsDeEntree('lister_fichiers', 'lister_fichiers'), '');

/* ---- diff d'une modification ---- */
{
  const diff = diffDepuisEntree('modifier_fichier(chemin : a.py, ancien : x = 1\ny = 2, nouveau : x = 3)');
  verifier('diff — ancien', diff?.ancien, 'x = 1\ny = 2');
  verifier('diff — nouveau', diff?.nouveau, 'x = 3');
  verifier('pas de diff hors modification', diffDepuisEntree('lire_fichier(chemin : a.py)'), null);
}

if (echecs > 0) {
  throw new Error(`${echecs} test(s) en échec.`);
}
console.log('Tous les tests du tour passent.');
