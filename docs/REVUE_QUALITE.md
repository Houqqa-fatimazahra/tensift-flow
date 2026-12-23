# Revue de production

Revue complète de l'interface, **sans nouvelle fonctionnalité**, faite avant le branchement du backend : les chiffres ci-dessous datent de cette revue. Chaque changement est accompagné de sa raison.

## Méthode de vérification

| Contrôle | Outil | Résultat |
|---|---|---|
| Tests unitaires et d'intégration | `npm test` (node:test) | 50 / 50 |
| Accessibilité | axe-core 4 sur `/`, `/console`, `/design` (build de production) | 0 règle en échec (4 avant) |
| Responsive | débordement horizontal mesuré à 320, 390, 768 et 1280 px | aucun |
| Couleurs | recherche de couleurs écrites en dur dans les CSS | aucune hors `tokens.css` |
| Code mort | recherche des exports inutilisés | 1 retiré ; 2 hooks gardés (endpoints du contrat) |

## Duplications supprimées

| Avant | Après | Pourquoi |
|---|---|---|
| 5 jeux de formateurs de nombres et de dates ; « Non précisé » écrit en 7 endroits | `src/lib/format.js` | Une seule règle d'affichage. Le même taux s'affichait « 62.4 % » (Console, point anglais), « 62,4 % » (Décision) et « 62,40 » selon l'écran. |
| Libellés de l'état du flux dans la Console (« Actif ») et la 3D (« En cours ») | `STREAM_STATE_LABELS` (`app/pipeline.js`), aussi utilisé par le schéma de l'API | Un même état portait deux noms. Le contrat et l'affichage ne peuvent plus diverger. |
| 7 listes « libellé / valeur » redéfinies dans 7 fichiers CSS | `ui/data/StatList.jsx` : 3 mises en page (rows, grid, tiles) | Mêmes tailles et espacements partout ; ~120 lignes de CSS en moins. |
| 6 fonds « en creux » codés en dur, avec 3 opacités différentes | jetons `--color-surface-inset`, `--color-surface-sunken`, `--color-row-alt`, `--color-data-wash` | Cohérence visuelle, et un seul endroit à modifier. |

## Cohérence des données

- L'extrait SQL fictif ne contenait que 3 barrages, alors que le référentiel et les décisions en contiennent 5, comme le vrai jeu de données. Deux barrages n'avaient donc aucune mesure. L'extrait contient maintenant les 5.
- Les tests calculent leurs comptes à partir du nombre de barrages, au lieu de chiffres figés.
- Un nouveau test vérifie que tous les endpoints décrivent le même ensemble de barrages : avec Spark, un écart serait détecté tout de suite.

## Accessibilité

- Un seul titre de niveau 1 par page : Console et Design n'en avaient pas. C'est la première chose qu'un lecteur d'écran annonce.
- Les niveaux de titre se suivent dans le chapitre d'ouverture (h1, puis h2).
- Les tuiles de la Console n'utilisent plus un `<article>` avec le rôle « bouton », une combinaison invalide. Elles restent utilisables au clavier (Entrée, Espace).
- La copie d'un bloc de code est annoncée aux lecteurs d'écran.

## Performances

- La Console et le catalogue Design sont chargés à leur première ouverture : le premier chargement passe de 273 à 259 ko (84 ko compressés).
- L'actualisation périodique (état du backend, du flux, du pipeline) s'arrête quand l'onglet est caché et reprend à son retour : un onglet oublié pendant la soutenance ne sollicite pas Spark.
- L'horloge de la simulation Streaming est suspendue quand son chapitre n'est pas à l'écran. Il n'y a plus de rendus inutiles pendant la lecture des autres chapitres.
- Le faux backend est chargé seulement s'il sert. En mode `api`, il n'est jamais téléchargé (gain modeste : 4 ko).
- Le minuteur du bouton « Copier » est annulé si le bloc disparaît.

## Robustesse face aux vraies données Spark

- **Délai maximal** (`VITE_API_TIMEOUT_MS`, 15 s par défaut) : un job Spark bloqué affiche une erreur au lieu d'un chargement sans fin.
- **Réponse illisible** : une page HTML renvoyée par un proxy en panne donne un message clair (« JSON attendu »), pas une erreur de syntaxe.
- **Limites d'erreur** : une erreur d'affichage dans un module n'affiche plus une page blanche. Seul ce module montre l'erreur, avec un bouton « Réessayer ». Changer de page réessaie automatiquement.
- Rappel des protections déjà en place : validation de l'enveloppe et du contenu de chaque réponse (`api/schemas.js`), et états de chargement, d'erreur et de données vides uniformes.

## Points examinés, laissés tels quels

- **Rail du pipeline à 320 px** : seuls les points restent visibles (sauf l'étape active), et la liste défile horizontalement. Les cibles font 24 px, le minimum WCAG 2.2.
- **Polices** : chargées depuis Google lors de cette revue ; auto-hébergées depuis (`@fontsource`) pour la démo hors ligne (voir docs/DEMO_HORS_LIGNE.md).
- **`useBasinDaily`** : non utilisé lors de cette revue ; il alimente depuis l'étape « Agrégations » du module Spark SQL. `useCalendar`, resté inutilisé, a été retiré à la revue finale (le calendrier est chargé avec l'entrée du module MLlib).
