/**
 * Contrat de données (extrait utile au module Spark SQL).
 *
 * Il décrit les deux formes de la donnée :
 *   - BRUTE : telle que publiée dans les fichiers Excel mensuels (format large, une colonne
 *     « réserve » et une colonne « taux » par barrage, date dans des formats variables) ;
 *   - PROPRE : une ligne par jour et par barrage, types fixés, contrôlée.
 * Les schémas Spark correspondants sont donnés pour chaque colonne.
 */

/** Table propre produite par Spark SQL (clé : date + barrage_id). */
export const CLEAN_SCHEMA = [
  { key: "date", label: "date", sparkType: "DATE", description: "Jour du relevé" },
  { key: "barrage_id", label: "barrage_id", sparkType: "STRING", description: "Identifiant du barrage" },
  { key: "reserve_mm3", label: "reserve_mm3", sparkType: "DOUBLE", description: "Réserve en millions de m³" },
  { key: "taux_pct", label: "taux_pct", sparkType: "DOUBLE", description: "Taux de remplissage en %" },
  { key: "capacite_mm3", label: "capacite_mm3", sparkType: "DOUBLE", description: "Capacité normale en millions de m³" },
];

/** Table agrégée par jour, base des indicateurs du bassin. */
export const DAILY_SCHEMA = [
  { key: "date", label: "date", sparkType: "DATE" },
  { key: "nb_barrages", label: "nb_barrages", sparkType: "INT" },
  { key: "reserve_totale_mm3", label: "reserve_totale_mm3", sparkType: "DOUBLE" },
  { key: "capacite_mm3", label: "capacite_mm3", sparkType: "DOUBLE" },
  { key: "taux_bassin_pct", label: "taux_bassin_pct", sparkType: "DOUBLE" },
  { key: "variation_mm3", label: "variation_mm3", sparkType: "DOUBLE", nullable: true },
];

/** Règles de contrôle qualité appliquées à la table longue, dans cet ordre. */
export const QUALITY_RULES = [
  {
    id: "duplicate",
    label: "Doublons",
    description: "Même date et même barrage plus d'une fois.",
    action: "Copie écartée de la table propre (la première occurrence est gardée).",
    outcome: "removed",
  },
  {
    id: "missing_rate",
    label: "Taux manquant",
    description: "Taux absent alors que la réserve et la capacité sont connues.",
    action: "Taux recalculé : réserve ÷ capacité × 100.",
    outcome: "completed",
  },
  {
    id: "rate_out_of_range",
    label: "Taux hors limites",
    description: "Taux inférieur à 0 % ou supérieur à 100 %.",
    action: "Ligne gardée et signalée « à vérifier » (aucun plafonnement).",
    outcome: "flagged",
  },
  {
    id: "reserve_over_capacity",
    label: "Réserve supérieure à la capacité",
    description: "Réserve plus grande que la capacité normale du barrage.",
    action: "Ligne gardée et signalée « à vérifier ».",
    outcome: "flagged",
  },
];
