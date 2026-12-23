import { BATCH_PHASES, STREAM_STATUS } from "./constants.js";

/** Étapes du rail non concernées par le streaming : elles restent éteintes. */
const DOWNSTREAM_STEPS = ["mllib", "application", "decision"];

/** À partir de cette vitesse, les phases défilent trop vite pour être suivies une à une. */
const FAST_SPEED = 5;

function withDownstreamIdle(statuses) {
  for (const step of DOWNSTREAM_STEPS) statuses[step] = "idle";
  return statuses;
}

/**
 * Traduit l'état du flux en voyants du rail du pipeline.
 * - Lecture : Collecte → Streaming → Spark SQL s'allument au rythme des phases du batch.
 * - Vitesse rapide : les trois étapes restent allumées ensemble (évite le clignotement).
 * - Pause : l'étape en cours passe en « pause ».
 *
 * @returns {Record<string, "idle"|"active"|"done"|"paused"> | null} null : le rail n'affiche aucun état
 */
export function toPipelineStatuses(status, phaseIndex, speed) {
  if (status === STREAM_STATUS.IDLE) return null;

  const statuses = {};

  if (status === STREAM_STATUS.FINISHED) {
    for (const step of BATCH_PHASES) statuses[step] = "done";
    return withDownstreamIdle(statuses);
  }

  if (status === STREAM_STATUS.STOPPED) {
    for (const step of BATCH_PHASES) statuses[step] = "idle";
    return withDownstreamIdle(statuses);
  }

  BATCH_PHASES.forEach((step, index) => {
    if (status === STREAM_STATUS.PLAYING && speed >= FAST_SPEED) statuses[step] = "active";
    else if (index < phaseIndex) statuses[step] = "done";
    else if (index === phaseIndex) statuses[step] = status === STREAM_STATUS.PAUSED ? "paused" : "active";
    else statuses[step] = "idle";
  });

  return withDownstreamIdle(statuses);
}
