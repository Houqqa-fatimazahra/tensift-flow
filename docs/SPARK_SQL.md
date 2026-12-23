# Étape 3 : les vues Spark SQL

Code : `backend/tensift/sql/`.
- **Requêtes :** `backend/tensift/sql/queries/*.sql`, une vue par fichier.
- **Tests :** `backend/tests/test_sql.py`.

```bash
cd backend
python -m tensift.sql                               # exécute les 9 vues → data/results/sql/*.json (7 vues publiques)
python -m tensift.sql --explain bassin_journalier   # plan d'exécution d'une vue
```

## Principe

- **Toute la logique est en SQL, exécutée par Spark.** Le code Python lit les fichiers, les exécute dans l'ordre de leur numéro et exporte le résultat. Il ne calcule rien.
- **Les fichiers sont numérotés dans l'ordre des dépendances.** Chaque fichier crée une seule vue temporaire, dont le nom est celui du fichier (vérifié au chargement), et peut utiliser les vues précédentes.
- **La règle d'exclusion n'existe qu'à un seul endroit.** La vue 01 retire les lignes `rejete`. Les lignes `a_verifier` sont gardées, car leurs valeurs publiées sont conservées.
- **Aucune valeur n'est inventée.** Une variation n'est calculée qu'entre deux jours consécutifs, une moyenne mobile seulement sur 7 jours consécutifs, et un jour absent apparaît dans le calendrier avec 0 relevé.
  - Une « baisse » est une variation strictement négative, une « hausse » strictement positive : s'il n'y en a aucune sur la période, la valeur reste vide (vues 06 et 09). Sur les vraies données, aucun barrage n'a monté entre août et novembre, donc la « plus forte hausse » est vide.
  - Seuls les barrages du référentiel comptent comme barrages (vues 07 et 08) : une ligne d'un barrage inconnu, déjà rejetée par la table propre, ne rend aucun jour incomplet.
- **Arrondis.** Les volumes sont arrondis à 3 décimales (la précision publiée) et les taux à 2 décimales, ce qui évite le bruit des sommes en virgule flottante (134,04999…).
- **Export.**
  - Un fichier JSON par vue publique, dans `data/results/sql/` : un tableau d'objets, avec les noms de colonnes conservés et les dates ISO. L'API pourra les servir tels quels.
  - Les vues **internes** (`INTERNAL_VIEWS` dans `contract.py`) servent aux autres vues, mais ne sont pas exportées : `releves_utilisables`, et `statistiques_globales`, dont `story_mode` reprend les chiffres.
  - Les fichiers .json périmés (vue supprimée ou devenue interne) sont retirés à chaque export, pour qu'un résultat ancien ne soit jamais servi.
  - Le nombre de lignes affiché vient de l'export lui-même : aucun calcul Spark supplémentaire.
- **Égalités départagées.** `MIN_BY` / `MAX_BY` choisissent une ligne au hasard quand plusieurs valeurs sont égales. Sur les vraies données, le taux maximal de Sidi Mohamed Ben Slimane El Jazouli est atteint 5 jours (du 01/08 au 05/08), et l'ancienne version renvoyait le 05/08.
  - Partout où le tri porte sur une valeur, on trie maintenant sur `CASE WHEN valeur IS NOT NULL THEN STRUCT(±valeur, départage) END`.
  - En cas d'égalité, la **date la plus ancienne** l'emporte ; entre barrages, l'**identifiant le plus petit**.
  - Le `CASE` est indispensable : sans lui, Spark place une valeur NULL avant toutes les autres dans le tri d'un `STRUCT`, et choisirait par exemple le premier jour, qui n'a pas de variation.
  - Les `MIN_BY(x, date)` n'ont pas besoin de départage, car une date est unique dans chaque groupe.
- **Contrat.** Les colonnes et types de chaque vue sont fixés dans `contract.py` et vérifiés par les tests.

## Les neuf vues

