/**
 * Les 6 étapes du pipeline Machine Learning, décrites comme le modèle réel (étapes M1 à M3).
 * Les compteurs sont calculés depuis les données d'entrée ; modèle retenu, métriques et prévisions viennent
 * du service MLlib et restent « Non précisé » sans modèle enregistré.
 */

import { NOT_SPECIFIED } from "../../../lib/format.js";
import { FEATURES, TARGET } from "./contract.js";
import { buildFeatureRows } from "./features.js";
import { ML_SNIPPETS } from "./snippets.js";
import { temporalSplit } from "./split.js";

const FEATURE_COLUMNS = [
  { key: "date", label: "date", type: "date" },
  { key: "barrage_id", label: "barrage_id", type: "text" },
  { key: "taux_pct", label: "taux_pct", type: "number" },
  { key: "variation_1j_pts", label: "variation_1j_pts", type: "number" },
  { key: "variation_3j_pts", label: "variation_3j_pts", type: "number" },
  { key: "variation_7j_pts", label: "variation_7j_pts", type: "number" },
  { key: "ecart_moyenne_7j_pts", label: "ecart_moyenne_7j_pts", type: "number" },
  { key: "label", label: `cible_taux_pct (J+${TARGET.demoHorizonDays})`, type: "number" },
];

/**
 * @param {{ cleanRows: object[], schema: object[], calendar: string[] }} input
 *   cleanRows : table propre (sortie du module Spark SQL)
 *   schema    : schéma de cette table (contrat de données du module Spark SQL)
 *   calendar  : jours couverts par le jeu de données
 * @param {number} trainRatio part d'entraînement choisie
 * @param {{ trained: boolean, chosenModel: string|null, horizonDays: number|null, trainedAt: string|null }} model
 *   état du modèle (adaptateur toModelStatus)
 * @param {number} predictionCount nombre de prévisions renvoyées par le service
 */
