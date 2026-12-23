import { useCallback, useMemo, useState } from "react";

import { buildSteps } from "../model/steps.js";
import { runSqlPipeline, withSparkDaily } from "../model/transforms.js";

/**
 * Exécute les transformations sur la source et gère l'étape affichée.
 *
 * @param {{ dams: object[], files: object[], rawRows: object[] }} source extrait (adaptateur toSqlSource)
 * @param {object[]} [sparkDaily] lignes de la vue Spark SQL bassin_journalier (adaptateur toBasinDaily) :
 *   l'étape « Agrégations » les affiche à la place du calcul fait dans le navigateur
 * @returns {{
 *   steps: ReturnType<typeof buildSteps>,
 *   index: number, step: object, isFirst: boolean, isLast: boolean, visitedAll: boolean,
 *   goTo: (index: number) => void, next: () => void, previous: () => void,
 * }}
 */
export function useSqlPipeline(source, sparkDaily) {
  // Les transformations ne dépendent que des données reçues : calculées une seule fois.
  const steps = useMemo(() => buildSteps(withSparkDaily(runSqlPipeline(source), sparkDaily), source), [source, sparkDaily]);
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
    goTo,
    next: () => goTo(index + 1),
    previous: () => goTo(index - 1),
  };
}
