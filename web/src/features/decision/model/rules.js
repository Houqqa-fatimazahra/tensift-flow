/**
 * Règles de décision, en fonctions pures (sans React).
 * Toutes les valeurs affichées par le module sont dérivées ici des données et des seuils reçus.
 */

import { LEVELS } from "./contract.js";

const clampRate = (value) => Math.min(100, Math.max(0, value));
const round1 = (value) => Math.round(value * 10) / 10;

/**
 * Niveau d'un taux de remplissage selon les seuils.
 * @param {number} rate taux en %
 * @param {{ watch: number, alert: number }} thresholds seuils en % (alert < watch)
 * @returns {"normal"|"watch"|"alert"}
 */
export function classify(rate, thresholds) {
  if (rate < thresholds.alert) return "alert";
  if (rate < thresholds.watch) return "watch";
  return "normal";
}

/** Niveau le plus critique d'une liste. */
export function worstLevel(levels) {
  return levels.reduce((worst, level) => (LEVELS.indexOf(level) > LEVELS.indexOf(worst) ? level : worst), "normal");
}

/**
 * Garantit des seuils cohérents : alerte strictement sous la vigilance, avec un écart minimal.
 * @returns {{ watch: number, alert: number }}
 */
export function normalizeThresholds({ watch, alert }, { min, max, minGap }) {
  const safeWatch = Math.min(max, Math.max(min + minGap, watch));
  const safeAlert = Math.min(safeWatch - minGap, Math.max(min, alert));
  return { watch: safeWatch, alert: safeAlert };
}

/**
 * Construit la matrice barrage × période.
 * La première colonne est le taux actuel ; les suivantes, les taux prévus, décalés de `adjustment` points
 * (scénario « Et si la réserve évoluait moins bien / mieux que prévu »).
 *
 * @param {{ dams: object[], horizonLabels: string[] }} input
 * @param {{ watch: number, alert: number }} thresholds
 * @param {number} adjustment écart en points de % appliqué aux seuls taux prévus
 */
export function buildMatrix(input, thresholds, adjustment) {
  const periods = ["Aujourd'hui", ...input.horizonLabels];

  const rows = input.dams.map((dam) => {
    const rates = [dam.taux_actuel, ...dam.taux_prevus.map((rate) => clampRate(round1(rate + adjustment)))];
    const cells = rates.map((rate, index) => ({
      period: periods[index],
      rate,
      level: classify(rate, thresholds),
      forecast: index > 0,
    }));
    const firstCrossing = cells.find((cell) => cell.forecast && cell.level !== "normal" && cells[0].level === "normal");

    return {
      ...dam,
      cells,
      current: cells[0],
      worst: worstLevel(cells.map((cell) => cell.level)),
      minForecast: Math.min(...cells.slice(1).map((cell) => cell.rate)),
      // Première période prévue où un barrage aujourd'hui « normal » franchit un seuil.
      firstCrossing: firstCrossing ? firstCrossing.period : null,
    };
  });

  return { periods, rows };
}

/**
 * Synthèse pour le panneau récapitulatif.
 * Le taux du bassin est pondéré par la capacité (réserve totale ÷ capacité totale).
 */
export function summarize(matrix) {
  const countBy = (pick) =>
    Object.fromEntries(LEVELS.map((level) => [level, matrix.rows.filter((row) => pick(row) === level).length]));

  const capacity = matrix.rows.reduce((sum, row) => sum + row.capacite_mm3, 0);
  const reserve = matrix.rows.reduce((sum, row) => sum + (row.current.rate / 100) * row.capacite_mm3, 0);

  const priorities = [...matrix.rows]
    .filter((row) => row.worst !== "normal")
    .sort((a, b) => LEVELS.indexOf(b.worst) - LEVELS.indexOf(a.worst) || a.minForecast - b.minForecast);

  return {
    now: countBy((row) => row.current.level),
    horizon: countBy((row) => row.worst),
    basinRate: capacity === 0 ? null : round1((reserve / capacity) * 100),
    priorities,
    newCrossings: matrix.rows.filter((row) => row.firstCrossing),
  };
}
