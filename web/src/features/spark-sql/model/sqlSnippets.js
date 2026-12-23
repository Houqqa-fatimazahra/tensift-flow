/**
 * Requêtes Spark SQL pédagogiques, une par étape : version simplifiée du traitement, que transforms.js
 * reproduit dans le navigateur sur l'extrait affiché.
 * Les vraies requêtes du backend sont dans backend/tensift/sql/queries (voir docs/SPARK_SQL.md).
 * Les noms de colonnes suivent l'extrait de démonstration (5 barrages, comme le jeu de données réel).
 */
export const SQL_SNIPPETS = {
  raw: `-- Lecture des fichiers déposés dans le dossier d'arrivée
CREATE OR REPLACE TEMP VIEW releves_bruts AS
SELECT * FROM fichiers_mensuels;`,

  dates: `-- Deux formats de date selon le fichier
CREATE OR REPLACE TEMP VIEW releves_dates AS
SELECT *,
  CASE
    WHEN date_brute RLIKE '^[0-9]{5}$'            -- numéro de série Excel
      THEN date_add(DATE'1899-12-30', CAST(date_brute AS INT))
    ELSE make_date(annee_fichier, mois_fichier,  -- numéro du jour
                   CAST(date_brute AS INT))
  END AS date
FROM releves_bruts;`,

  unpivot: `-- Format large -> format long : une ligne par jour et par barrage
CREATE OR REPLACE TEMP VIEW releves_long AS
SELECT fichier, date,
  stack(5,
    'demo-a', reserve_a, taux_a,
    'demo-b', reserve_b, taux_b,
    'demo-c', reserve_c, taux_c,
    'demo-d', reserve_d, taux_d,
    'demo-e', reserve_e, taux_e
  ) AS (barrage_id, reserve_mm3, taux_pct)
FROM releves_dates;`,

  quality: `-- Contrôles qualité : une anomalie est signalée, jamais corrigée en silence
CREATE OR REPLACE TEMP VIEW releves_propres AS
WITH dedoublonnes AS (
  SELECT l.*, b.capacite_mm3,
    COALESCE(l.taux_pct, ROUND(l.reserve_mm3 / b.capacite_mm3 * 100, 2)) AS taux,
    ROW_NUMBER() OVER (PARTITION BY date, l.barrage_id ORDER BY fichier) AS rang
  FROM releves_long l JOIN barrages b USING (barrage_id)
)
SELECT date, barrage_id, reserve_mm3, capacite_mm3, taux AS taux_pct,
  CASE WHEN taux NOT BETWEEN 0 AND 100                  -- taux hors limites
         OR reserve_mm3 > capacite_mm3                  -- réserve > capacité
       THEN 'a_verifier' ELSE 'valide' END AS statut    -- ligne gardée, signalée
FROM dedoublonnes
WHERE rang = 1;                                         -- doublons écartés`,

  aggregate: `-- Indicateurs du bassin, par jour
CREATE OR REPLACE TEMP VIEW bassin_jour AS
WITH jour AS (
  SELECT date,
    COUNT(*)                                   AS nb_barrages,
    ROUND(SUM(reserve_mm3), 2)                 AS reserve_totale_mm3,
    ROUND(SUM(capacite_mm3), 2)                AS capacite_mm3,
    ROUND(SUM(reserve_mm3) / SUM(capacite_mm3) * 100, 2) AS taux_bassin_pct,
    sort_array(collect_list(barrage_id))       AS perimetre
  FROM releves_propres
  GROUP BY date
)
SELECT date, nb_barrages, reserve_totale_mm3, capacite_mm3, taux_bassin_pct,
  CASE
    WHEN datediff(date, LAG(date) OVER w) = 1
     AND perimetre = LAG(perimetre) OVER w
    THEN ROUND(reserve_totale_mm3 - LAG(reserve_totale_mm3) OVER w, 2)
  END AS variation_mm3
FROM jour
WINDOW w AS (ORDER BY date);`,
};
