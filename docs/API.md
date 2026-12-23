# API : résultats et pilotage du pipeline Spark

Code : `backend/api/` (`main.py`, `routes.py`, `results.py`, `pipeline.py`, `streaming_routes.py`). Tests : `backend/tests/test_api.py`, `backend/tests/test_api_pipeline.py`.

L'API a deux parties : la **lecture des résultats** (ci-dessous) et le **pilotage du pipeline** (section « Pilotage du pipeline »).

## Rôle

L'API expose les données réelles **déjà produites** par le pipeline Spark : le référentiel des barrages et les fichiers écrits par le flux dans `data/results/stream` (étape R1, voir [STREAMING.md](STREAMING.md)).

**Elle ne recalcule rien.**
- Elle lit les fichiers tels qu'ils ont été écrits.
- Elle n'importe ni PySpark ni le pipeline : elle démarre en une seconde et n'ouvre aucune session Spark. Un test le vérifie.

```
 pipeline Spark (python -m tensift.streaming demarrer)          API (uvicorn api.main:app)
   écrit ──► data/results/stream/etat_flux.json        ──lit──►  GET /api/flux/etat
             data/results/stream/vues/<vue>.json        ──lit──►  GET /api/vues, /api/vues/{nom}
             data/results/stream/mesures/batch_N.json   ──lit──►  GET /api/mesures, /api/mesures/micro-batchs
   référentiel tensift/barrages.py                      ──lit──►  GET /api/barrages
```

## Lancement

```powershell
cd backend
python -m tensift.streaming rejouer --vitesse 10        # dépose les jours dans data/landing
python -m tensift.streaming demarrer --disponibles      # produit data/results/stream
uvicorn api.main:app --reload --port 8000               # documentation interactive : http://localhost:8000/docs
```

## Routes

| Route | Contenu de `data` | Source |
|---|---|---|
| `GET /api/barrages` | `[{id, nom, nom_source, capacite_mm3}]` : les 5 barrages suivis | Référentiel `tensift/barrages.py`, celui qu'utilise le pipeline |
| `GET /api/flux/etat` | Le contenu de `etat_flux.json` : dernier micro-batch écrit, jours couverts, lignes par vue | `etat_flux.json` |
| `GET /api/vues` | `[{nom, lignes}]` : les 7 vues disponibles et leur nombre de lignes | `vues/` et `etat_flux.json` |
| `GET /api/vues/{nom}` | `{vue, lignes}` : les lignes d'une vue SQL de la phase 1, sur tout l'historique reçu | `vues/<nom>.json` |
| `GET /api/mesures` | `{lignes}` : les mesures de tous les micro-batchs, dans l'ordre, chacune avec son `micro_batch`. Filtres facultatifs : `barrage`, `depuis`, `jusqua` (AAAA-MM-JJ) | `mesures/batch_*.json` |
| `GET /api/mesures/micro-batchs` | `[{micro_batch, jours, lignes}]` | `mesures/batch_*.json` |
| `GET /api/mesures/micro-batchs/{n}` | `{micro_batch, lignes}` : les mesures d'un micro-batch | `mesures/batch_NNNNNN.json` |

`GET /api/health` et `GET /api/meta`, présentes depuis la phase 0, sont inchangées.

### Enveloppe des réponses

C'est le format déjà attendu par l'application web (`web/src/api/contract.js`) :

```json
{ "data": "…", "meta": { "source": "spark", "kind": "real", "generated_at": "2026-12-22T01:42:58Z", "micro_batch": 2 } }
```

- `generated_at` est la date d'écriture de `etat_flux.json`, donc la date de production des résultats, et non l'heure de la requête.
- Pour `/api/barrages`, `source` vaut `referentiel`.

### Erreurs

