# Phase 3 : Spark MLlib

## Étape M1 : le jeu de features (sans entraînement)

Code : `backend/tensift/ml/features.py`. Tests : `backend/tests/test_ml_features.py`. Bilan : `docs/features_rapport.json`.

```powershell
cd backend
python -m tensift.ml features --json ../docs/features_rapport.json   # → data/processed/features_m1 (Parquet)
python -m tensift.ml features --horizon 3                            # cible à J+3
```

### Rôle

M1 transforme la **table propre** de la phase 1 en un jeu de données prêt pour MLlib : une ligne par barrage et par jour, des variables d'entrée, une cible et le vecteur `features` attendu par les algorithmes de MLlib.

**Aucun modèle n'est entraîné.** Le Pipeline MLlib ne contient que des transformations :
1. `StringIndexerModel` donne un indice à chaque barrage, dans l'ordre du référentiel ;
2. `OneHotEncoder` transforme cet indice en vecteur ;
3. `VectorAssembler` assemble le vecteur final.

### Règles de construction

- **Entrée :** la table propre, telle quelle, sans aucune modification. Les relevés **rejetés** sont exclus, comme dans les vues Spark SQL (`releves_utilisables`). Les relevés **à vérifier** sont gardés, car leur taux recalculé est valide : ce sont les valeurs publiées en texte le 8 novembre et l'écart d'arrondi du 17 novembre.
- **Aucune fuite de l'avenir :** chaque feature n'utilise que le jour J et des jours **passés** du même barrage. Un test le vérifie : changer les jours après J + h ne change rien au jour J.
- **Jours exacts :** les décalages portent sur la date, par une fenêtre Spark sur le numéro du jour. Si le jour J − k manque ou est rejeté, la feature est **nulle**, jamais remplacée par un jour voisin.
- **Lignes exploitables :** une ligne n'entre dans le jeu MLlib que si toutes ses features et sa cible existent.
- **Déterminisme :**
  - les mêmes entrées donnent les mêmes lignes et les mêmes vecteurs, triés par (date, barrage), quel que soit l'ordre des lignes d'entrée ;
  - l'encodage des barrages suit le référentiel (5 barrages, ordre alphabétique), pas les données. L'encodeur est ajusté sur un tableau **vide** : seule la taille de l'encodage, fixée par l'indexeur, compte.

### Features retenues (vecteur `features`, 11 composantes, dans cet ordre)

