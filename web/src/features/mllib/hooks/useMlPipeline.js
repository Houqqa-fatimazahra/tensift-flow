import { useCallback, useMemo, useState } from "react";

import { DEFAULT_TRAIN_RATIO } from "../model/contract.js";
import { buildMlSteps } from "../model/steps.js";

/**
 * Construit les étapes du pipeline ML et gère la navigation et la part d'entraînement.
 *
 * @param {{ cleanRows: object[], schema: object[], calendar: string[] }} input adaptateur toMlInput
 * @param {object} model état du modèle (adaptateur toModelStatus)
 * @param {number} predictionCount nombre de prévisions disponibles
 */
export function useMlPipeline(input, model, predictionCount) {
  const [trainRatio, setTrainRatio] = useState(DEFAULT_TRAIN_RATIO);
  const steps = useMemo(
    () => buildMlSteps(input, trainRatio, model, predictionCount),
    [input, trainRatio, model, predictionCount],
  );

  const [index, setIndex] = useState(0);
  const [furthest, setFurthest] = useState(0);

  const goTo = useCallback(
    (target) => {
      const bounded = Math.max(0, Math.min(steps.length - 1, target));
      setIndex(bounded);
      setFurthest((current) => Math.max(current, bounded));
    },
    [steps.length],
  );

  return {
    steps,
    index,
    step: steps[index],
    isFirst: index === 0,
    isLast: index === steps.length - 1,
    visitedAll: furthest === steps.length - 1,
    trainRatio,
    setTrainRatio,
    goTo,
    next: () => goTo(index + 1),
    previous: () => goTo(index - 1),
  };
}
