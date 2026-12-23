# Étape 2 : la table propre (`releves_propres`)

Code : `backend/tensift/clean/`. Tests : `backend/tests/test_clean.py`. Entrée : les relevés bruts de l'étape 1.

```bash
cd backend
python -m tensift.clean                                   # → data/processed/releves_propres (Parquet)
python -m tensift.clean --json ../docs/table_propre_rapport.json
```

## Principe

**Aucune anomalie n'est corrigée en silence.**
- Chaque ligne garde ses valeurs publiées.
- Elle reçoit un **statut** (`valide`, `a_verifier`, `rejete`).
- La liste de ses **anomalies** contient les signalements du lecteur et les codes de cette étape.
- Aucune ligne n'est supprimée : même un doublon reste visible, avec le statut `rejete`.

## Schéma (`clean/schema.py`, `CLEAN_SCHEMA`)

| Colonne | Type | Null | Contenu |
|---|---|---|---|
| date | date | non | date du relevé |
| annee, mois, jour | int | non | colonnes calendaires (partitionnement, requêtes) |
| barrage_id | string | non | identifiant du référentiel |
| barrage_nom | string | oui | nom d'affichage du référentiel (null si barrage inconnu) |
| capacite_mm3 | double | oui | capacité normale lue dans le fichier |
| reserve_mm3 | double | oui | réserve publiée |
| taux_pct | double | oui | réserve ÷ capacité × 100, **même calcul pour tous les mois** |
| taux_publie_pct | double | oui | taux tel que publié |
| ecart_taux_pct | double | oui | taux_publie_pct − taux_pct |
| statut | string | non | `valide` · `a_verifier` · `rejete` |
| anomalies | array<string> | non | signalements (vide si aucun) |
| fichier, cellule_reserve, cellule_taux | string | non | provenance exacte de la valeur |

Ce schéma est imposé, et vérifié ligne par ligne, à la construction et à la relecture du Parquet. Les noms `date`, `barrage_id`, `reserve_mm3`, `taux_pct` et `capacite_mm3` sont ceux qu'attend déjà l'application web.

**Pourquoi un taux recalculé ?**
- Août et septembre publient un taux calculé par formule, en pleine précision. Octobre et novembre publient un taux saisi, arrondi à 2 décimales.
- `taux_pct` applique donc le même calcul à tous les mois, pour que les séries restent comparables.
- Le taux publié reste disponible (`taux_publie_pct`) et l'écart est contrôlé (règle `taux_publie_incoherent`).

## Règles de validation (`RULES`)

| Code | Statut | Déclenchement |
|---|---|---|
| barrage_inconnu | rejete | identifiant absent du référentiel |
| reserve_absente | rejete | réserve vide, illisible ou formule sans valeur |
| reserve_negative | rejete | réserve < 0 |
| capacite_absente | rejete | capacité absente ou ≤ 0 (taux impossible à calculer) |
| doublon_contradictoire | rejete | plusieurs relevés pour (date, barrage) avec des valeurs différentes : **toutes** les versions sont rejetées |
| doublon_identique | rejete | copie exacte d'un relevé déjà présent |
| doublon_conserve | a_verifier | première occurrence d'un relevé copié à l'identique (ordre : fichier, cellule) |
| capacite_differente_du_referentiel | a_verifier | capacité du fichier ≠ référentiel |
| reserve_superieure_capacite | a_verifier | réserve > capacité normale (taux > 100 %, sans plafonnement) |
| taux_publie_absent | a_verifier | taux publié manquant ; le taux recalculé reste disponible |
| taux_publie_incoherent | a_verifier | \|taux publié − taux recalculé\| > 0,005 point (l'arrondi à 2 décimales n'explique pas l'écart) |
| valeur_stockee_en_texte | a_verifier | nombre publié en texte, converti par le lecteur |

Statut d'une ligne :
- `rejete` si au moins une règle de rejet se déclenche ;
- sinon `a_verifier` si la ligne porte au moins une anomalie ;
- sinon `valide`.

**Règles ligne par ligne et règles de lot.**
- `apply_row_rules` applique les règles qui ne regardent qu'une ligne. Elle n'utilise ni fenêtre ni `.rdd`, donc elle pourra être réutilisée telle quelle sur un flux Structured Streaming.
- `build_clean_table` y ajoute la détection des doublons (fenêtre sur la clé) et impose le schéma.

**Non appliqué volontairement : un seuil de variation journalière.** Aucun seuil officiel n'est connu, et en fixer un serait une invention. Les variations sont calculées en Spark SQL (voir docs/SPARK_SQL.md), sans seuil.

## Résultat sur les fichiers officiels

- 610 lignes, du 01/08 au 30/11/2026, sans doublon ni jour manquant.
- 604 `valide`, 6 `a_verifier`, 0 `rejete`.
- **Les 6 lignes à vérifier :**
  - **5 lignes** `valeur_stockee_en_texte` : le 8 novembre, pour les 5 barrages ;
  - **1 ligne** `taux_publie_incoherent` : le 17 novembre, barrage Sidi Mohamed Ben Slimane El Jazouli. Le taux publié est 73,11, mais 9,001 ÷ 12,31 × 100 = 73,1194, qui s'arrondit à 73,12. La source semble avoir tronqué au lieu d'arrondir. La valeur publiée est conservée.

## Stockage et Spark SQL

- `write_clean_table` écrit `data/processed/releves_propres` en Parquet, partitionné par `annee` / `mois`.
- `read_clean_table` relit avec le schéma imposé. Parquet ne conserve ni la nullabilité ni l'ordre des colonnes partitionnées.
- `register_view` expose la table sous le nom `releves_propres`. L'étape Spark SQL l'interrogera directement.
- `quality_report` donne les comptes par statut et par règle, la période couverte et, pour chaque barrage, les jours sans relevé utilisable (absents ou rejetés). Ces jours sont signalés, jamais comblés.
