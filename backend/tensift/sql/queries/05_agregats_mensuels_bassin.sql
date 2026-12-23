-- Agrégats mensuels du bassin, calculés à partir des indicateurs journaliers (bassin_journalier).
-- Départage des égalités (règle commune aux vues 05, 06, 07 et 09) : MIN_BY / MAX_BY choisiraient une ligne
-- au hasard parmi plusieurs valeurs égales. On trie donc sur STRUCT(valeur, critère de départage) :
-- en cas d'égalité, la date la plus ANCIENNE l'emporte (pour un barrage : l'identifiant le plus petit).
-- Le maximum s'écrit MIN_BY(…, STRUCT(-valeur, …)). Le CASE écarte les valeurs NULL, que Spark placerait
-- sinon avant toutes les autres dans le tri d'un STRUCT.
CREATE OR REPLACE TEMP VIEW agregats_mensuels_bassin AS
SELECT
  CAST(YEAR(date) AS INT)                          AS annee,
  CAST(MONTH(date) AS INT)                         AS mois,
  CAST(COUNT(*) AS INT)                            AS nb_jours,
  ROUND(MIN_BY(reserve_totale_mm3, date), 3)       AS reserve_debut_mm3,
  ROUND(MAX_BY(reserve_totale_mm3, date), 3)       AS reserve_fin_mm3,
  ROUND(MAX_BY(reserve_totale_mm3, date) - MIN_BY(reserve_totale_mm3, date), 3) AS variation_mm3,
  ROUND(AVG(taux_bassin_pct), 2)                   AS taux_bassin_moyen_pct,
  ROUND(MIN(taux_bassin_pct), 2)                   AS taux_bassin_min_pct,
  MIN_BY(date, CASE WHEN taux_bassin_pct IS NOT NULL THEN STRUCT(taux_bassin_pct, date) END)  AS date_taux_min,
  ROUND(MAX(taux_bassin_pct), 2)                   AS taux_bassin_max_pct,
  MIN_BY(date, CASE WHEN taux_bassin_pct IS NOT NULL THEN STRUCT(-taux_bassin_pct, date) END) AS date_taux_max
FROM bassin_journalier
GROUP BY YEAR(date), MONTH(date)
