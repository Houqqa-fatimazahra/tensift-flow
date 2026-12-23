-- Indicateurs du bassin, par jour (contrat DAILY_SCHEMA de l'application web, endpoint /sql/bassin-jour).
-- Le taux du bassin est un taux PONDÉRÉ : réserve totale ÷ capacité totale, et non la moyenne des taux
-- (un petit barrage plein ne doit pas peser autant qu'un grand barrage vide).
-- La variation n'est donnée que si la veille existe ET porte sur les mêmes barrages :
-- sinon, l'écart mélangerait une évolution de l'eau et un changement de périmètre.
CREATE OR REPLACE TEMP VIEW bassin_journalier AS
WITH par_jour AS (
  SELECT
    date,
    COUNT(*)          AS nb_barrages,
    SUM(reserve_mm3)  AS reserve_totale,
    SUM(capacite_mm3) AS capacite_totale,
    ARRAY_SORT(COLLECT_LIST(barrage_id)) AS perimetre
  FROM releves_utilisables
  GROUP BY date
),
avec_veille AS (
  SELECT
    p.*,
    LAG(date)           OVER chronologie AS date_veille,
    LAG(reserve_totale) OVER chronologie AS reserve_veille,
    LAG(perimetre)      OVER chronologie AS perimetre_veille
  FROM par_jour p
  WINDOW chronologie AS (ORDER BY date)
)
SELECT
  date,
  CAST(nb_barrages AS INT)                          AS nb_barrages,
  ROUND(reserve_totale, 3)                          AS reserve_totale_mm3,
  ROUND(capacite_totale, 2)                         AS capacite_mm3,
  ROUND(reserve_totale / capacite_totale * 100, 2)  AS taux_bassin_pct,
  CASE WHEN DATEDIFF(date, date_veille) = 1 AND perimetre = perimetre_veille
       THEN ROUND(reserve_totale - reserve_veille, 3) END AS variation_mm3
FROM avec_veille