export function buildMlSteps(input, trainRatio, model, predictionCount) {
  const { cleanRows, schema, calendar } = input;
  const horizon = model.horizonDays ?? TARGET.demoHorizonDays;
  const featureTable = buildFeatureRows(cleanRows, horizon);
  // Comme le modèle réel : découpage sur les jours exploitables, avec purge de l'horizon.
  const usableDays = [...new Set(featureTable.rows.filter((row) => row.usable).map((row) => row.date))].sort();
  const split = temporalSplit(usableDays, trainRatio, horizon);
  const dams = new Set(cleanRows.map((row) => row.barrage_id));

  return [
    {
      id: "input",
      kind: "table",
      title: "Données d'entrée",
      summary: "Le modèle part de la table propre produite par Spark SQL : une ligne par jour et par barrage.",
      explanation: [
        "Les relevés rejetés par la table propre sont exclus ; les relevés « à vérifier » sont gardés.",
        "Les dates et les types sont fixés par le contrat de données.",
        "Le modèle n'utilise jamais les fichiers bruts directement.",
      ],
      code: ML_SNIPPETS.input,
      table: {
        caption: "releves_propres",
        columns: schema.map(({ key, label, sparkType }) => ({
          key,
          label,
          type: sparkType === "DOUBLE" ? "number" : sparkType === "DATE" ? "date" : "text",
        })),
        rows: cleanRows,
      },
      stats: [
        { label: "Lignes propres", value: cleanRows.length },
        { label: "Barrages", value: dams.size },
        { label: "Colonnes", value: schema.length },
      ],
    },
    {
      id: "features",
      kind: "features",
      title: "Features",
      summary: "Chaque ligne est décrite par des variables que le modèle sait lire : les features.",
      explanation: [
        "Chaque décalage vise la date exacte (J − 1, J − 3, J − 7) du même barrage, pas « la ligne précédente ».",
        "Une valeur absente reste NULL : on ne comble jamais un trou par une valeur inventée.",
        `Cible : le taux du même barrage à J+${horizon}. Il faut 8 jours consécutifs d'historique.`,
      ],
      code: ML_SNIPPETS.features,
      catalog: FEATURES,
      target: TARGET,
      table: {
        caption: "features",
        columns: FEATURE_COLUMNS,
        rows: featureTable.rows,
        rowState: (row) => (row.usable ? null : "removed"),
        cellState: (row, key) => (key === "label" && row.label !== null ? "changed" : null),
      },
      stats: [
        { label: "Features", value: FEATURES.length },
        { label: "Lignes exploitables", value: featureTable.usableCount },
        { label: "Lignes écartées", value: featureTable.rows.length - featureTable.usableCount },
      ],
    },
    {
      id: "training",
      kind: "pipeline",
      title: "Entraînement",
      summary: "Un Pipeline Spark ML enchaîne la préparation des features et le modèle de régression.",
      explanation: [
        "La mise en forme (indexation, encodage, assemblage) et la régression sont enregistrées ensemble, par version.",
        "Le service de prédiction les relit sans réentraîner et les applique aux relevés du flux.",
        "LinearRegression est retenu : simple et explicable, adapté à 420 lignes d'entraînement.",
      ],
      code: ML_SNIPPETS.pipeline,
      stats: [
        { label: "Étapes du pipeline", value: 4 },
        { label: "Modèles candidats", value: 3 },
        { label: "Modèle retenu", value: model.chosenModel ?? NOT_SPECIFIED },
      ],
    },
    {
      id: "validation",
      kind: "split",
      title: "Validation temporelle",
      summary: "On apprend sur le passé et on vérifie sur la suite, comme dans la réalité.",
      explanation: [
        "Pas de découpage aléatoire : des jours futurs dans l'entraînement fausseraient l'évaluation.",
        "La coupure est une date : tout ce qui la précède entraîne, tout ce qui la suit teste.",
        "Le modèle enregistré utilise 75 % des jours exploitables ; les jours dont la cible tombe dans le test sont retirés.",
      ],
      code: ML_SNIPPETS.split,
      split,
      calendarDays: usableDays.length,
      stats: [
        { label: "Jours exploitables", value: usableDays.length },
        { label: "Jours d'entraînement", value: split.train?.days ?? 0 },
        { label: "Jours de test", value: split.test?.days ?? 0 },
      ],
    },
    {
      id: "metrics",
      kind: "metrics",
      title: "Métriques",
      summary: "Sur la période de test, on mesure l'écart entre le taux réel et le taux prévu.",
      explanation: [
        "Trois métriques complémentaires : RMSE, MAE et R².",
        "Le modèle doit faire mieux que la référence naïve « demain = aujourd'hui ».",
        model.trained ? "Valeurs calculées par Spark sur la période de test (docs/mllib_resultats.json)." : "Aucune valeur n'est affichée tant qu'aucun modèle n'est enregistré.",
      ],
      code: ML_SNIPPETS.metrics,
      stats: [
        { label: "État du modèle", value: model.trained ? "Entraîné" : "Non entraîné" },
        { label: "Métriques", value: 3 },
        { label: "Date d'entraînement", value: model.trainedAt ?? NOT_SPECIFIED },
      ],
    },
    {
      id: "forecast",
      kind: "forecast",
      title: "Prévisions",
      summary: "Le dernier modèle enregistré est appliqué aux derniers relevés écrits par le flux.",
      explanation: [
        "Les relevés passent par les mêmes features que pendant l'entraînement.",
        "Un barrage sans 8 jours consécutifs d'historique n'est pas prévu : rien n'est estimé à sa place.",
        model.trained ? "Les prévisions affichées viennent du modèle enregistré ; l'étape Décision les utilise." : "La table reste vide tant qu'aucun modèle n'est enregistré.",
      ],
      code: ML_SNIPPETS.forecast,
      stats: [
        { label: "Horizon", value: model.horizonDays ? `${model.horizonDays} j` : NOT_SPECIFIED },
        { label: "Prévisions produites", value: predictionCount },
        { label: "Modèle utilisé", value: model.chosenModel ?? NOT_SPECIFIED },
      ],
    },
  ];
}