| # | Feature | Définition | Unité |
|---|---|---|---|
| 1 | `taux_pct` | Taux de remplissage du jour J (réserve ÷ capacité × 100, recalculé par la table propre) | % |
| 2 | `variation_1j_pts` | taux(J) − taux(J−1) | points |
| 3 | `variation_3j_pts` | taux(J) − taux(J−3) | points |
| 4 | `variation_7j_pts` | taux(J) − taux(J−7) | points |
| 5 | `ecart_moyenne_7j_pts` | taux(J) − moyenne des taux de J−6 à J (7 jours consécutifs exigés) | points |
| 6 | `saison_sin` | sin(2π · jour de l'année ÷ 365,25) : position dans la saison | — |
| 7 | `saison_cos` | cos(2π · jour de l'année ÷ 365,25) | — |
| 8 à 11 | `barrage=…` | Encodage one-hot du barrage. 4 composantes, une par barrage : `abou-el-abbass-sebti`, `lalla-takerkoust`, `moulay-abderrahmane`, `sidi-mohamed-ben-slimane-el-jazouli`. `yacoub-el-mansour` sert de référence (toutes à 0). | 0 ou 1 |

**Choix et raisons :**
- **Le taux, plutôt que la réserve.** Le taux est comparable d'un barrage à l'autre. La réserve et la capacité sont redondantes avec le taux et avec l'encodage du barrage, puisque la capacité est fixe par barrage.
- **Les valeurs passées sont exprimées en variations** par rapport au jour J, plutôt qu'en taux bruts décalés. Elles portent la même information sans être des copies presque identiques du taux du jour, ce qui gênerait un modèle linéaire.
- **La saison est encodée en sinus et cosinus**, pour que la fin et le début d'année soient voisins.

Le tableau des features (`build_feature_table`) garde aussi `taux_lag_1`, `taux_lag_3`, `taux_lag_7` et `taux_moyenne_7j` pour vérification. Ils ne font pas partie du vecteur.

### Cible

| Colonne | Définition |
|---|---|
| **`cible_taux_pct`** (cible MLlib) | Taux de remplissage du **même barrage** au jour **J + h**, tel que dans la table propre |
| `date_cible` | J + h |
| `cible_variation_pts` | `cible_taux_pct − taux_pct`, la variation à prévoir. Elle sert à comparer à la référence naïve « taux(J + h) = taux(J) », dont l'erreur vaut exactement cette variation. |

**Horizon h :**
- **1 jour par défaut.** C'est un choix technique de M1, paramétrable avec `--horizon` ou `horizon_days`.
- **Le choix définitif de l'horizon revient à M2.** Le plan le laisse « Non précisé ».

### Résultat sur les données officielles (h = 1)

Ce sont les comptes calculés par `feature_report`, enregistrés dans `docs/features_rapport.json` :

| Comptage | Valeur |
|---|---|
| Lignes de la table propre | 610 (5 barrages × 122 jours) |
| Relevés rejetés exclus | 0 |
| Exclues, historique insuffisant (moins de 7 jours exacts : les 7 premiers jours) | 35 |
| Exclues, sans cible (le 30 novembre, J + 1 absent) | 5 |
| **Lignes exploitables** | **570**, soit 114 par barrage, du 8 août au 29 novembre 2026 |

### Limites, à prendre en compte en M2

- **Le volume est petit :** 570 lignes, dont 114 par barrage, sur 4 mois. Il n'y a ni données de pluie, ni apports, ni lâchers : les features ne décrivent que l'évolution passée des réserves.
- **La saison n'est observée qu'une fois.** D'août à novembre, sinus et cosinus varient presque comme une tendance linéaire. Un modèle risque d'apprendre une tendance qu'il prolongera à tort.
- **Les lignes de barrages différents ne sont pas indépendantes.** Elles sont corrélées le même jour, et les jours voisins se ressemblent. M2 doit donc découper **dans le temps** (entraînement sur le début, test sur la fin), jamais au hasard.
- **Changement de régime en fin de série.** La remontée de novembre (creux du bassin le 2/11) tombera dans la période de test.


## Étape M2 : premier modèle de régression

Code : `backend/tensift/ml/training.py`. Tests : `backend/tests/test_ml_training.py`. Résultats : `docs/mllib_resultats.json`.

```powershell
cd backend
python -m tensift.ml entrainer --json ../docs/mllib_resultats.json   # modèle → registre data/processed/modeles/vNNNN (M3)
```

### Architecture

```
 table propre ──M1──► jeu de features (570 lignes) ──découpage temporel──┬─► entraînement : 8 août → 30 octobre
                                                                         │      LinearRegression.fit
                                                                         └─► test : 1er → 29 novembre
                                                                                prévisions du modèle
                                                                                et de la référence naïve
                                                                                → RegressionEvaluator
```

| Élément | Choix | Raison |
|---|---|---|
| Données | Le jeu de features de M1, construit à partir de la table propre | Aucune modification du pipeline |
| Découpage | **Temporel** : les 75 % premiers jours pour l'entraînement, les 25 % derniers pour le test. **Purge** : une ligne d'entraînement dont la date cible tombe dans la période de test est retirée. | Les jours voisins et les barrages d'un même jour sont corrélés : un tirage au hasard surestimerait le modèle. Sans la purge, la cible du 31 octobre révélerait le taux du 1er novembre. |
| Modèle | `LinearRegression` (Spark MLlib) : `regParam` = 0,01, `elasticNetParam` = 0 (ridge), standardisation, solveur `normal` | Modèle simple et explicable, adapté à 420 lignes d'entraînement. Le solveur exact rend le résultat déterministe. |
| Cible apprise | `cible_variation_pts`, la variation du taux entre J et J+1 ; taux prévu = taux(J) + variation prévue | La référence naïve correspond à une variation nulle : la régularisation ne peut pas éloigner le modèle de la persistance. |
| Référence naïve | taux(J+1) = taux(J) | Demandée par le plan |
| Métriques | MAE, RMSE, R² sur le taux et R² sur la variation, avec `RegressionEvaluator`, en points de taux | — |
| Réglages | **Aucun réglage sur la période de test.** Les paramètres sont fixés avant de voir les résultats. | Le volume ne permet pas une période de validation séparée. |

Le modèle est enregistré avec sa mise en forme dans le registre versionné de M3 (voir plus bas).

### Résultats sur les données officielles (h = 1 jour)

Ce sont les chiffres calculés par le code, et un test vérifie que ce fichier correspond au calcul (`test_resultat_reel_identique_aux_resultats_documentes`).

**Découpage :**
- **Entraînement :** du 2026-08-08 au 2026-10-30, 420 lignes ;
- **Test :** du 2026-11-01 au 2026-11-29, 145 lignes (29 jours × 5 barrages).

**Période de test, tous barrages :**

| Prévision | MAE (points) | RMSE (points) | R² taux | R² variation |
|---|---|---|---|---|
| **Modèle (LinearRegression)** | **0,499** | **1,212** | 0,978 | 0,165 |
| Référence naïve « demain = aujourd'hui » | 0,562 | 1,351 | 0,973 | -0,039 |

Gain de RMSE du modèle sur la référence naïve : **10,4 %**.

**Période de test, par barrage :**

| Barrage | MAE modèle | MAE naïve | RMSE modèle | RMSE naïve | Meilleur (RMSE) |
|---|---|---|---|---|---|
| Abou El Abbass Sebti | 0,302 | 0,271 | 0,433 | 0,419 | référence naïve |
| Lalla Takerkoust | 0,638 | 0,922 | 1,025 | 1,904 | modèle |
| Moulay Abderrahmane | 0,268 | 0,223 | 0,797 | 0,753 | référence naïve |
| Sidi Mohamed Ben Slimane El Jazouli | 0,625 | 0,399 | 2,003 | 1,577 | référence naïve |
| Yacoub El Mansour | 0,663 | 0,997 | 1,205 | 1,509 | modèle |

**Période d'entraînement** (pour juger du surapprentissage) : RMSE 0,386 pour le modèle contre 0,587 pour la référence naïve, soit un gain de 34,3 %.

**Coefficients** (sur les features standardisées en interne, puis ramenés à leur échelle) : intercept +2,469.

| Feature | Coefficient |
|---|---|
| `taux_pct` | -0,028 |
| `variation_1j_pts` | +0,785 |
| `variation_3j_pts` | -0,009 |
| `variation_7j_pts` | +0,012 |
| `ecart_moyenne_7j_pts` | -0,055 |
| `saison_sin` | +0,260 |
| `saison_cos` | -0,115 |
| `barrage=abou-el-abbass-sebti` | +0,057 |
| `barrage=lalla-takerkoust` | -0,449 |
| `barrage=moulay-abderrahmane` | +0,023 |
| `barrage=sidi-mohamed-ben-slimane-el-jazouli` | -0,310 |

### Lecture des résultats

- **Le gain est réel, mais modeste et inégal.** Sur l'ensemble, le modèle réduit la RMSE d'environ 10 % et la MAE d'environ 11 %. Ce gain vient de **deux barrages** (Lalla Takerkoust et Yacoub El Mansour). Sur les **trois autres**, le modèle fait **moins bien** que la référence naïve.
- **Le modèle exploite surtout l'inertie des variations.** Le coefficient de `variation_1j_pts` (+0,79) dit que la variation de demain prolonge en grande partie celle d'aujourd'hui. C'est utile quand une hausse ou une baisse dure plusieurs jours. C'est pénalisant quand la variation change brusquement, par exemple avec un apport de pluie, que les données ne contiennent pas.
- **Le modèle généralise mal hors de sa période.** Le gain passe de 34 % en entraînement à 10 % en test. La période de test, novembre, est celle de la remontée qui suit le creux du 2 novembre : un régime absent de l'entraînement, d'août à octobre.
- **Le R² sur le taux** (0,97 à 0,98) est élevé pour les deux prévisions, simplement parce que les barrages ont des niveaux très différents. Il ne mesure pas la qualité de la prévision. Le **R² sur la variation** (0,16 pour le modèle, −0,04 pour la référence naïve) est l'indicateur pertinent : le modèle n'explique qu'une petite part des variations quotidiennes.

### Limites, avant M3

- **Le volume est petit :** 420 lignes d'entraînement et 145 de test, sur une seule saison partielle. Les métriques varieraient sensiblement avec une autre période de test. Elles sont **indicatives**.
- **Aucune variable explicative externe :** ni pluie, ni apports, ni lâchers. Les remontées de novembre ne sont pas prévisibles à partir des seules réserves passées.
- **Les features de saison** (`saison_sin`, `saison_cos`) se comportent sur 4 mois comme une tendance. Leur effet hors de la période observée n'est pas fiable.
- **Un seul découpage et des paramètres non réglés.** Une validation glissante (plusieurs périodes de test successives) donnerait une mesure plus robuste. Elle reste à faire si le temps le permet.
- **Les seuils de vigilance** (normal, vigilance, alerte) ne sont pas traités ici. Faute de seuils officiels connus, ils sont paramétrables dans l'écran Décision (voir plus bas).

## Étape M3 : un composant exploitable (registre versionné, service de prédiction, API)

Code :
- `backend/tensift/ml/registry.py` : le registre ;
- `backend/tensift/ml/serving.py` : le service ;
- `backend/api/model_routes.py` : l'API.

Tests : `backend/tests/test_ml_serving.py` et `backend/tests/test_api_model.py`.

### Séparation des rôles

```
 pipeline de données            entraînement (hors API)                 service de prédiction
 ─────────────────────          ────────────────────────                ─────────────────────
 table propre (phase 1)   ──►   python -m tensift.ml entrainer   ──►    registre : data/processed/modeles/
 vues du flux (R1)              M1 + M2, puis ModelRegistry.save          v0001/ v0002/ …  (jamais écrasées)
        │                                                                        │ dernière version,
        │ nouveaux relevés                                                       │ relue sans réentraîner
        └──────────────────────────────────────────────────────────────► PredictionService.predict
                                                                          (features de M1 + modèle enregistré)
                                                                                 │
                                                       python -m tensift.ml predire · POST /api/modele/predictions
```

- **Le pipeline de données ne change pas.** Le service lit les relevés qu'on lui donne, ou ceux que le flux a écrits.
- **L'entraînement reste une commande à part.** L'API n'entraîne jamais de modèle.
- **Le service de prédiction** recalcule les features avec le code de M1 (`build_feature_table`), exactement comme à l'entraînement. Il applique ensuite la mise en forme et la régression **enregistrées**.

### Registre versionné

```
data/processed/modeles/
  v0001/  metadata.json   version, date de création, horizon, features, paramètres, découpage, métriques, coefficients
          mise_en_forme/  PipelineModel de M1 (indexation des barrages, encodage one-hot, VectorAssembler)
          regression/     LinearRegressionModel de M2
  v0002/  …
```

- **Chaque entraînement enregistré crée la version suivante.** Une version n'est jamais modifiée.
- **L'écriture est atomique :** la version est préparée dans un dossier `.tmp-vNNNN`, puis renommée. Une version visible est donc toujours complète. Les restes d'une écriture interrompue sont ignorés, puis effacés à l'écriture suivante.
- **La dernière version est celle de plus grand numéro**, comparé numériquement : `v0010` vient après `v0009`.
- **Lister les versions et lire leurs métadonnées ne demande pas Spark.** Ce sont de simples fichiers JSON. Seul le rechargement d'un modèle utilise Spark.

```powershell
python -m tensift.ml entrainer      # entraîne, évalue et enregistre la version suivante
python -m tensift.ml modeles        # liste les versions (sans Spark)
python -m tensift.ml predire        # prévision J + 1 depuis la table propre, avec le dernier modèle
```

### Service de prédiction

`PredictionService.predict(releves, version=None)` :
- **Entrée :** des relevés `{date, barrage_id, taux_pct}`. Sont refusés, avec un message clair : un barrage inconnu, un relevé en double, une date mal formée, un taux non fini, une liste vide.
- **Prévision :** pour chaque barrage, le service prévoit le taux au jour **J + h**, où J est son dernier jour présent et h l'horizon du modèle.
- **Historique requis : 8 jours consécutifs, de J − 7 à J.** Ce sont les features sur 7 jours exacts de M1. Un barrage sans cet historique est **signalé dans `non_prevus`**, avec la période requise, et **jamais estimé**.
- **Sortie :** pour chaque barrage, `taux_pct` (jour J), `variation_prevue_pts`, `taux_prevu_pct`, et `taux_naif_pct` (la référence « demain = aujourd'hui »).
- **Choix du modèle :** la **dernière version est chargée automatiquement**, puis gardée en mémoire. Si une nouvelle version est enregistrée, elle est prise à la prédiction suivante, sans redémarrer. Une version précise reste utilisable avec `version`.

**Sur les données officielles (version v0001), prévisions du 30 novembre vers le 1er décembre 2026 :**
- Abou El Abbass Sebti : 89,86 % → 89,68 % ;
- Lalla Takerkoust : 78,58 % → 77,97 % ;
- Moulay Abderrahmane : 83,22 % → 83,11 % ;
- Sidi Mohamed Ben Slimane El Jazouli : 71,71 % → 71,54 % ;
- Yacoub El Mansour : 81,75 % → 81,89 %.

Ce sont des **prévisions**, non vérifiées : les données publiées s'arrêtent au 30 novembre. Leur précision attendue est celle mesurée en M2.

### API

| Route | Rôle | Spark |
|---|---|---|
| `GET /api/modele` | Métadonnées de la dernière version | Non |
| `GET /api/modele/versions` | Versions enregistrées, avec leurs MAE et RMSE de test (modèle et référence naïve) | Non |
| `GET /api/modele/versions/{version}` | Métadonnées d'une version | Non |
| `POST /api/modele/predictions` | Corps `{releves?, version?}`. Avec `releves` : prévision sur ces relevés. Sans `releves` : sur les relevés écrits par le flux (vue `etat_journalier_barrages`). Réponse `meta.kind = "prediction"`, avec `meta.modele` (la version) et `meta.origine` (`requete` ou `flux`). | Oui, démarré à la première prédiction |

**Erreurs :**
- **404 :** version inconnue.
- **422 :** relevés invalides, ou aucune prévision possible. Le détail donne la raison pour chaque barrage.
- **503 :** aucun modèle enregistré (le message indique la commande d'entraînement), ou aucun relevé écrit par le flux. Quand aucun modèle n'existe, ce 503 est renvoyé **avant** de démarrer Spark.

**Spark dans l'API.** Relire un modèle MLlib exige Spark. La session n'est donc créée qu'à la **première prédiction**, puis réutilisée. Elle est arrêtée avec l'API. Toutes les autres routes, y compris la lecture des versions, fonctionnent sans Java : un test le vérifie.

### Limites

- **Pas de prévision écrite automatiquement à chaque micro-batch.** Les prévisions sont calculées à la demande, sur les derniers relevés écrits par le flux, puis gardées en mémoire jusqu'au micro-batch suivant (voir « Écrans MLlib et Décision »).
- **La première prédiction est lente** (démarrage de Spark, quelques secondes à 20 s). Les suivantes réutilisent la session.
- **Les prévisions portent sur un seul horizon** (J + 1, celui du modèle enregistré). Une prévision à plusieurs jours demanderait un modèle par horizon, ou des prévisions enchaînées : c'est un choix à faire.

## Écrans MLlib et Décision branchés sur le vrai modèle

Code : `backend/api/mllib_routes.py`. Tests : `backend/tests/test_api_mllib.py` (backend) et `web/tests/mllib.test.mjs`, `web/tests/realData.test.mjs` (frontend).

Choix validés :
- les textes du module MLlib décrivent le vrai modèle, sans changer la mise en page ;
- Décision affiche la prévision réelle à **J+1 seulement** ;
- les seuils de départ sont **50 % et 30 %**, présentés comme seuils de scénario.

### Routes au format des écrans

| Route | Contenu | Source |
|---|---|---|
| `GET /api/mllib/modele` | `entraine`, `modele_retenu` (LinearRegression), `horizon_jours`, `entraine_le`, et `metriques` et `reference_naive` (RMSE, MAE, R²) | Dernière version du registre, sans Spark. Le R² affiché est celui de la **variation** du taux. |
| `GET /api/mllib/previsions` | `lignes` : `date_reference`, `barrage_id`, `horizon_j`, `date_prevue`, `taux_actuel_pct`, `taux_prevu_pct`, `modele` | Service de prédiction appliqué aux derniers relevés du flux |
| `GET /api/decisions` | Taux actuels (réels, dernier jour du flux), taux prévus à J+1 (modèle), seuils officiels inconnus (`null`), seuils du scénario | Flux (R1), service de prédiction, valeurs de départ du scénario |

### Règles « rien d'inventé »

- **Sans modèle enregistré :** `entraine` est faux, les métriques sont nulles, et il n'y a aucune prévision.
- **Sans relevés du flux :** il n'y a aucune prévision, et aucun barrage dans `/decisions`.
- **Tant qu'un barrage n'a pas 8 jours consécutifs d'historique**, `/decisions` ne montre que les taux actuels (horizon vide). La règle du contrat l'exige : chaque barrage doit avoir une prévision par période.
- **Seuils officiels : inconnus**, affichés « Non précisé ».
- **Seuils du scénario :** ce sont les **valeurs de départ** du curseur « Et si ? » (50 % et 30 %, réglables par les variables `TENSIFT_SEUIL_VIGILANCE` et `TENSIFT_SEUIL_ALERTE`), **pas des normes**. Le panneau « Et si ? » garde son badge « Illustratif », car c'est une simulation.

### Démarrage de Spark et cache

- **Le premier démarrage** du service de prédiction (session Spark, lecture du modèle) peut dépasser le délai de 15 s du client web. Il est donc lancé en arrière-plan. La route attend au plus 10 s, puis répond 503 « démarrage en cours ». L'écran affiche alors « Réessayer », et la Console réessaie seule à son rafraîchissement suivant.
- **Les prévisions sont gardées en mémoire** tant que ni le modèle ni le flux ne changent : même version, même micro-batch, même date d'écriture. Les écrans MLlib, Décision et Console partagent ce résultat.

### Module MLlib : textes alignés sur le modèle réel

La mise en page et les composants sont inchangés. Seuls les contenus suivants changent :
- **Features :** les 7 features de M1 et l'encodage du barrage. Elles sont calculées dans le navigateur avec les mêmes règles que Spark : dates exactes, relevés rejetés ignorés, 7 jours consécutifs.
- **Cible :** `cible_taux_pct` à J+1.
- **Métriques :** en points de taux, avec le R² de la variation.
- **Découpage :** 75 % par défaut, sur les jours exploitables, avec la purge de l'horizon, comme le modèle enregistré.
- **Extraits de code :** repris du backend.
- **Prévisions :** la table des prévisions du service.

### Vérifié dans l'application réelle

Après 12 jours traités par le flux, dans Chrome :
- **MLlib :** « Modèle entraîné », RMSE 1,212 contre 1,351 pour la référence naïve, 5 prévisions produites ;
- **Décision :** les 5 vrais barrages, avec leur taux du jour et leur prévision J+1 ;
- **Console :** aucun badge « Illustratif ».

