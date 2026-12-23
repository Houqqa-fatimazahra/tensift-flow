-- Chiffres clés du Mode Récit : une seule ligne, uniquement des faits calculés à partir des données
-- (aucun texte inventé). Chaque chapitre du Récit peut citer ces valeurs.
-- Une baisse est une variation strictement négative, une hausse strictement positive :
-- s'il n'y en a aucune sur la période, le barrage, la valeur et la date restent NULL (jamais une baisse présentée comme hausse).
-- Départage des égalités (règle commune aux vues 05, 06, 07 et 09) : MIN_BY / MAX_BY choisiraient une ligne
-- au hasard parmi plusieurs valeurs égales. On trie donc sur STRUCT(valeur, critère de départage) :
-- en cas d'égalité, la date la plus ANCIENNE l'emporte (pour un barrage : l'identifiant le plus petit).
-- Le maximum s'écrit MIN_BY(…, STRUCT(-valeur, …)). Le CASE écarte les valeurs NULL, que Spark placerait
-- sinon avant toutes les autres dans le tri d'un STRUCT.
CREATE OR REPLACE TEMP VIEW story_mode AS
WITH derniers AS (
  SELECT MIN_BY(barrage_nom, CASE WHEN taux_dernier_pct IS NOT NULL THEN STRUCT(taux_dernier_pct, barrage_id) END)
           AS barrage_le_moins_rempli,
         MIN(taux_dernier_pct)                AS taux_le_moins_rempli_pct,
         MIN_BY(barrage_nom, CASE WHEN taux_dernier_pct IS NOT NULL THEN STRUCT(-taux_dernier_pct, barrage_id) END)
           AS barrage_le_plus_rempli,
         MAX(taux_dernier_pct)                AS taux_le_plus_rempli_pct,
         MIN_BY(barrage_nom, CASE WHEN variation_totale_mm3 < 0 THEN STRUCT(variation_totale_mm3, barrage_id) END)
           AS barrage_plus_forte_baisse,
         MIN(CASE WHEN variation_totale_mm3 < 0 THEN variation_totale_mm3 END) AS plus_forte_baisse_mm3,
         MIN_BY(barrage_nom, CASE WHEN variation_totale_mm3 > 0 THEN STRUCT(-variation_totale_mm3, barrage_id) END)
           AS barrage_plus_forte_hausse,
         MAX(CASE WHEN variation_totale_mm3 > 0 THEN variation_totale_mm3 END) AS plus_forte_hausse_mm3
  FROM statistiques_barrages
),
journee AS (
  SELECT MIN_BY(date, CASE WHEN variation_mm3 < 0 THEN STRUCT(variation_mm3, date) END)
           AS jour_plus_forte_baisse_bassin,
         MIN(CASE WHEN variation_mm3 < 0 THEN variation_mm3 END) AS plus_forte_baisse_bassin_mm3
  FROM bassin_journalier
)
SELECT
  g.date_debut, g.date_fin, g.nb_jours, g.nb_barrages, g.nb_fichiers, g.nb_releves,
  CAST(g.nb_a_verifier + g.nb_rejetes AS INT) AS nb_releves_signales,
  g.capacite_totale_mm3,
  g.taux_bassin_debut_pct, g.taux_bassin_fin_pct, g.evolution_taux_bassin_pts,
  g.reserve_debut_mm3, g.reserve_fin_mm3, g.variation_reserve_mm3,
  d.barrage_le_moins_rempli, d.taux_le_moins_rempli_pct,
  d.barrage_le_plus_rempli, d.taux_le_plus_rempli_pct,
  d.barrage_plus_forte_baisse, d.plus_forte_baisse_mm3,
  d.barrage_plus_forte_hausse, d.plus_forte_hausse_mm3,
  j.jour_plus_forte_baisse_bassin, j.plus_forte_baisse_bassin_mm3
FROM statistiques_globales g CROSS JOIN derniers d CROSS JOIN journee j
