/**
 * Contrat du module Décision : niveaux, seuils, recommandations, nature des données.
 *
 * Les seuils viennent du service Décision (GET /decisions, adaptateur toDecisionInput) :
 *   - officialThresholds : seuils officiels, null tant qu'ils ne sont pas connus → « Non précisé » ;
 *   - scenarioThresholds : valeurs de départ du scénario « Et si ? », des paramètres et pas des normes.
 */

/** Niveaux de vigilance, du plus favorable au plus critique. */
export const LEVELS = ["normal", "watch", "alert"];

export const LEVEL_INFO = {
  normal: { label: "Normal", rule: "Taux au-dessus du seuil de vigilance" },
  watch: { label: "Vigilance", rule: "Taux entre le seuil d'alerte et le seuil de vigilance" },
  alert: { label: "Alerte", rule: "Taux sous le seuil d'alerte" },
};

/** Bornes des réglages du scénario. */
export const THRESHOLD_RANGE = { min: 5, max: 95, step: 1, minGap: 5 };
export const ADJUSTMENT_RANGE = { min: -15, max: 15, step: 1 };

/**
 * Recommandations types par niveau.
 * Ce sont des pistes de gestion génériques, à valider par le gestionnaire de l'eau,
 * pas des consignes officielles.
 */
export const RECOMMENDATIONS = {
  normal: {
    title: "Suivi habituel",
    actions: ["Poursuivre le suivi quotidien des relevés.", "Vérifier la tendance à chaque nouvelle prévision."],
  },
  watch: {
    title: "Surveiller et préparer",
    actions: [
      "Renforcer le suivi de la réserve et des lâchers.",
      "Préparer un plan de restriction progressive avec les usagers.",
      "Informer les services concernés de la tendance.",
    ],
  },
  alert: {
    title: "Agir sur la gestion de l'eau",
    actions: [
      "Prioriser l'alimentation en eau potable.",
      "Appliquer le plan de restriction prévu pour les autres usages.",
      "Informer les usagers et suivre l'évolution chaque jour.",
    ],
  },
};

/** Nature des données affichées : chaque jeu de données déclare la sienne. */
export const DATA_KINDS = {
  real: "Mesures issues des fichiers officiels data.gov.ma",
  prediction: "Valeurs calculées par le modèle Spark MLlib entraîné",
  illustrative: "Valeurs de démonstration, ni mesurées ni prévues par le modèle",
};
