-- État journalier de chaque barrage : réserve, taux, variation par rapport à la veille, rang du jour,
-- variation cumulée depuis le premier relevé et moyenne mobile du taux sur 7 jours.
-- Les fenêtres par barrage (veille, premier relevé, 7 jours) partagent la même partition et sont calculées
-- ensemble ; le rang du jour compare les barrages d'une même date et demande une seconde redistribution.
-- La variation n'est calculée que si la veille exacte existe (DATEDIFF = 1) : un trou dans les relevés
-- donne une variation NULL, jamais une variation sur plusieurs jours présentée comme journalière.
-- La moyenne mobile n'est donnée que si la fenêtre contient 7 jours CONSÉCUTIFS ; sinon NULL.
CREATE OR REPLACE TEMP VIEW etat_journalier_barrages AS
WITH fenetres AS (
  SELECT
    r.*,
    LAG(date)                OVER par_barrage AS date_veille,
    LAG(reserve_mm3)         OVER par_barrage AS reserve_veille,
    LAG(taux_pct)            OVER par_barrage AS taux_veille,
    FIRST_VALUE(reserve_mm3) OVER par_barrage AS reserve_initiale,
    AVG(taux_pct)            OVER sept_jours  AS moyenne_fenetre,
    COUNT(*)                 OVER sept_jours  AS jours_fenetre,
    MIN(date)                OVER sept_jours  AS debut_fenetre
  FROM releves_utilisables r
  WINDOW
    par_barrage AS (PARTITION BY barrage_id ORDER BY date),
    sept_jours  AS (PARTITION BY barrage_id ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
)
SELECT
  date,
  barrage_id,
  barrage_nom,
  capacite_mm3,
  ROUND(reserve_mm3, 3) AS reserve_mm3,
  ROUND(taux_pct, 2)    AS taux_pct,
  CASE WHEN DATEDIFF(date, date_veille) = 1 THEN ROUND(reserve_mm3 - reserve_veille, 3) END AS variation_mm3,
  CASE WHEN DATEDIFF(date, date_veille) = 1 THEN ROUND(taux_pct - taux_veille, 2) END     AS variation_taux_pts,
  ROUND(reserve_mm3 - reserve_initiale, 3) AS variation_depuis_debut_mm3,
  CASE WHEN jours_fenetre = 7 AND DATEDIFF(date, debut_fenetre) = 6 THEN ROUND(moyenne_fenetre, 2) END
    AS taux_moyenne_mobile_7j,
  -- 1 = barrage le moins rempli ce jour-là
  CAST(RANK() OVER (PARTITION BY date ORDER BY taux_pct ASC) AS INT) AS rang_taux_croissant,
  statut,
  CAST(SIZE(anomalies) AS INT) AS nb_anomalies
FROM fenetres
