-- Calendrier : TOUS les jours entre le premier et le dernier relevé, y compris les jours sans relevé
-- (générés par SEQUENCE). Un jour absent apparaît donc avec nb_releves = 0 au lieu de disparaître.
-- Sert aux endpoints /mesures/calendrier (liste des jours) et /streaming/source (lignes par jour).
-- Un jour est complet s'il a un relevé utilisable pour chaque barrage du référentiel présent dans les données
-- (un barrage inconnu, déjà rejeté par la table propre, ne compte pas : barrage_nom est NULL).
CREATE OR REPLACE TEMP VIEW calendrier AS
WITH bornes AS (
  SELECT MIN(date) AS debut, MAX(date) AS fin,
         COUNT(DISTINCT CASE WHEN barrage_nom IS NOT NULL THEN barrage_id END) AS nb_barrages_attendus
  FROM releves_propres
),
jours AS (
  SELECT EXPLODE(SEQUENCE(debut, fin, INTERVAL 1 DAY)) AS date, nb_barrages_attendus FROM bornes
),
comptes AS (
  SELECT
    date,
    COUNT(*)                                          AS nb_releves,
    SUM(CASE WHEN statut <> 'rejete'    THEN 1 ELSE 0 END) AS nb_utilisables,
    SUM(CASE WHEN statut = 'a_verifier' THEN 1 ELSE 0 END) AS nb_a_verifier,
    SUM(CASE WHEN statut = 'rejete'     THEN 1 ELSE 0 END) AS nb_rejetes
  FROM releves_propres
  GROUP BY date
)
SELECT
  j.date,
  CAST(YEAR(j.date) AS INT)                              AS annee,
  CAST(MONTH(j.date) AS INT)                             AS mois,
  CAST(DAY(j.date) AS INT)                               AS jour,
  CAST(COALESCE(c.nb_releves, 0) AS INT)                 AS nb_releves,
  CAST(COALESCE(c.nb_utilisables, 0) AS INT)             AS nb_utilisables,
  CAST(COALESCE(c.nb_a_verifier, 0) AS INT)              AS nb_a_verifier,
  CAST(COALESCE(c.nb_rejetes, 0) AS INT)                 AS nb_rejetes,
  COALESCE(c.nb_utilisables, 0) = j.nb_barrages_attendus AS complet
FROM jours j
LEFT JOIN comptes c ON c.date = j.date
