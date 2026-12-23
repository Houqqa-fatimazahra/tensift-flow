# Étape 1 : collecte et lecture des fichiers officiels

Code : `backend/tensift/ingestion/`. Tests : `backend/tests/`.

## Source

- Jeu de données : *Situation journalière des barrages dans le bassin du Tensift*, data.gov.ma, licence ODbL.
- Quatre fichiers mensuels, d'août à novembre 2026. Leurs URL sont dans `sources.py`.
- `data/raw/manifest.json` enregistre pour chaque fichier sa taille, son empreinte SHA-256, sa date de téléchargement et l'en-tête `Last-Modified` renvoyé par le serveur. On sait ainsi exactement quelle version des données a servi au projet.

```bash
cd backend
python -m tensift.ingestion telecharger           # --force pour retélécharger
python -m tensift.ingestion analyser               # rapport de lecture
python -m tensift.ingestion analyser --spark       # + chargement dans Spark
python -m pytest                                   # tests
```

## Analyse des quatre fichiers (structure réelle)

Points communs aux quatre fichiers :
- une seule feuille ;
- 5 barrages, dans le même ordre et avec les mêmes noms, dont une espace parasite devant « Yacoub El Mansour » ;
- les mêmes capacités normales (57,45 · 50,82 · 12,31 · 22,37 · 58,99 Mm³) ;
- deux colonnes par barrage, « RESERVE (Mm3) » et « TAUX DE REMPLISSAGE ( % ) » ;
- des numéros de jour (1 à 31), en partie écrits sous forme de formules (`=A5+1`).

| | Août | Septembre | Octobre | Novembre |
|---|---|---|---|---|
| Feuille | `Août_2026` | `Sept_2026` | `Oct_2026` | `Nov_2026` |
| Zone utilisée | A1:K34 | A1:K33 | A1:K35 | B2:L35 |
| Cellule d'en-tête (A1 / B2) | « Bassin » | « Bassin » | date du mois (`mmm-yy`) | date du mois (`mmm-yy`) |
| Noms des barrages | ligne 1, répétés sur les 2 colonnes | ligne 1, répétés | ligne 1, fusionnés sur 2 lignes × 2 colonnes | ligne 2, fusionnés |
| Capacités | ligne 2 | ligne 2 | ligne 3 (fusionnées) | ligne 4 (fusionnées) |
| « JOUR » | A3 | A3 | A4 | B5 |
| Données | lignes 4-34 | lignes 4-33 | lignes 5-35 | lignes 6-35 |
| Taux de remplissage | formule `=B4/$B$2*100` (pleine précision) | formule | valeur saisie, arrondie à 2 décimales | valeur saisie, 2 décimales |
| Anomalie | aucune | aucune | aucune | jour 8 : les 10 valeurs sont du **texte** (`'47.175'`, `'46.520'`) |
| Taille | 14 Ko | 1,9 Mo | 1,9 Mo | 1,9 Mo |

Remarques :
- **Les dates ne figurent pas ligne par ligne.** Le mois vient de l'en-tête (octobre, novembre), du nom de la feuille et du nom du fichier. Le lecteur exige que ces trois sources concordent. Le nombre « 46327 » remarqué au début du projet est la cellule d'en-tête de novembre (2026-11-01) lue sans sa mise en forme de date. Ce n'est pas une date de relevé.
- **Septembre à novembre pèsent environ 2 Mo** à cause d'une feuille de styles gonflée (9,5 Mo décompressée). Ce ne sont pas des données. Elle ralentit la lecture (environ 3,5 s par fichier) sans l'affecter.
- **Les colonnes L à N (ou O)** sont mises en forme mais vides : elles sont ignorées.
- **Les taux publiés** sont cohérents avec réserve ÷ capacité × 100 : l'écart est nul en août et septembre (formule), et au plus de 0,0094 point en octobre et novembre (arrondi).
- **Aucun jour manquant, aucun doublon** : 122 jours consécutifs du 01/08 au 30/11/2026, soit 610 relevés.

## Conception du lecteur

1. **Aucune position codée en dur.** Le lecteur se repère aux libellés : « JOUR », puis les paires « RESERVE » / « TAUX » à sa droite, puis « CAPACITÉ » au-dessus, puis la première ligne qui nomme chaque colonne « RESERVE ». Les trois mises en page sont lues par le même code.
2. **Arrêt explicite plutôt que lecture fausse.** Le lecteur lève `LayoutError` avec la cellule en cause dans les cas suivants :
   - libellé absent ;
   - colonne TAUX manquante ;
   - barrage inconnu du référentiel ;
   - jour illisible ou hors du mois ;
   - données isolées après une ligne vide ;
   - mois contradictoires ;
   - deux fichiers pour le même mois.
3. **Fidélité.**
   - Les valeurs sont restituées telles que publiées.
   - Un nombre stocké en texte est converti, mais signalé (`nombre_stocke_en_texte`).
   - Une cellule vide reste vide (`cellule_vide`).
   - Une capacité différente du référentiel est conservée et signalée.
   - Le texte d'origine et les coordonnées de chaque cellule sont gardés.
   - **Rien n'est corrigé** : c'est le rôle de l'étape « table propre ».
4. **Valeurs calculées des formules.** Le classeur est ouvert avec `data_only=True`, pour lire le résultat des formules (numéros de jour et taux d'août et septembre).
5. **Pourquoi Python avant Spark.** Spark n'a pas de lecteur .xlsx intégré. Le connecteur tiers `spark-excel` lit une plage fixe, alors qu'elle change ici d'un mois à l'autre. Les 610 relevés sont donc lus en Python, puis confiés à Spark avec un schéma fixe (`spark_reader.raw_schema()`). Toutes les étapes suivantes travaillent sur ce DataFrame.

## Relevés bruts (sortie de l'étape)

Une ligne par (date, barrage) :

| Colonne | Type | Contenu |
|---|---|---|
| fichier, feuille | string | provenance |
| date, jour | date, int | date du relevé, jour du mois |
| barrage_id | string | identifiant du référentiel (`tensift/barrages.py`) |
| barrage_nom_source | string | nom tel qu'écrit dans le fichier |
| capacite_mm3 | double | capacité lue dans le fichier |
| reserve_mm3, taux_pct | double | valeurs publiées (null si vide ou illisible) |
| reserve_brut, taux_brut | string | représentation d'origine |
| cellule_reserve, cellule_taux | string | coordonnées Excel (ex. `C13`) |
| anomalies | array<string> | signalements : `<reserve|taux>:nombre_stocke_en_texte`, `:cellule_vide`, `:valeur_illisible`, `:formule_sans_valeur` (formule dont le résultat n'a pas été enregistré ; le texte de la formule est gardé dans la colonne `_brut`), `capacite_absente`, `capacite_differente_du_referentiel` |

## Écart avec l'extrait fictif du frontend (traité au branchement)

L'extrait de démonstration du frontend (`web/src/mocks/fixtures/sqlExtract.js`) supposait des fichiers avec des dates de relevé tantôt en numéro de jour, tantôt en numéro de série Excel, et des taux hors limites. Les vrais fichiers ne présentent pas ces cas : les dates sont toujours des numéros de jour, et l'anomalie réelle est une ligne stockée en texte. Depuis le branchement sur le backend, le chapitre Spark SQL du Récit lit l'extrait réel (`GET /api/sql/extrait`) ; l'extrait fictif ne sert plus qu'en mode `mock`.
