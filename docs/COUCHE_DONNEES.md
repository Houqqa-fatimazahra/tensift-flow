# Couche d'accès aux données

Tous les modules de l'application (Streaming, Spark SQL, MLlib, Décision, Console) lisent leurs données par le même chemin.

**État actuel.** L'application est branchée sur le backend Spark, en mode `hybrid` (`web/.env.development` et `web/.env.production`) :
- les endpoints marqués `spark: true` dans `src/api/endpoints.js` viennent de l'API réelle. Ce sont le référentiel, les mesures, le calendrier, la source et l'état du flux avec ses commandes, l'extrait et les agrégats Spark SQL, et l'état du pipeline ;
- depuis la phase MLlib, **tous** les endpoints le sont, MLlib et Décision compris. Le faux backend ne sert plus qu'en mode `mock`.

Voir « Branchement sur les vraies données » plus bas.

## Le chemin d'une donnée

```
Composant (module)
   │  useDecisionInput(), useMeasures()…          src/hooks/data.js
   ▼
Service                                            src/services/index.js
   │  decisionService.input()
   ▼
Client : request("decisions")                      src/api/client.js
   │  ├─ endpoint simulé → faux backend           src/mocks/router.js + fixtures/
   │  └─ endpoint Spark  → GET/POST /api/…        backend Spark (FastAPI)
   │  vérifie l'enveloppe { data, meta }           src/api/contract.js
   ▼
Adaptateur : toDecisionInput()                     src/adapters/index.js
   │  snake_case du backend → format du module
   ▼
Composant : données prêtes + nature (réel / prédiction / illustratif)
```

| Dossier | Rôle |
| --- | --- |
| `src/api/` | Configuration (`config.js`), catalogue des endpoints (`endpoints.js`), **contrat** des réponses (`contract.js`), client unique (`client.js`) |
| `src/mocks/` | Faux backend : une réponse conforme au contrat pour chaque endpoint, toujours marquée `illustrative` |
| `src/adapters/` | Conversion réponse API → format attendu par chaque module (seul endroit qui connaît les deux formats) |
| `src/services/` | Une fonction par besoin : `mesuresService.list()`, `mllibService.model()`… |
| `src/hooks/` | `useResource` (chargement, erreur, annulation, rafraîchissement) et un hook par donnée |

## Endpoints

Sous `/api`, réponse `{ data, meta }`. Format exact : `src/api/contract.js`. Les commandes du flux sont en POST et renvoient l'état du flux.

| Clé | Chemin | Contenu |
| --- | --- | --- |
| `barrages` | `/barrages` | Référentiel des barrages |
| `mesures` | `/mesures?barrage_id=` | Table propre (schéma `CLEAN_SCHEMA`) |
| `calendrier` | `/mesures/calendrier` | Jours couverts par le jeu de données |
| `streamingSource` | `/streaming/source` | Journées à rejouer |
| `streamingStatus` | `/streaming/status` | État du flux Structured Streaming |
| `streamingStart`, `streamingPause`, `streamingResume`, `streamingStop`, `streamingReset` | `POST /streaming/start`, `/pause`, `/resume`, `/stop`, `/reset` | Commandes du flux (réponse : état du flux) |
| `streamingSpeed` | `POST /streaming/speed`, corps `{ vitesse }` | Vitesse du rejeu (1, 2, 5 ou 10) |
| `sqlExtract` | `/sql/extrait` | Extrait brut et référentiel (visualisation) |
| `sqlDaily` | `/sql/bassin-jour` | Agrégats par jour (schéma `DAILY_SCHEMA`) |
| `mlModel` | `/mllib/modele` | Modèle, métriques, référence naïve |
| `mlPredictions` | `/mllib/previsions` | Prévisions (schéma `PREDICTION_SCHEMA`) |
| `decisions` | `/decisions` | Taux actuels et prévus, seuils, nature des données |
| `pipelineStatus` | `/pipeline/status` | État des 6 étapes du pipeline |

`meta.kind` (`real`, `prediction` ou `illustrative`) pilote les badges de l'interface : les données réelles n'affichent donc pas le badge « Illustratif ».

## Branchement sur les vraies données

| Écran | Données | Comportement |
|---|---|---|
| **Streaming** (Récit) | Source du flux : les 122 jours officiels. État du flux, rafraîchi chaque seconde. | Le lecteur pilote le vrai pipeline : Lecture, Pause, Reprendre, Stop, vitesse x1 à x10. « Rejouer depuis le début » arrête le flux si besoin, réinitialise, puis relance. La vue du flux réel (`model/liveView.js`) produit les mêmes champs que la simulation, donc les composants sont inchangés. |
| **Spark SQL** (Récit) | Extrait réel des fichiers officiels (6 journées). Vue `bassin_journalier` de Spark, suivie toutes les 5 s. | Les étapes de mise en forme (dates, unpivot) sont montrées sur l'extrait réel. L'étape « Agrégations » affiche les lignes **calculées par Spark** pour ces journées, et non un calcul du navigateur (`withSparkDaily`). Tant que le flux n'a rien écrit, elle reste vide et le pied de page l'indique. |
| **Console** | Bandeau d'état du flux, rail du pipeline, tuiles des barrages : réels. | Les tuiles affichent le taux du jour et la tendance prévue par le modèle (J+1). |
| **MLlib** | Dernière version du modèle, ses métriques de test, ses prévisions | Textes alignés sur le modèle réel (features de M1, taux, découpage 75 %, code du backend). |
| **Décision** | Taux du flux, prévision J+1, seuils du scénario (50 % et 30 %) | Le panneau « Et si ? » garde son badge « Illustratif » : c'est une simulation. |

