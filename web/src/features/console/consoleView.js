/**
 * Vue de la Console, construite à partir des données de la couche d'accès (fonction pure).
 * La Console affiche ainsi les MÊMES barrages et les MÊMES niveaux que le module Décision.
 */

import { classify } from "../decision/model/rules.js";
import { RECOMMENDATIONS } from "../decision/model/contract.js";

export const TREND_LABELS = {
  up: "En hausse",
  stable: "Stable",
  down: "En baisse",
};

/** Tendance d'après le premier taux prévu : écart de moins d'un point = stable. */
function trendOf(current, next) {
  if (next === undefined) return "stable";
  if (next - current >= 1) return "up";
  if (current - next >= 1) return "down";
  return "stable";
}

/**
 * @param {object} decision adaptateur toDecisionInput
 * @returns {{ id, name, fillRate, trend, level, recommendation }[]}
 *   level est calculé avec les seuils du scénario (paramétrables), faute de seuils officiels.
 */
export function toConsoleDams(decision) {
  const thresholds =
    decision.officialThresholds.watch !== null && decision.officialThresholds.alert !== null
      ? decision.officialThresholds
      : decision.scenarioThresholds;

  return decision.dams.map((dam) => {
    const level = classify(dam.taux_actuel, thresholds);
    return {
      id: dam.id,
      name: dam.name,
      fillRate: dam.taux_actuel,
      trend: trendOf(dam.taux_actuel, dam.taux_prevus[0]),
      level,
      recommendation: RECOMMENDATIONS[level],
    };
  });
}

/** Indique si les niveaux reposent sur les seuils officiels ou sur ceux du scénario. */
export function thresholdOrigin(decision) {
  return decision.officialThresholds.watch !== null && decision.officialThresholds.alert !== null ? "official" : "scenario";
}
