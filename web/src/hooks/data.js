/**
 * HOOKS DE DONNÉES : la seule porte d'entrée des modules vers les données.
 * Chacun renvoie { data, error, loading, reload } (voir useResource).
 */

import { useCallback } from "react";

import {
  barragesService,
  decisionService,
  mesuresService,
  mllibService,
  pipelineService,
  sqlService,
  streamingService,
  systemService,
} from "../services/index.js";
import { useResource } from "./useResource.js";

/* Référentiel et mesures */
export const useBarrages = () => useResource(barragesService.list);

/** @param {string} [barrageId] filtre facultatif sur un barrage */
export function useMeasures(barrageId) {
  const fetcher = useCallback((options) => mesuresService.list({ ...options, barrageId }), [barrageId]);
  return useResource(fetcher);
}

/* Streaming */
export const useStreamSource = () => useResource(streamingService.source);
export const useStreamStatus = ({ pollMs } = {}) => useResource(streamingService.status, { pollMs });

/* Spark SQL */
export const useSqlExtract = () => useResource(sqlService.extract);
/** @param {{ pollMs?: number }} [options] pollMs : suivre les agrégats pendant que le flux les écrit */
export const useBasinDaily = ({ pollMs } = {}) => useResource(sqlService.basinDaily, { pollMs });

/* MLlib */
export const useMlInput = () => useResource(mllibService.input);
export const useModelStatus = () => useResource(mllibService.model);
export const usePredictions = () => useResource(mllibService.predictions);

/* Décision */
export const useDecisionInput = () => useResource(decisionService.input);

/* Pipeline */
export const usePipelineStatus = ({ pollMs } = {}) => useResource(pipelineService.status, { pollMs });

/* Système */
export const useBackendHealth = ({ pollMs } = {}) => useResource(systemService.health, { pollMs });
