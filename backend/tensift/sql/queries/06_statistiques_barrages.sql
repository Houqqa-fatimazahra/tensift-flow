-- Statistiques de chaque barrage sur toute la période : bornes, extrêmes datés, dernier état,
-- plus forte baisse journalière (calculée seulement entre deux jours consécutifs, voir vue 02).
-- Une baisse est une variation strictement négative : sans baisse sur la période, la valeur reste NULL.
-- Départage des égalités (règle commune aux vues 05, 06, 07 et 09) : MIN_BY / MAX_BY choisiraient une ligne
-- au hasard parmi plusieurs valeurs égales. On trie donc sur STRUCT(valeur, critère de départage) :
-- en cas d'égalité, la date la plus ANCIENNE l'emporte (pour un barrage : l'identifiant le plus petit).
-- Le maximum s'écrit MIN_BY(…, STRUCT(-valeur, …)). Le CASE écarte les valeurs NULL, que Spark placerait
-- sinon avant toutes les autres dans le tri d'un STRUCT.
CREATE OR REPLACE TEMP VIEW statistiques_barrages AS
SELECT
  barrage_id,
  barrage_nom,
  CAST(COUNT(*) AS INT)                          AS nb_jours,
  MIN(date)                                      AS premier_jour,
  MAX(date)                                      AS dernier_jour,
  MAX_BY(capacite_mm3, date)                     AS capacite_mm3,
  ROUND(MIN_BY(reserve_mm3, date), 3)            AS reserve_debut_mm3,
  ROUND(MAX_BY(reserve_mm3, date), 3)            AS reserve_fin_mm3,
  ROUND(MAX_BY(reserve_mm3, date) - MIN_BY(reserve_mm3, date), 3) AS variation_totale_mm3,
  ROUND(MAX_BY(taux_pct, date), 2)               AS taux_dernier_pct,
  ROUND(AVG(taux_pct), 2)                        AS taux_moyen_pct,
  ROUND(MIN(taux_pct), 2)                        AS taux_min_pct,
  MIN_BY(date, CASE WHEN taux_pct IS NOT NULL THEN STRUCT(taux_pct, date) END)  AS date_taux_min,
  ROUND(MAX(taux_pct), 2)                        AS taux_max_pct,
  MIN_BY(date, CASE WHEN taux_pct IS NOT NULL THEN STRUCT(-taux_pct, date) END) AS date_taux_max,
  ROUND(MIN(CASE WHEN variation_mm3 < 0 THEN variation_mm3 END), 3) AS plus_forte_baisse_mm3,
  MIN_BY(date, CASE WHEN variation_mm3 < 0 THEN STRUCT(variation_mm3, date) END) AS date_plus_forte_baisse
FROM etat_journalier_barrages
GROUP BY barrage_id, barrage_nom
