-- Statistiques globales du jeu de données : une seule ligne.
-- Les comptes de qualité portent sur TOUTE la table propre (rejets compris) ; seuls les barrages du
-- référentiel sont comptés dans nb_barrages (barrage_nom est NULL pour un barrage inconnu) ;
-- les indicateurs d'eau portent sur les relevés utilisables (via bassin_journalier).
-- Départage des égalités (règle commune aux vues 05, 06, 07 et 09) : MIN_BY / MAX_BY choisiraient une ligne
-- au hasard parmi plusieurs valeurs égales. On trie donc sur STRUCT(valeur, critère de départage) :
-- en cas d'égalité, la date la plus ANCIENNE l'emporte (pour un barrage : l'identifiant le plus petit).
-- Le maximum s'écrit MIN_BY(…, STRUCT(-valeur, …)). Le CASE écarte les valeurs NULL, que Spark placerait
-- sinon avant toutes les autres dans le tri d'un STRUCT.
CREATE OR REPLACE TEMP VIEW statistiques_globales AS
WITH qualite AS (
  SELECT
    MIN(date)                                         AS date_debut,
    MAX(date)                                         AS date_fin,
    COUNT(DISTINCT CASE WHEN barrage_nom IS NOT NULL THEN barrage_id END) AS nb_barrages,
    COUNT(DISTINCT fichier)                           AS nb_fichiers,
    COUNT(*)                                          AS nb_releves,
    SUM(CASE WHEN statut = 'valide'     THEN 1 ELSE 0 END) AS nb_valides,
    SUM(CASE WHEN statut = 'a_verifier' THEN 1 ELSE 0 END) AS nb_a_verifier,
    SUM(CASE WHEN statut = 'rejete'     THEN 1 ELSE 0 END) AS nb_rejetes
  FROM releves_propres
),
eau AS (
  SELECT
    COUNT(*)                                          AS nb_jours,
    MAX_BY(capacite_mm3, date)                        AS capacite_totale_mm3,
    MIN_BY(reserve_totale_mm3, date)                  AS reserve_debut_mm3,
    MAX_BY(reserve_totale_mm3, date)                  AS reserve_fin_mm3,
    MIN_BY(taux_bassin_pct, date)                     AS taux_bassin_debut_pct,
    MAX_BY(taux_bassin_pct, date)                     AS taux_bassin_fin_pct,
    MIN(taux_bassin_pct)                              AS taux_bassin_min_pct,
    MIN_BY(date, CASE WHEN taux_bassin_pct IS NOT NULL THEN STRUCT(taux_bassin_pct, date) END)  AS date_taux_bassin_min,
    MAX(taux_bassin_pct)                              AS taux_bassin_max_pct,
    MIN_BY(date, CASE WHEN taux_bassin_pct IS NOT NULL THEN STRUCT(-taux_bassin_pct, date) END) AS date_taux_bassin_max
  FROM bassin_journalier
)
SELECT
  q.date_debut,
  q.date_fin,
  CAST(e.nb_jours AS INT)        AS nb_jours,
  CAST(q.nb_barrages AS INT)     AS nb_barrages,
  CAST(q.nb_fichiers AS INT)     AS nb_fichiers,
  CAST(q.nb_releves AS INT)      AS nb_releves,
  CAST(q.nb_valides AS INT)      AS nb_valides,
  CAST(q.nb_a_verifier AS INT)   AS nb_a_verifier,
  CAST(q.nb_rejetes AS INT)      AS nb_rejetes,
  e.capacite_totale_mm3,
  e.reserve_debut_mm3,
  e.reserve_fin_mm3,
  ROUND(e.reserve_fin_mm3 - e.reserve_debut_mm3, 3) AS variation_reserve_mm3,
  e.taux_bassin_debut_pct,
  e.taux_bassin_fin_pct,
  ROUND(e.taux_bassin_fin_pct - e.taux_bassin_debut_pct, 2) AS evolution_taux_bassin_pts,
  e.taux_bassin_min_pct,
  e.date_taux_bassin_min,
  e.taux_bassin_max_pct,
  e.date_taux_bassin_max
FROM qualite q CROSS JOIN eau e
