# Tensift Flow

Prévision des réserves des barrages du bassin du Tensift par Spark Structured Streaming
et Spark MLlib : aide à la décision pour la gestion de l'eau et l'anticipation des pénuries.

Mini-projet du module **Processus décisionnel Big Data** (5IA, EMSI).

Source des données : [Situation journalière des barrages dans le bassin du Tensift](https://data.gov.ma/data/fr/dataset/situation-journaliere-des-barrages-dans-le-bassin-du-tensift)
(Agence du bassin hydraulique de Tensift, licence ODbL).

---


## Démonstration en une commande (hors ligne)

```powershell
lancer.cmd installer    # une fois, avec Internet (Linux, macOS : ./lancer.sh installer)
lancer.cmd preparer     # table propre, modèle MLlib, application compilée
lancer.cmd verifier     # liste de contrôle, sans réseau
lancer.cmd              # la démo : API et application sur http://127.0.0.1:8000, sans réseau ; Ctrl+C pour arrêter
```

Procédure complète, prérequis et liste de contrôle : [docs/DEMO_HORS_LIGNE.md](docs/DEMO_HORS_LIGNE.md).

## Structure du dépôt

```
tensift-flow/
├── lancer.py                Démo en une commande : installer, preparer, verifier, demarrer (+ lancer.cmd, lancer.sh)
├── backend/                 Code Python : Spark + API
│   ├── tensift/             Package partagé (configuration, session Spark, référentiel)
│   ├── api/                 API FastAPI consommée par l'application web
│   └── requirements.txt
├── web/                     Application web (React + Vite)
│   └── src/
│       ├── app/             Point d'entrée, routes, coquille, état du rail
│       ├── features/        Modules : story, console, streaming, spark-sql, mllib, decision, 3d
│       ├── ui/              Design system (composants de base)
│       ├── api/             Client, endpoints, contrat des réponses, configuration
│       ├── services/        Accès aux données, une fonction par besoin
│       ├── adapters/        Réponse API → format des modules
│       ├── hooks/           Hooks de données (useMeasures, useDecisionInput…)
│       ├── mocks/           Faux backend (données « Illustratif »)
│       ├── components/      Composants communs de l'application
│       ├── lib/             Utilitaires
│       └── styles/          Jetons du design system, base
├── data/                    Données locales (non versionnées)
│   ├── raw/                 Fichiers Excel téléchargés depuis data.gov.ma
│   ├── landing/             Dossier d'arrivée lu par Structured Streaming
│   ├── processed/           Table propre, features M1 (Parquet), registre des modèles MLlib
│   ├── results/             Exports JSON : vues Spark SQL (sql/) et résultats du flux (stream/)
│   └── checkpoints/         Points de contrôle et état du streaming
├── notebooks/               Notebook commenté (livrable)
└── livrables/               Rapport (PDF, sources LaTeX) et présentation de soutenance (PowerPoint)
```

## Prérequis

| Outil   | Version conseillée | Usage                              |
| ------- | ------------------ | ---------------------------------- |
| Python  | 3.10 à 3.12 (Windows : 3.10 ou 3.11) | Spark (PySpark) et API |
| winutils.exe, hadoop.dll | Windows seulement, dans `outils\hadoop\bin` | Écriture des fichiers par Spark (voir docs/DEMO_HORS_LIGNE.md) |
| Java    | 17                 | Requis par Apache Spark            |
| Node.js | 18 ou plus         | Application web                    |

## Lancement (Windows PowerShell)

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn api.main:app --port 8000     # sans --reload : l'API pilote le pipeline Spark
```

Vérification : <http://localhost:8000/api/health>

### Étape 1 du pipeline : collecte et lecture des fichiers

```powershell
cd backend
python -m tensift.ingestion telecharger     # les 4 fichiers officiels dans data/raw
python -m tensift.ingestion analyser        # structure détectée et anomalies
pip install -r requirements-dev.txt
python -m pytest                            # tests du backend
```

Analyse des formats et choix du lecteur : [docs/INGESTION.md](docs/INGESTION.md).

### Étape 2 du pipeline : table propre

```powershell
python -m tensift.clean      # data/processed/releves_propres (Parquet) + rapport de qualité
```

Schéma, règles de validation et résultats : [docs/TABLE_PROPRE.md](docs/TABLE_PROPRE.md).

### Étape 3 du pipeline : vues Spark SQL

```powershell
python -m tensift.sql                               # 9 vues, 7 exportées → data/results/sql/*.json
python -m tensift.sql --explain bassin_journalier   # plan d'exécution Spark
```

Rôle de chaque vue et plans commentés : [docs/SPARK_SQL.md](docs/SPARK_SQL.md).

### Notebook commenté (livrable)

[`notebooks/tensift_flow.ipynb`](notebooks/tensift_flow.ipynb) parcourt toute la chaîne avec le vrai code et les vraies données : fichiers sources, table propre, chacune des 9 vues SQL, rejeu des 122 jours par Structured Streaming (comparé octet pour octet au lot), features et évaluation MLlib, prévision J+1 avec le modèle enregistré, décision et API. Il est enregistré avec ses résultats, et peut donc se lire sans être exécuté. Il n'écrit rien dans le projet : le flux tourne dans un dossier temporaire et le modèle de démonstration n'est pas enregistré.

Pour l'exécuter (une quinzaine de minutes) : `pip install -r backend/requirements-dev.txt notebook matplotlib`, préparer le projet (`python lancer.py preparer`), puis ouvrir le notebook depuis le dossier `notebooks/`.

### Phase 2 : Structured Streaming

```powershell
python -m tensift.streaming config                 # configuration effective du flux
python -m tensift.streaming rejouer --vitesse 10     # rejoue l'historique, un fichier par jour, dans data/landing
python -m tensift.streaming demarrer --disponibles # nettoie les fichiers déposés, met à jour l'état cumulé et écrit les résultats dans data/results/stream, puis s'arrête
python -m tensift.streaming reinitialiser --oui      # vide data/landing, le point de contrôle, l'état et data/results/stream (rejeu depuis le début)
```

Architecture, contrat de dépôt, réglages du moteur, flux propre, état et écriture des résultats : [docs/STREAMING.md](docs/STREAMING.md).

### Phase 3 : MLlib, étape M1 (jeu de features)

```powershell
python -m tensift.ml features --json ../docs/features_rapport.json   # table propre → data/processed/features_m1
```

Features, cible et règles de construction : [docs/MLLIB.md](docs/MLLIB.md).

### Phase 3 : MLlib, étape M2 (premier modèle)

```powershell
python -m tensift.ml entrainer --json ../docs/mllib_resultats.json   # LinearRegression, évaluée contre « demain = aujourd'hui »
```

Architecture, résultats réels et lecture critique : [docs/MLLIB.md](docs/MLLIB.md#étape-m2--premier-modèle-de-régression).

### Phase 3 : MLlib, étape M3 (modèle versionné et prédictions)

```powershell
python -m tensift.ml entrainer   # enregistre une nouvelle version : data/processed/modeles/vNNNN
python -m tensift.ml modeles     # liste les versions
python -m tensift.ml predire     # prévision J + 1 avec le dernier modèle
```

API : `GET /api/modele`, `GET /api/modele/versions`, `POST /api/modele/predictions`. Voir [docs/MLLIB.md](docs/MLLIB.md).

### API : lecture des résultats du pipeline

```powershell
uvicorn api.main:app --port 8000    # documentation interactive : http://localhost:8000/docs
# le pipeline peut ensuite être démarré depuis l'API : POST /api/streaming/start
```

Lecture des résultats : `/api/barrages`, `/api/flux/etat`, `/api/vues`, `/api/vues/{nom}`, `/api/mesures`, `/api/mesures/micro-batchs`.
Pilotage du pipeline : `/api/streaming/status`, `/api/streaming/start`, `/pause`, `/resume`, `/stop`, `/speed`, `/reset`, `/source`.
L'API lit les fichiers de `data/results/stream` sans recalcul Spark, et pilote le rejoueur et le job Spark existants : [docs/API.md](docs/API.md).

### Application de bout en bout, sur les vraies données

1. Backend (dans `backend/`) : `uvicorn api.main:app --port 8000`, sans `--reload`, car l'API pilote le pipeline.
2. Application (dans `web/`) : `npm run dev`, puis ouvrir <http://localhost:5173>.
3. Dans le chapitre Streaming du Récit, cliquer sur **Lecture** : le vrai pipeline Spark démarre. Spark SQL et la Console suivent ses résultats.

MLlib et Décision affichent le dernier modèle enregistré (`python -m tensift.ml entrainer`) et ses prévisions J+1. Détails : [docs/COUCHE_DONNEES.md](docs/COUCHE_DONNEES.md).

### 2. Application web

Dans un second terminal :

```powershell
cd web
npm install
npm run dev
```

Ouvrir <http://localhost:5173>. Les appels `/api/*` sont redirigés vers le backend (port 8000).

Banc d'essai des scènes 3D (développement uniquement) : <http://localhost:5173/scenes.html>,
ou `/scenes.html?scene=basin|tunnel|factory` pour une seule scène. Voir [docs/SCENES_3D.md](docs/SCENES_3D.md).

Revue de production (qualité, accessibilité, performances) : [docs/REVUE_QUALITE.md](docs/REVUE_QUALITE.md).

## Données : démonstration ou Spark

L'application utilise les vraies données Spark (mode `hybrid`, fichiers `web/.env.development` et `web/.env.production`) :
tous les écrans lisent l'API du backend. Le faux backend, dont les données sont marquées « Illustratif »,
ne sert qu'en mode `mock`, pour travailler sur l'interface sans backend : voir [docs/COUCHE_DONNEES.md](docs/COUCHE_DONNEES.md).

## Tests

```powershell
cd backend
pip install -r requirements-dev.txt
python -m pytest            # backend : ingestion, table propre, Spark SQL, streaming, MLlib, API, lanceur

cd ..\web
npm test                    # application web (sans navigateur)
```

## Configuration

Les chemins et paramètres sont centralisés dans `backend/tensift/config.py`.
Ils peuvent être surchargés par des variables d'environnement préfixées `TENSIFT_`
(exemple : `TENSIFT_DATA_DIR`, `TENSIFT_WEB_ORIGIN`). Le port de l'API se choisit au lancement
(`uvicorn … --port 8000` ou `python lancer.py demarrer --port 8000`).