| Code | Cas |
|---|---|
| `404` | Vue, micro-batch ou barrage inconnu. Les vues internes (`releves_utilisables`, `statistiques_globales`) ne sont pas exportées, donc pas servies. |
| `422` | Paramètre invalide, par exemple une date mal formée. |
| `503` | Le flux n'a encore rien écrit (le message donne les commandes à lancer), ou une écriture est en cours. |

## Lecture cohérente avec l'écriture du pipeline

Le pipeline remplace chaque fichier de façon atomique, mais pas l'ensemble des fichiers à la fois (voir l'étape 5 de STREAMING.md). L'API lit donc en suivant trois règles :
1. **`etat_flux.json` en premier.** Sans lui, il n'y a aucun résultat : réponse 503.
2. **Si `vues/` est absent**, c'est que le pipeline est en train de le remplacer. L'API réessaie brièvement (5 fois, toutes les 0,1 s), puis répond 503 « écriture en cours ».
3. **Si un fichier disparaît entre sa détection et sa lecture**, la réponse est aussi 503 « écriture en cours ».

Les noms de fichiers (`vues`, `mesures`, `etat_flux.json`, `batch_NNNNNN.json`) sont ceux de `tensift/streaming/writer.py`. L'API ne l'importe pas, pour ne pas charger Spark, mais un test vérifie qu'ils restent identiques.

## Pilotage du pipeline

Le pilotage démarre et arrête les composants **existants** du pipeline. Aucune règle du pipeline n'est déplacée dans l'API.

```
 API ──fil d'exécution──► Replayer + ReplayControl (tensift/streaming/replayer.py, inchangés)
  │                          dépose un fichier par jour dans data/landing ; pause, reprise, vitesse, arrêt
  ├──processus séparé──► python -m tensift.streaming demarrer           job Spark : S2, S3, R1
  └──processus séparé──► python -m tensift.streaming reinitialiser --oui mécanisme existant
```

- **Le job Spark** tourne dans son propre processus. Java n'est donc sollicité qu'après un démarrage. Tant que le pipeline n'est pas lancé, l'API fonctionne sans Java ; un test le vérifie avec Java retiré du `PATH`.
- **Le rejoueur** tourne dans un fil d'exécution de l'API. Ce sont les classes existantes `Replayer` et `ReplayControl`, prévues pour être commandées depuis un autre fil. C'est ce qui permet la pause, la reprise et le changement de vitesse en cours de rejeu, y compris sous Windows.
- **La réinitialisation** appelle la commande existante `reinitialiser --oui` : landing, point de contrôle, état et résultats sont vidés.
- **Les chemins** viennent de `StreamingConfig`. Les modules du pipeline ne sont importés qu'à leur premier usage.
- Le journal du job Spark est écrit dans `data/checkpoints/pipeline_api.log`.

### États et commandes

```
stopped ──start──► running ──pause──► paused
   ▲                 │  ▲               │
   └──────stop───────┘  └────resume─────┘     (stop aussi depuis paused)
```

| Route | Rôle | Refusée (409) si |
|---|---|---|
| `GET /api/streaming/status` | État complet (détails ci-dessous) | — |
| `POST /api/streaming/start` | Lance le job Spark et le rejeu. Le rejeu reprend au premier jour non déposé. | Le pipeline est déjà démarré (`running` ou `paused`) |
| `POST /api/streaming/pause` | Suspend le rejeu : plus aucun jour n'est déposé, et le job Spark attend les fichiers suivants. | Le pipeline n'est pas `running` |
| `POST /api/streaming/resume` | Reprend le rejeu. | Le pipeline n'est pas `paused` |
| `POST /api/streaming/stop` | Arrête le rejeu après le jour en cours, puis le job Spark. | Le pipeline est déjà `stopped` |
| `POST /api/streaming/speed` | Corps `{"vitesse": 2}` ou `{"vitesse": "x2"}`, avec les valeurs 1, 2, 5 ou 10, identiques à `SPEED_PRESETS`. La vitesse s'applique avant le jour suivant et est conservée pour le prochain démarrage. | — (422 si la valeur est invalide) |
| `POST /api/streaming/reset` | Appelle `reinitialiser --oui`. | Le pipeline tourne (`running` ou `paused`) |
| `GET /api/streaming/source` | Les 122 jours à rejouer (date, nombre de relevés), lus dans les fichiers officiels, et les dossiers du pipeline : nombre de fichiers déposés dans le landing, présence du point de contrôle, de l'état et des résultats. | — (503 pendant la lecture des fichiers officiels) |

