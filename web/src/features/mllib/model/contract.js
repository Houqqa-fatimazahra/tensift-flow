/**
 * Contrat du module MLlib : variables d'entrée, cible, modèles candidats, métriques, sortie.
 *
 * RÈGLE : aucun résultat n'est écrit ici. L'état du modèle (entraîné ou non, modèle retenu, horizon,
 * métriques) vient du service MLlib (GET /mllib/modele, adaptateur toModelStatus).
 * Sans modèle enregistré, ces valeurs sont null et s'affichent « Non précisé ».
 * Les descriptions ci-dessous sont celles du modèle réel (docs/MLLIB.md, étapes M1 à M3).
 */

/**
 * Variables d'entrée (features) du modèle réel (étape M1, backend/tensift/ml/features.py), calculées depuis la
 * table propre. Elles n'utilisent que le jour J et des jours passés du même barrage, à la date exacte.
 */
export const FEATURES = [
  {
    id: "barrage_vecteur",
    label: "barrage_vecteur",
    description: "Le barrage, en vecteur one-hot (4 composantes ; Yacoub El Mansour sert de référence).",
    spark: "StringIndexerModel (référentiel) + OneHotEncoder",
    kind: "encoded",
  },
  {
    id: "taux_pct",
    label: "taux_pct",
    description: "Taux de remplissage du jour J : le point de départ de la prévision.",
    spark: "Colonne de releves_propres",
    kind: "direct",
  },
  {
    id: "variation_1j_pts",
    label: "variation_1j_pts",
    description: "Écart avec la veille, en points de taux. NULL si la veille manque.",
    spark: "taux(J) − taux(J−1), jour exact",
    kind: "computed",
  },
  {
    id: "variation_3j_pts",
    label: "variation_3j_pts",
    description: "Écart avec trois jours plus tôt, en points de taux.",
    spark: "taux(J) − taux(J−3), jour exact",
    kind: "computed",
  },
  {
    id: "variation_7j_pts",
    label: "variation_7j_pts",
    description: "Écart avec une semaine plus tôt, en points de taux.",
    spark: "taux(J) − taux(J−7), jour exact",
    kind: "computed",
  },
  {
    id: "ecart_moyenne_7j_pts",
    label: "ecart_moyenne_7j_pts",
    description: "Écart du jour à la moyenne des 7 derniers jours (7 jours consécutifs exigés).",
    spark: "taux(J) − moyenne(taux, J−6 … J)",
    kind: "computed",
  },
  {
    id: "saison",
    label: "saison_sin, saison_cos",
    description: "Position dans l'année, en sinus et cosinus du jour de l'année.",
    spark: "sin / cos(2π · dayofyear(date) ÷ 365,25)",
    kind: "computed",
  },
];

/**
 * Cible (label) : le taux de remplissage du même barrage à J + horizon (cible_taux_pct).
 * Le modèle apprend la variation (cible − taux du jour) ; le taux prévu vaut taux du jour + variation prévue.
 * L'horizon est celui du modèle enregistré : 1 jour.
 */
export const TARGET = {
  id: "label",
  label: "cible_taux_pct",
  description: "Taux de remplissage du même barrage à J + 1.",
  demoHorizonDays: 1,
};

/** Modèles de régression de Spark MLlib envisagés. LinearRegression est retenu (étape M2). */
export const MODEL_CANDIDATES = [
  {
    id: "LinearRegression",
    label: "LinearRegression",
    strength: "Simple et lisible : chaque variable a un poids interprétable.",
    limit: "Ne capte que des relations linéaires.",
  },
  {
    id: "RandomForestRegressor",
    label: "RandomForestRegressor",
    strength: "Capte des effets non linéaires, robuste aux valeurs atypiques.",
    limit: "Moins lisible ; demande assez de données pour bien généraliser.",
  },
  {
    id: "GBTRegressor",
    label: "GBTRegressor",
    strength: "Souvent le plus précis sur des données tabulaires.",
    limit: "Plus long à entraîner, réglages plus sensibles.",
  },
];

/** Métriques d'évaluation (RegressionEvaluator), en points de taux. Valeurs : état du modèle (model.metrics). */
export const METRICS = [
  {
    id: "rmse",
    label: "RMSE",
    name: "Erreur quadratique moyenne",
    formula: "√( moyenne( (réel − prévu)² ) )",
    reading: "En points de taux. Plus elle est basse, mieux c'est. Pénalise fortement les grosses erreurs.",
  },
  {
    id: "mae",
    label: "MAE",
    name: "Erreur absolue moyenne",
    formula: "moyenne( |réel − prévu| )",
    reading: "En points de taux. Plus elle est basse, mieux c'est. L'écart moyen, facile à expliquer.",
  },
  {
    id: "r2",
    label: "R²",
    name: "Coefficient de détermination de la variation",
    formula: "1 − Σ(variation réelle − prévue)² ÷ Σ(variation réelle − moyenne)²",
    reading: "Sans unité. Part de la variation quotidienne du taux expliquée ; 0 = pas mieux que la variation moyenne.",
  },
];

/**
 * Référence naïve à battre : « le taux de demain = celui d'aujourd'hui ».
 * Un modèle qui ne fait pas mieux qu'elle n'apporte rien. Ses métriques viennent de model.baseline.
 */
export const BASELINE = {
  label: "Référence naïve",
  rule: "Taux prévu = taux du dernier jour connu",
};

/** Prévisions du service de prédiction (GET /mllib/previsions) : dernier modèle, derniers relevés du flux. */
export const PREDICTION_SCHEMA = [
  { key: "date_reference", label: "date_reference", type: "date" },
  { key: "barrage_id", label: "barrage_id", type: "text" },
  { key: "horizon_j", label: "horizon_j", type: "integer" },
  { key: "date_prevue", label: "date_prevue", type: "date" },
  { key: "taux_actuel_pct", label: "taux_actuel_pct", type: "number" },
  { key: "taux_prevu_pct", label: "taux_prevu_pct", type: "number" },
  { key: "modele", label: "modele", type: "text" },
];

/** Parts d'entraînement proposées pour la validation temporelle. Le modèle enregistré utilise 75 % (étape M2). */
export const TRAIN_RATIOS = [0.7, 0.75, 0.8, 0.9];
export const DEFAULT_TRAIN_RATIO = 0.75;
