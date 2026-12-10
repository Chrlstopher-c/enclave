# Polices — binaires versionnés ici

Deux fichiers woff2 variables, référencés par `../fonts.css` et **présents dans le dépôt** : une police absente ne
casse rien de visible au build et l'application retomberait silencieusement sur la pile système.

| Fichier | Graisses |
|---|---|
| `Geist-Variable.woff2` | 100 à 900 |
| `GeistMono-Variable.woff2` | 100 à 900 |

Provenance : paquet npm `geist@1.9.2` (Vercel), `dist/fonts/`, redistribués tels quels. Licence SIL OFL 1.1
(`Geist-LICENSE.txt`) : l'auto-hébergement est autorisé. Remplace IBM Plex depuis la refonte du 2026-11-13.