**Autres erreurs :**
- 503 si le démarrage est impossible : fichiers officiels absents, ou lancement du job Spark impossible ;
- 500 si la commande de réinitialisation échoue.

### Contenu de `GET /api/streaming/status`

| Champ | Sens | Source |
|---|---|---|
| `etat` | `stopped`, `running` ou `paused` | Pilote |
| `vitesse` | 1, 2, 5 ou 10 | Pilote |
| `jours_deposes`, `jours_a_rejouer`, `rejeu_termine` | Avancement du rejeu dans cette session de l'API. `jours_a_rejouer` vaut `null` tant que les fichiers officiels n'ont pas été lus (lecture lancée au démarrage de l'API). | Rejoueur |
| `fichiers_deposes` | Nombre de fichiers présents dans le landing | Landing |
| `dernier_micro_batch`, `micro_batchs`, `dernier_releve`, `jours_traites` | Ce que le job Spark a déjà écrit | `etat_flux.json` (R1) |
| `progression` | `jours_traites ÷ jours_a_rejouer`, ou `null` si ce dernier est inconnu | Calcul de l'API |
| `erreur` | Message si le job Spark s'est arrêté de lui-même (code de sortie et journal à consulter), sinon `null` | Pilote |

### Arrêt propre

1. **Le rejeu s'arrête après le jour en cours.** C'est `ReplayControl.stop()`.
2. **Le job Spark reçoit une interruption**, comme un Ctrl+C. La commande `demarrer` arrête alors sa requête. Sous Windows, le signal envoyé est `CTRL_BREAK_EVENT`, et le processus se termine sans passer par ce traitement.
3. **S'il ne s'arrête pas à temps** (30 s), il est terminé de force.

Dans tous les cas, le point de contrôle et l'écriture idempotente (R1, testée contre les pannes au milieu d'une écriture) garantissent une reprise sans perte ni doublon.

Un job Spark qui s'arrête de lui-même est détecté au prochain appel : l'état passe à `stopped` et `erreur` est renseigné. À l'arrêt de l'API, un pipeline encore en marche est arrêté, pour ne laisser aucun processus Java orphelin.

## Routes au format du contrat du frontend

Code : `backend/api/contract_routes.py`. Tests : `backend/tests/test_api_contract.py`.

Le frontend appelle déjà ces chemins. Ces routes servent les données réelles sous la forme exacte qu'il attend, sans rien recalculer :

| Route | Contenu de `data` | Source |
|---|---|---|
| `GET /api/mesures/calendrier` | `{jours}` : les 122 jours couverts par les fichiers officiels | Fichiers officiels |
| `GET /api/sql/bassin-jour` | `{lignes}` : la vue `bassin_journalier`, dont les colonnes sont celles de `DAILY_SCHEMA` | `vues/bassin_journalier.json` (R1) |
| `GET /api/sql/extrait` | `{libelle, barrages, fichiers, lignes_brutes}` : un **extrait réel** de 6 journées au format large (1–3 août, 7–9 novembre). Les valeurs sont celles lues par l'ingestion, sans correction. | Fichiers officiels |
| `GET /api/pipeline/status` | `{etapes}` : le voyant de chaque étape, d'après l'état réel (fichiers présents, pilote du flux, résultats écrits). MLlib passe à `done` dès qu'un modèle est enregistré ; Décision suit alors Spark SQL. | Pilote et résultats |