Les badges suivent `meta.kind` : aucun composant n'a été modifié pour les retirer.

En mode `mock` (`VITE_DATA_SOURCE=mock` dans `web/.env.local`), toute l'application fonctionne sans backend, sur les données de démonstration : le module Streaming revient alors à sa simulation.

**Tests :**
- `npm test` couvre la configuration, le chemin HTTP du client (GET, POST, erreurs, contrat), les adaptateurs, la vue du flux réel et l'agrégation Spark (`tests/realData.test.mjs`).
- `TENSIFT_API_URL=http://localhost:8000 npm run test:api` déroule le scénario de bout en bout contre l'API réelle. **Attention :** il réinitialise le pipeline.

## Remplacer les données fictives par Spark (méthode)

Le remplacement se fait **endpoint par endpoint**, sans toucher aux modules.

1. **Côté backend**, implémenter un endpoint qui renvoie exactement le format décrit dans `src/api/contract.js`, avec `meta.source = "spark"` et `meta.kind = "real"` (ou `"prediction"` pour les sorties du modèle). Exemple pour `/api/mesures` : lire la table `releves_propres` produite par Spark et renvoyer ses lignes.

2. **Côté application**, ajouter `spark: true` à l'endpoint dans `src/api/endpoints.js`. En mode `hybrid`, l'application l'envoie alors au backend. Pour essayer une autre sélection sans changer le code, définir `VITE_API_ENDPOINTS=barrages,mesures` dans `web/.env.local`, puis redémarrer `npm run dev`.

3. **Vérifier** : le client refuse toute réponse hors contrat (message « Réponse hors contrat sur … » dans l'écran concerné). Les tests `npm test` montrent les formats attendus.

4. **Recommencer** pour les endpoints suivants. Ordre conseillé, celui du pipeline : `barrages` → `mesures` + `calendrier` → `streamingStatus` → `sqlDaily` → `mlModel` + `mlPredictions` → `decisions` → `pipelineStatus`.

5. **Quand tout est servi par Spark** : `VITE_DATA_SOURCE=api`, puis supprimer `src/mocks/` et la ligne qui l'importe dans `src/api/client.js`.

Si le backend utilise d'autres noms de champs, il suffit de modifier l'adaptateur concerné dans `src/adapters/index.js`.

## Ce qui ne change pas

Les composants, les hooks de modules et la logique pédagogique (simulation du flux, transformations Spark SQL affichées, règles de décision) restent identiques : ils reçoivent les mêmes formats, qu'ils viennent du faux backend ou de Spark.

## Robustesse du client HTTP

- Délai maximal par requête : `VITE_API_TIMEOUT_MS` (15 000 ms par défaut). Au-delà, le module affiche « Délai dépassé ».
- Réponse non JSON (page d'erreur d'un proxy) : « Réponse illisible (JSON attendu) ».
- Actualisation périodique suspendue quand l'onglet est caché, puis relancée à son retour.
- Faux backend chargé seulement s'il est utilisé (jamais en mode `api`).

## Validation des réponses

Chaque réponse est vérifiée en deux temps par `src/api/client.js` :

1. l'enveloppe `{ data, meta }` (`api/contract.js`) ;
2. le contenu de `data` selon le schéma de l'endpoint (`api/schemas.js`).

Les schémas sont générés à partir des contrats des modules (`CLEAN_SCHEMA`, `DAILY_SCHEMA`, `PREDICTION_SCHEMA`, étapes du pipeline). Une seule définition sert donc à l'affichage, au faux backend et au contrôle du vrai backend.

Une réponse hors contrat est refusée avec le chemin exact de l'écart (ex. `data.lignes[3].taux_pct doit être un nombre`). Le module concerné affiche alors son état d'erreur.

## États d'affichage (tous les modules)

Les modules connectés passent par `components/ResourceState.jsx` :

| État | Affichage |
|---|---|
| Chargement | « Chargement des données… » |
| Erreur | « Les données n'ont pas pu être chargées » + message + bouton Réessayer (recharge seulement ce qui a échoué) |
| Vide | « Aucune donnée disponible » + message propre au module |
| Actualisation échouée | Les dernières données restent affichées, avec « Données non actualisées » au-dessus |

## Liste de contrôle avant de brancher un endpoint Spark

1. Le backend renvoie l'enveloppe `{ data, meta }`, avec `meta.source = "spark"` et `meta.kind = "real"` ou `"prediction"`.
2. Les noms de colonnes et les types sont ceux de `api/schemas.js` (snake_case, dates ISO `AAAA-MM-JJ`, nombres en `DOUBLE`).
3. Marquer l'endpoint `spark: true` dans `src/api/endpoints.js`, puis lancer `npm test` et ouvrir le chapitre concerné.
4. Vérifier que le badge du module passe de « Illustratif » à « Réel » / « Prédiction ».
5. Vérifier que les identifiants et capacités des barrages restent identiques entre `/barrages`, `/mesures`, `/sql/extrait` et `/decisions` (test « un même barrage… » dans `tests/integration.test.mjs`).
6. Quand tous les endpoints sont branchés, passer en `VITE_DATA_SOURCE=api`.
