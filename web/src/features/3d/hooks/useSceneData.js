import { useBarrages, useMeasures, usePipelineStatus, useStreamSource, useStreamStatus } from "../../../hooks/data.js";
import { toBasinInput, toFactoryInput, toTunnelInput } from "../scenes/inputs.js";

/**
 * Données de chaque scène, chargées par les hooks de la couche de données (services existants).
 * Chaque hook renvoie :
 *   resources : ressources à passer à ResourceState (chargement / erreur / vide uniformes)
 *   toInput   : combine leurs données en entrée de scène
 *   isEmpty   : vrai s'il n'y a rien à montrer
 */

function useBasinData() {
  const barrages = useBarrages();
  const measures = useMeasures();
  return {
    resources: [barrages, measures],
    toInput: toBasinInput,
    isEmpty: (b) => b.items.length === 0,
    emptyMessage: "Le référentiel ne contient aucun barrage.",
  };
}

function useTunnelData() {
  const source = useStreamSource();
  const status = useStreamStatus();
  return {
    resources: [source, status],
    toInput: toTunnelInput,
    isEmpty: (s) => s.days.length === 0,
    emptyMessage: "Aucune journée à faire entrer dans le tunnel.",
  };
}

function useFactoryData() {
  const pipeline = usePipelineStatus({ pollMs: 10_000 });
  const barrages = useBarrages();
  return {
    resources: [pipeline, barrages],
    toInput: toFactoryInput,
    isEmpty: (_, b) => b.items.length === 0,
    emptyMessage: "Aucun barrage : pas de tâche à répartir.",
  };
}

/** Hook de données de chaque scène, par identifiant. */
export const SCENE_DATA_HOOKS = {
  basin: useBasinData,
  tunnel: useTunnelData,
  factory: useFactoryData,
};