`GET /api/mesures` accepte aussi `barrage_id`, qui est le nom du filtre côté frontend.

### Lecture des fichiers officiels en arrière-plan

La source du flux, le calendrier et l'extrait s'appuient sur les relevés des 4 classeurs officiels, lus par l'ingestion de la phase 1 (openpyxl, sans Spark). Cette lecture prend de quelques secondes à environ 30 s, alors que le client web abandonne une requête après 15 s. Elle est donc :
- **lancée en arrière-plan** au démarrage de l'API ;
- **gardée en mémoire** ensuite.

Une route qui en a besoin attend au plus 10 s, puis répond 503 « lecture des fichiers officiels en cours ». L'écran affiche alors son bouton « Réessayer ».

## Modèle MLlib (M3)

Code : `backend/api/model_routes.py`. Tests : `backend/tests/test_api_model.py`. Détails : [MLLIB.md](MLLIB.md#étape-m3--un-composant-exploitable-registre-versionné-service-de-prédiction-api).

| Route | Rôle |
|---|---|
| `GET /api/modele` | Métadonnées de la dernière version enregistrée (sans Spark) |
| `GET /api/modele/versions`, `GET /api/modele/versions/{version}` | Versions enregistrées et leurs métriques (sans Spark) |
| `POST /api/modele/predictions` | Prévision J + h, avec le dernier modèle ou `version`. Corps `{releves?: [{date, barrage_id, taux_pct}], version?}`. Sans `releves`, ce sont les relevés écrits par le flux qui sont utilisés. |

L'API **n'entraîne jamais** de modèle. Spark n'y démarre qu'à la première prédiction.

**Erreurs :**
- 404 : version inconnue ;
- 422 : relevés invalides, ou historique insuffisant (8 jours consécutifs requis) ;
- 503 : aucun modèle enregistré, ou aucun relevé du flux.

## Écrans MLlib et Décision

Code : `backend/api/mllib_routes.py`. Tests : `backend/tests/test_api_mllib.py`. Détails : [MLLIB.md](MLLIB.md#écrans-mllib-et-décision-branchés-sur-le-vrai-modèle).

| Route | Rôle |
|---|---|
| `GET /api/mllib/modele` | État du modèle au format de l'écran MLlib (dernière version du registre, sans Spark) |
| `GET /api/mllib/previsions` | Prévisions J+1 du dernier modèle, sur les derniers relevés du flux |
| `GET /api/decisions` | Taux actuels réels, prévision J+1, seuils officiels inconnus, seuils du scénario (50 % et 30 % par défaut) |

Le premier démarrage du service de prédiction se fait en arrière-plan : 503 « démarrage en cours » au-delà de 10 s. Les prévisions sont gardées en mémoire jusqu'au micro-batch suivant ou à la version suivante du modèle.

## État du branchement du frontend

| Attendu par le frontend | Servi par | État |
|---|---|---|
| `/barrages` | `/api/barrages` | Réel |
| `/mesures` | `/api/mesures` | Réel. Lignes de l'état journalier, qui contiennent les colonnes attendues. |
| `/mesures/calendrier` | `/api/mesures/calendrier` | Réel |
| `/streaming/source`, `/streaming/status` | `/api/streaming/*` | Réel. `jours` liste les 122 jours à rejouer. |
| `/streaming/start`, `pause`, `resume`, `stop`, `speed`, `reset` | `/api/streaming/*` | Réel : le lecteur du module Streaming pilote le pipeline. |
| `/sql/extrait`, `/sql/bassin-jour` | `/api/sql/*` | Réel |
| `/pipeline/status` | `/api/pipeline/status` | Réel |
| `/mllib/modele`, `/mllib/previsions` | `/api/mllib/*` | Réel : dernier modèle enregistré et ses prévisions |
| `/decisions` | `/api/decisions` | Réel : taux du flux et prévision J+1. Le scénario « Et si ? » reste une simulation. |
