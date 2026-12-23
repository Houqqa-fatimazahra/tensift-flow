# Phase 2 : Spark Structured Streaming

## Étape 1 : architecture du pipeline

Code : `backend/tensift/streaming/`. Tests : `backend/tests/test_streaming.py`.

```
  producteur de fichiers           data/landing/                     Spark Structured Streaming
  (rejoueur : étape suivante) ──►  releves_AAAA-MM-JJ.jsonl  ──readStream──►  micro-batch  ──foreachBatch──►  BatchHandler
                                   (un fichier = un jour)                          │
                                                                                   └── data/checkpoints/<requête>/
```

| Fichier | Rôle |
|---|---|
| `config.py` | `StreamingConfig` : dossiers, nom de la requête, déclencheur, fichiers par micro-batch, filtre des fichiers. Valeurs surchargeables par `TENSIFT_STREAM_TRIGGER`, `TENSIFT_STREAM_MAX_FILES` et `TENSIFT_STREAM_QUERY_NAME`. |
| `source.py` | La source et son **contrat de dépôt**. |
| `handlers.py` | `BatchHandler` : interface de traitement d'un micro-batch. `BatchJournal` : traitement par défaut, technique seulement (lignes reçues, jours couverts). |
| `job.py` | `start_stream` (mode continu ou « disponibles ») et `run_available` (traite les fichiers présents puis s'arrête). |
| `__main__.py` | `python -m tensift.streaming config`, `demarrer --disponibles`, `demarrer` |

### Contrat de dépôt

Un fichier déposé dans le dossier d'arrivée respecte les règles suivantes :
- **Nom :** `releves_AAAA-MM-JJ.jsonl`, un fichier par jour de relevés.
- **Contenu :** JSON Lines, une ligne par relevé brut, avec **exactement les colonnes des relevés bruts de la phase 1** (`raw_schema`). Le flux et le traitement par lots partagent ainsi le même contrat.
- **Dépôt atomique :** le fichier est écrit en `.tmp`, puis renommé. Seuls les fichiers `releves_*.jsonl` sont lus, donc un fichier à moitié écrit n'est jamais traité.
- **Ordre chronologique :** chaque jour est déposé avec une date de modification **strictement croissante**. Spark lit les fichiers dans l'ordre de leur date de modification : deux fichiers déposés dans la même milliseconde peuvent être lus dans le désordre (le cas a été constaté pendant les tests).

### Configuration du moteur

| Réglage | Valeur | Raison |
|---|---|---|
| Schéma | imposé (`raw_schema`), jamais déduit des fichiers | Un fichier inattendu ne change pas les colonnes du flux. Spark déclare toutefois toutes les colonnes d'une source de fichiers comme pouvant être nulles : les règles de la table propre continueront de vérifier les valeurs nulles. |
| Mode de lecture | `FAILFAST` | Une ligne JSON illisible arrête la requête avec une erreur, au lieu d'être ignorée en silence. |
| `maxFilesPerTrigger` | 1 par défaut | Un jour de relevés par micro-batch, ce qui est lisible pour la démonstration. |
| Déclencheur | `processingTime` toutes les 5 s, ou `availableNow` | Mode continu pour la démo, rejeu complet pour les tests et les reprises. |
| Point de contrôle | `data/checkpoints/<nom de la requête>` | Reprise après un arrêt sans perte ni doublon. Chaque requête a son propre point de contrôle. |
| Sorties | `data/results/stream/` | Mesures, vues et état du flux, écrits à chaque micro-batch par l'étape R1 (plus bas). |

Aucune règle métier et aucun indicateur ne sont encore appliqués.

## Étape 2 : le rejoueur de relevés (S1)

Code : `backend/tensift/streaming/replayer.py`. Tests : `backend/tests/test_replayer.py`.

**Rôle dans le pipeline.** Les fichiers officiels sont historiques : ils ne « arrivent » pas au fil de l'eau. Le rejoueur simule leur arrivée. Il relit les relevés bruts de la phase 1 et dépose **un fichier par jour, dans l'ordre chronologique**, dans le dossier d'arrivée surveillé par Structured Streaming.

```
data/raw/*.xlsx ──lecteur de la phase 1──► relevés bruts ──Replayer──► data/landing/releves_AAAA-MM-JJ.jsonl ──► flux
```

| Garantie | Comment |
|---|---|
| Ordre chronologique | Les jours sont triés, et chaque dépôt reçoit une date de modification strictement croissante, même si l'horloge recule ou si deux dépôts tombent dans la même seconde. |
| Données inchangées | Chaque ligne est le relevé brut tel que lu en phase 1 (valeurs, texte d'origine, cellules, anomalies). La sérialisation est déterministe : le contenu est identique octet pour octet à chaque rejeu et à toute vitesse. |
| Contrat de dépôt | Écriture en `.tmp`, puis renommage ; les colonnes et leur ordre sont ceux de `raw_schema`. |
| Reprise | Un jour déjà présent dans le dossier d'arrivée n'est jamais redéposé : relancer le rejeu reprend au jour suivant. |
| Vitesse | Elle ne change que l'attente entre deux jours. À x1, un jour simulé dure `--secondes-par-jour` (2 s par défaut) ; à x10, il dure 0,2 s. |

`ReplayControl` permet de mettre le rejeu en pause, de le reprendre, de l'arrêter après le jour en cours et de changer sa vitesse en cours de route. Ces commandes fonctionnent depuis un autre fil d'exécution : l'API pourra s'en servir en phase 4. L'horloge et l'attente sont injectables, ce qui rend les tests instantanés et reproductibles.

```powershell
python -m tensift.streaming reinitialiser --oui          # repartir de zéro : vide data/landing et le point de contrôle
python -m tensift.streaming rejouer --vitesse 10         # dépose les 122 jours (≈ 24 s à x10)
python -m tensift.streaming demarrer --disponibles       # le flux lit les jours déposés : 122 micro-batchs de 5 relevés
python -m tensift.streaming rejouer --vitesse 2 --jours 7          # options : --depuis, --jusqua (AAAA-MM-JJ), --jours
```

### Tests des garanties sur l'historique officiel

Trois tests de `tests/test_replayer.py` vérifient les garanties du rejoueur sur les 122 jours officiels :

| Test | Garantie vérifiée |
|---|---|
| `test_historique_officiel_identique_aux_quatre_vitesses_et_a_chaque_execution` | Le flux déposé a la même empreinte SHA-256 à x1, x2, x5 et x10, et pour une autre exécution dont l'entrée est fournie dans l'ordre inverse. Seules les 121 attentes changent (2 s ÷ vitesse). |
| `test_flux_complet_122_micro_batchs_sans_perte_ni_doublon` | Le flux lit 122 micro-batchs, numérotés de 0 à 121, d'un jour et de 5 relevés chacun, dans l'ordre chronologique : 610 relevés, exactement ceux de la phase 1. |
| `test_reprise_apres_panne_au_milieu_d_un_micro_batch` | Après une panne entre le traitement d'un micro-batch et sa validation par Spark, la reprise redonne ce micro-batch sous le même numéro. Aucun relevé n'est perdu, et un traitement qui range ses résultats par numéro de micro-batch ne compte aucun doublon. C'est la règle que devra suivre l'écriture des résultats (R1). |

## Étape 3 : le flux propre (S2)

Code : `backend/tensift/streaming/cleaning.py`. Tests : `backend/tests/test_streaming_clean.py`.

### Rôle dans le pipeline

```
 rejoueur (S1) ──► data/landing ──read_landing──► relevés bruts ──apply_row_rules──► flux propre ──► micro-batchs
                                                                (règles de la phase 1)            │
                                                                                                  └─► S3 : indicateurs, R1 : écriture
```

Le job Structured Streaming consomme les fichiers déposés par le rejoueur. À chaque micro-batch, il applique les **règles de ligne de la table propre** (`apply_row_rules`, phase 1). Il transmet ensuite au traitement des relevés déjà nettoyés : il ne calcule aucun indicateur et n'écrit aucun résultat.

**Aucune duplication :**
- les règles ne sont pas réécrites, le job réutilise la fonction de la phase 1 ;
- `job.py` reçoit seulement un paramètre optionnel `transform`, appliqué au flux avant les micro-batchs. Sans lui, le comportement de l'étape 1 est inchangé.

**Ce que contient chaque micro-batch :**
- les colonnes de la table propre (`CLEAN_SCHEMA`) ;
- le taux recalculé et le taux publié conservé ;
- le statut (`valide`, `a_verifier` ou `rejete`) et les anomalies signalées.

Aucune valeur publiée n'est corrigée. Le référentiel des barrages est joint au flux comme une petite table statique (jointure flux–statique).

| Élément | Rôle |
|---|---|
| `clean_stream(raw)` | Relevés bruts → relevés propres, avec `apply_row_rules` inchangée. |
| `read_clean_stream(spark, config)` | Le DataFrame Structured Streaming des relevés propres. |
| `start_clean_stream` / `run_clean_available` | Démarrent le job en continu, ou sur les fichiers présents puis s'arrêtent. |
| `CleanBatchJournal` | Journal technique : relevés, jours et nombre de relevés par statut, par micro-batch. Ce sont des comptes de contrôle, pas des indicateurs métier. |

`python -m tensift.streaming demarrer` utilise maintenant ce job et affiche les statuts de chaque micro-batch.

### Vérification sur les données officielles

Le test `test_flux_propre_officiel_identique_a_la_table_propre_par_lots` rejoue les 122 jours officiels et les fait passer par le job. Il compare ensuite le flux propre à la table propre de la phase 1 (`build_clean_table`) : les **610 relevés sont identiques, colonne par colonne** (604 `valide`, 6 `a_verifier`, 0 `rejete`).

### Différences connues avec la table propre par lots

- **Doublons :** les règles de doublon (même date, même barrage) comparent des lignes entre elles. Ce ne sont pas des règles de ligne, elles ne sont donc pas appliquées au flux. Les données officielles n'ont aucun doublon, et le rejoueur dépose une ligne par barrage et par jour. Un test documente ce comportement.
- **Nullabilité :** les noms et les types sont ceux de `CLEAN_SCHEMA`, mais la nullabilité n'est pas imposée, car une source de fichiers en flux rend tout nullable.

## Étape 4 : l'état du flux (S3)

Code : `backend/tensift/streaming/state.py`. Tests : `backend/tests/test_streaming_state.py`.

### Pourquoi un état

Les vues SQL de la phase 1 portent sur plusieurs jours : variation depuis la veille, moyenne mobile sur 7 jours, agrégats mensuels, statistiques, calendrier, mode récit. Un micro-batch ne contient qu'un jour. Pour obtenir les mêmes résultats que le traitement par lots, le flux doit donc garder tous les jours déjà reçus et recalculer les vues sur l'ensemble.

### Comment l'état est maintenu entre les micro-batchs

```
 micro-batch N (relevés bruts) ──► état : data/checkpoints/<requête>_etat/batch_id=N/   (Parquet)
                                                │
                    tous les relevés bruts reçus ◄┘
                                │  build_clean_table   (phase 1, inchangée)
                                ▼
                    table propre cumulée
                                │  run_views           (9 requêtes SQL de la phase 1, inchangées)
                                ▼
                    vues sur tout l'historique  ──► on_update (R1 : écriture des résultats)
```

1. **Ajout.** `StateHandler` est le traitement de chaque micro-batch. Il enregistre d'abord les **relevés bruts** du micro-batch dans `batch_id=N/`.
2. **Reconstruction.** Il relit tous les relevés bruts reçus et reconstruit la **table propre cumulée** avec `build_clean_table`. C'est la fonction du traitement par lots de la phase 1 : les mêmes règles de ligne que `apply_row_rules`, plus la détection des doublons.
3. **Vues.** Il prépare ensuite les **vues SQL de la phase 1** sur cette table avec `run_views`, sans modifier aucune requête. Il les transmet à `on_update`, où se branchera l'écriture des résultats (R1). Les vues sont des DataFrames paresseux : rien n'est calculé ni écrit tant qu'on ne les lit pas.

### Choix de conception

- **Des relevés bruts plutôt que propres.** Le flux suit ainsi exactement le chemin du traitement par lots : relevés bruts, puis table propre, puis vues. Les règles de doublon, qui comparent des relevés de micro-batchs différents, s'appliquent donc à nouveau dans la table cumulée.
- **Un dossier par numéro de micro-batch, réécrit en entier.** Si Spark redonne un micro-batch après une panne, sous le même numéro, l'état est remplacé, jamais doublé.
- **Un état sur disque, à côté du point de contrôle.** Après un redémarrage :
  - le point de contrôle sait quels fichiers sont déjà traités ;
  - l'état garde leurs relevés ;
  - `python -m tensift.streaming reinitialiser --oui` efface les deux ensemble.

`python -m tensift.streaming demarrer` affiche, après les statuts de chaque micro-batch (S2), la taille de l'état cumulé.

### Vérification : résultats identiques à la phase 1

Les résultats sont comparés sous leur forme d'export JSON (`export_results` de la phase 1), **octet pour octet**, pour les 7 vues exportées.

| Test | Vérification |
|---|---|
| `test_resultats_sql_identiques_au_lot_apres_chaque_micro_batch` | Huit jours à cheval sur deux mois, avec un relevé rejeté. Après **chaque** micro-batch, les résultats sont identiques au traitement par lots sur les mêmes jours. |
| `test_historique_officiel_resultats_identiques_aux_exports_de_la_phase_1` | Les 122 jours officiels, un par micro-batch. Après le 7e jour et après le 31 août, les résultats sont identiques au traitement par lots sur les mêmes jours. Après le dernier jour, ils sont identiques aux **exports JSON livrés en phase 1** (`data/results/sql`). |
| `test_redemarrage_du_processus_sans_perte_de_l_historique` | Arrêt puis redémarrage avec de nouveaux objets : l'historique est retrouvé sur disque et les résultats restent identiques. |
| `test_panne_apres_mise_a_jour_de_l_etat` | Panne après l'écriture de l'état, avant la validation par Spark : le micro-batch est redonné, l'état n'est pas doublé et les résultats restent identiques. |
| `test_doublons_entre_micro_batchs_detectes_dans_la_table_cumulee` | Un même relevé reçu dans deux micro-batchs avec des valeurs différentes est rejeté comme `doublon_contradictoire`, comme en phase 1. |

### Limites connues

- **Recalcul complet à chaque micro-batch.** Environ 2 s par micro-batch, sans compter l'écriture (R1), dans l'environnement de test, et ce temps augmente avec l'historique. À x10 (0,2 s par jour), le flux prend du retard sans rien perdre. Pour 122 jours, c'est acceptable.
- **État et point de contrôle doivent rester cohérents.** Supprimer l'un sans l'autre, à la main, fausserait les résultats. Il faut toujours passer par `reinitialiser`.

## Étape 5 : l'écriture des résultats (R1)

Code : `backend/tensift/streaming/writer.py`. Tests : `backend/tests/test_streaming_writer.py`.

`ResultWriter` est branché sur `on_update` de l'état (S3). Après chaque micro-batch, il écrit dans `data/results/stream` :

```
data/results/stream/
  vues/<vue>.json               les 7 vues exportées, sur tout l'historique reçu (format des exports de la phase 1)
  mesures/batch_NNNNNN.json     les mesures du micro-batch N : lignes de etat_journalier_barrages pour ses jours
  etat_flux.json                l'état du flux : dernier micro-batch écrit, jours couverts, lignes par vue
```

### Le mécanisme d'écriture idempotente

1. **Une seule lecture des vues.** Les vues déjà préparées par S3 sont exportées **une seule fois**, avec `export_results` de la phase 1, dans un dossier préparé à côté (`.vues_NNNNNN.tmp`). Les mesures et l'état du flux sont ensuite tirés de ces exports, sans nouveau calcul Spark.
2. **Des écritures atomiques.** Chaque fichier est écrit en `.tmp`, puis renommé (`os.replace`). Un fichier n'est donc jamais lu à moitié écrit. Le dossier `vues/` est remplacé en entier par le dossier préparé.
3. **Des noms tirés du numéro de micro-batch.** Les noms ne dépendent jamais de l'heure. Si Spark redonne le micro-batch N après une panne, les **mêmes fichiers** sont réécrits avec le **même contenu**, et rien n'est ajouté.
4. **`etat_flux.json` en dernier.** Il ne désigne un micro-batch qu'une fois toutes ses écritures terminées.
5. **Des restes effacés.** Les restes d'une écriture interrompue (dossiers `.tmp` ou `.old`) sont effacés à l'écriture suivante.
6. **Aucune heure, aucun chemin absolu dans les fichiers.** Les mêmes données donnent les mêmes octets, avec ou sans interruption.

Les mesures d'un jour ne changent plus une fois écrites : la variation depuis la veille et la moyenne mobile ne dépendent que des jours précédents.

`python -m tensift.streaming demarrer` écrit ces résultats après chaque micro-batch. `reinitialiser --oui` les efface avec l'état et le point de contrôle, puisqu'ils en dépendent.

### Vérification : avec ou sans interruption, les mêmes fichiers

La référence est le traitement des 4 jours d'un seul trait. Chaque test compare tous les fichiers de `data/results/stream`, y compris d'éventuels restes cachés, **octet pour octet**.

| Test | Scénario |
|---|---|
| `test_arret_puis_reprise_fichiers_identiques` | Arrêt après 2 jours, puis reprise dans un nouveau processus. |
| `test_micro_batch_rejoue_apres_panne_fichiers_identiques` | Panne après l'écriture du micro-batch 2, avant sa validation par Spark. Le micro-batch est écrit deux fois. |
| `test_ecriture_interrompue_puis_reprise_fichiers_identiques` | Panne au milieu de l'écriture : les mesures sont écrites, mais les vues ne sont pas encore remplacées. |
| `test_ecrire_deux_fois_le_meme_micro_batch_ne_change_rien` | Le même micro-batch est écrit deux fois de suite. |
| `test_fichiers_ecrits_apres_chaque_micro_batch` | Les fichiers attendus sont présents, les vues sont identiques aux exports de la phase 1, et l'état du flux et les mesures sont justes. |
| `test_chaque_vue_lue_une_seule_fois_par_micro_batch` | Un seul export par micro-batch. |

Le test officiel de S3 (`test_historique_officiel_resultats_identiques_aux_exports_de_la_phase_1`) vérifie aussi, après les 122 jours, que les fichiers de `vues/` écrits par `ResultWriter` sont identiques aux exports JSON de la phase 1.

### Coût

L'export des 7 vues ajoute quelques secondes par micro-batch dans l'environnement de test. Pour 122 jours, c'est acceptable.

## Bilan de la phase 2

| Critère du plan | Où il est vérifié |
|---|---|
| Rejoueur (S1) | `test_replayer.py`, dont le déterminisme aux 4 vitesses et les 122 micro-batchs officiels |
| Job Structured Streaming appliquant les règles de la phase 1 (S2) | `test_streaming_clean.py` : 610 relevés identiques à la table propre |
| Indicateurs de la phase 1 sur le flux (S3) | `test_streaming_state.py` : résultats SQL identiques aux exports de la phase 1 |
| Écriture des mesures et de l'état du flux (R1) | `test_streaming_writer.py` |
| Arrêt et reprise sans perte ni doublon | `test_streaming.py`, `test_streaming_state.py`, `test_streaming_writer.py` |
| **Résultats du flux identiques aux résultats par lots** | `test_historique_officiel_resultats_identiques_aux_exports_de_la_phase_1` |

