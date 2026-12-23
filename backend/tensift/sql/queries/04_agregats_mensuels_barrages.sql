-- Agrégats mensuels par barrage : réserve en début et en fin de mois, variation, taux moyen, minimum, maximum.
-- « complet » indique si chaque jour du mois a un relevé utilisable.
CREATE OR REPLACE TEMP VIEW agregats_mensuels_barrages AS
SELECT
  annee,
  mois,
  barrage_id,
  barrage_nom,
  CAST(COUNT(*) AS INT)                         AS nb_jours,
  CAST(DAY(LAST_DAY(MIN(date))) AS INT)         AS jours_dans_le_mois,
  COUNT(*) = DAY(LAST_DAY(MIN(date)))           AS complet,
  ROUND(MIN_BY(reserve_mm3, date), 3)           AS reserve_debut_mm3,
  ROUND(MAX_BY(reserve_mm3, date), 3)           AS reserve_fin_mm3,
  ROUND(MAX_BY(reserve_mm3, date) - MIN_BY(reserve_mm3, date), 3) AS variation_mm3,
  ROUND(AVG(taux_pct), 2)                       AS taux_moyen_pct,
  ROUND(MIN(taux_pct), 2)                       AS taux_min_pct,
  ROUND(MAX(taux_pct), 2)                       AS taux_max_pct,
  CAST(SUM(CASE WHEN statut = 'a_verifier' THEN 1 ELSE 0 END) AS INT) AS nb_a_verifier
FROM releves_utilisables
GROUP BY annee, mois, barrage_id, barrage_nom
