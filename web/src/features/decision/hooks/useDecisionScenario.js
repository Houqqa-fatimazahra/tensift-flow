import { useCallback, useMemo, useState } from "react";

import { THRESHOLD_RANGE } from "../model/contract.js";
import { buildMatrix, normalizeThresholds, summarize } from "../model/rules.js";

/**
 * État du scénario « Et si ? » et valeurs dérivées (matrice, synthèse, barrage sélectionné).
 *
 * @param {{ dams: object[], horizonLabels: string[], scenarioThresholds: { watch: number, alert: number } }} input
 *   adaptateur toDecisionInput ; scenarioThresholds = valeurs de départ du « Et si ? »
 */
export function useDecisionScenario(input) {
  const initial = input.scenarioThresholds;
  const [thresholds, setThresholdsState] = useState(initial);
  const [adjustment, setAdjustment] = useState(0);
  const [selectedId, setSelectedId] = useState(null);

  // Chaque modification passe par la normalisation : l'alerte reste toujours sous la vigilance.
  const setThreshold = useCallback((key, value) => {
    setThresholdsState((current) => normalizeThresholds({ ...current, [key]: value }, THRESHOLD_RANGE));
  }, []);

  const reset = useCallback(() => {
    setThresholdsState(initial);
    setAdjustment(0);
  }, [initial]);

  const matrix = useMemo(() => buildMatrix(input, thresholds, adjustment), [input, thresholds, adjustment]);
  const summary = useMemo(() => summarize(matrix), [matrix]);
  const selected = matrix.rows.find((row) => row.id === selectedId) ?? null;

  const isModified =
    thresholds.watch !== initial.watch || thresholds.alert !== initial.alert || adjustment !== 0;

  return {
    thresholds,
    adjustment,
    setThreshold,
    setAdjustment,
    reset,
    isModified,
    matrix,
    summary,
    selected,
    select: setSelectedId,
  };
}