| # | Vue | Lignes | Rôle | Utilisation |
|---|---|---|---|---|
| 01 | `releves_utilisables` | 610 | **interne** : table propre sans les lignes rejetées | base de toutes les vues suivantes |
| 02 | `etat_journalier_barrages` | 610 | par jour et par barrage : réserve, taux, variation depuis la veille exacte, **variation cumulée depuis le premier relevé, moyenne mobile du taux sur 7 jours consécutifs** (ancienne vue `evolution_barrages`, fusionnée ici), rang du jour (1 = barrage le moins rempli), statut, nombre d'anomalies | `/mesures`, Console (tuiles), Décision, entrée du MLlib |
| 03 | `bassin_journalier` | 122 | par jour : nombre de barrages, réserve et capacité totales, **taux pondéré** du bassin, variation (si même périmètre que la veille) | `/sql/bassin-jour` (contrat DAILY_SCHEMA du frontend, à l'identique) |
| 04 | `agregats_mensuels_barrages` | 20 | par mois et par barrage : réserve en début et en fin de mois, variation, taux moyen, minimum et maximum, mois complet ou non, lignes à vérifier | rapport, notebook (pas d'endpoint frontend) |
| 05 | `agregats_mensuels_bassin` | 4 | par mois : mêmes indicateurs pour le bassin, avec la date du minimum et du maximum | rapport, notebook (pas d'endpoint frontend) |
| 06 | `statistiques_barrages` | 5 | par barrage sur toute la période : extrêmes datés, dernier taux, variation totale, plus forte baisse journalière | `/api/vues/statistiques_barrages`, rapport, notebook (l'écran Décision lit le taux actuel dans `etat_journalier_barrages`) |
| 07 | `statistiques_globales` | 1 | **interne** : période, comptes de qualité (sur toute la table propre), indicateurs du bassin en début, en fin et à leurs extrêmes | source de `story_mode` |
| 08 | `calendrier` | 122 | tous les jours entre le premier et le dernier relevé, **y compris les jours sans relevé** ; relevés utilisables, à vérifier et rejetés ; jour complet ou non | rapport, notebook ; `/mesures/calendrier` et `/streaming/source` lisent directement les jours des fichiers officiels |
| 09 | `story_mode` | 1 | chiffres clés du Récit, tous calculés : période, volumes, taux du bassin, barrages les moins et les plus remplis, plus forte baisse | `/api/vues/story_mode`, rapport ; le Récit affiche des textes fixes, sans chiffre calculé |

**Pourquoi un taux pondéré pour le bassin ?** La vue 03 divise la réserve totale par la capacité totale, au lieu de faire la moyenne des taux. Un petit barrage plein (12 Mm³) ne doit pas peser autant qu'un grand barrage vide (59 Mm³).

**Pourquoi contrôler le périmètre ?** Si un barrage est rejeté un jour, la réserve totale baisse sans qu'aucune eau ait disparu. La vue 03 ne donne donc une variation que si la veille porte sur les mêmes barrages.

## Résultats sur les fichiers officiels (extraits de `story_mode`)

| Indicateur | Valeur |
|---|---|
| Période | 01/08/2026 → 30/11/2026 (122 jours, 4 fichiers, 610 relevés, 6 signalés) |
| Capacité totale | 201,94 Mm³ |
| Taux du bassin | 85,35 % → 81,67 % (−3,68 points) |
| Réserve totale | 172,358 → 164,921 Mm³ (−7,437 Mm³) |
| Barrage le moins rempli au 30/11 | Sidi Mohamed Ben Slimane El Jazouli (71,71 %) |
| Barrage le plus rempli au 30/11 | Abou El Abbass Sebti (89,86 %) |

Le fichier complet est `data/results/sql/story_mode.json`.

## Plans d'exécution (valeur pédagogique)

### `bassin_journalier` : agrégation en deux temps, puis fenêtre sur une seule partition

```
AdaptiveSparkPlan
+- Project                       calcul des colonnes finales (taux pondéré, variation)
   +- Window                     LAG(date), LAG(reserve_totale), LAG(perimetre) ORDER BY date
      +- Sort
         +- Exchange             SinglePartition
            +- ObjectHashAggregate   agrégation finale par date
               +- Exchange           hashpartitioning(date, 8)
                  +- ObjectHashAggregate   agrégation partielle : partial_count, partial_sum, partial_collect_list
                     +- Project
                        +- Filter    NOT (statut = 'rejete')   ← vue 01 intégrée au plan
                           +- Scan ExistingRDD
```

À retenir :
1. **Les vues ne sont pas matérialisées.** Le filtre de la vue 01 apparaît directement dans le plan de la vue 03 : Spark assemble toutes les vues en un seul plan, puis l'optimise.
2. **L'agrégation se fait en deux temps.** Chaque partition calcule des sommes partielles (`partial_sum`). Les lignes sont ensuite redistribuées par date (`Exchange hashpartitioning(date, 8)`, avec les 8 partitions réglées dans `spark_session.py`), puis les sommes finales sont calculées. C'est le principe du *shuffle* de Spark.
3. **Une fenêtre sans `PARTITION BY` impose `SinglePartition`.** Pour comparer chaque jour à la veille, toutes les dates doivent être dans une même partition. C'est sans conséquence ici (122 lignes), mais à grande échelle, une telle fenêtre devient un goulot d'étranglement. C'est pourquoi la vue par barrage (02) partitionne par `barrage_id`.

### `etat_journalier_barrages` : deux fenêtres, deux redistributions

```
AdaptiveSparkPlan
+- Project
   +- Window       RANK() OVER (PARTITION BY date ORDER BY taux_pct)
      +- Sort
         +- Exchange   hashpartitioning(date)
            +- Project
               +- Window      LAG(…), FIRST_VALUE(…), AVG(…) sur 7 jours, OVER (PARTITION BY barrage_id ORDER BY date)
                  +- Sort
                     +- Exchange   hashpartitioning(barrage_id)
                        +- Filter  NOT (statut = 'rejete')
                           +- Scan ExistingRDD
```

Les deux fenêtres ne sont pas partitionnées de la même façon : la variation regarde chaque barrage dans le temps, le rang regarde chaque jour entre barrages. Spark doit donc redistribuer les données deux fois.

Depuis la fusion de l'ancienne vue `evolution_barrages`, la variation cumulée et la moyenne sur 7 jours sont calculées dans le même opérateur `Window` que la variation journalière : elles partagent la redistribution par `barrage_id`. Le plan garde la même forme avec trois fonctions de plus. L'ancienne vue séparée, elle, demandait sa propre redistribution.

### Limite constatée : `Scan ExistingRDD`

La lecture commence par `Scan ExistingRDD`, et non par `FileScan parquet`. Pour imposer le schéma, `read_clean_table` (table propre, étape 2) reconstruit le DataFrame à partir d'un RDD. Spark ne peut donc plus appliquer le filtre ni l'élagage des partitions `annee` / `mois` dès la lecture du Parquet.

C'est sans conséquence pour 610 lignes. Sur un gros volume, il faudrait relire le Parquet directement et contrôler le schéma sans passer par un RDD. Cette étape ne le corrige pas, car la table propre est figée.
