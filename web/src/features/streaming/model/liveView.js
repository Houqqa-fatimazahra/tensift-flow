/**
 * Flux RÉEL : état renvoyé par le backend (GET /streaming/status) → même vue que la simulation.
 * Fonctions pures, sans React : les composants du module (lecteur, frise, micro-batch, état) affichent
 * le flux réel exactement comme le flux simulé, sans modification.
 *
 * Correspondance des états :
 *   running → playing · paused → paused
 *   stopped sans aucun jour traité → idle · stopped avec tous les jours traités → finished · sinon → stopped
 * Tant qu'il tourne, le job Spark reste « en lecture » même après le dernier jour : il peut encore être arrêté.
 */

import { BATCH_PHASES, SPEEDS, STREAM_STATUS } from "./constants.js";

/** @param {ReturnType<typeof import("../../../adapters/index.js").toStreamStatus>} status */
export function toLiveStatus(status, totalBatches) {
  if (status.state === "running") return STREAM_STATUS.PLAYING;
  if (status.state === "paused") return STREAM_STATUS.PAUSED;
  const processed = Math.min(status.processedDays ?? 0, totalBatches);
  if (processed === 0) return STREAM_STATUS.IDLE;
  if (processed >= totalBatches) return STREAM_STATUS.FINISHED;
  return STREAM_STATUS.STOPPED;
}

/**
 * Vue du flux réel, au format de selectStreamView (model/streamMachine.js).
 *
 * - Batchs terminés : jours déjà présents dans les vues écrites par Spark (un jour par micro-batch).
 * - Micro-batch en cours : le jour suivant, tant que le flux tourne. Phase « Collecte » tant que son fichier
 *   n'est pas déposé dans le dossier d'arrivée, puis « Streaming » pendant que Spark le traite.
 *   Le backend ne publie pas de phase plus fine : rien n'est inventé au-delà.
 *
 * @param {object} status adaptateur toStreamStatus (backend Spark)
 * @param {{ id: number, days: { date: string, rows: number }[], rows: number }[]} batches buildBatches(source.days)
 */
export function selectLiveStreamView(status, batches) {
  const totalBatches = batches.length;
  const completedBatches = Math.min(status.processedDays ?? 0, totalBatches);
  const streamStatus = toLiveStatus(status, totalBatches);
  const isRunning = streamStatus === STREAM_STATUS.PLAYING || streamStatus === STREAM_STATUS.PAUSED;

  const currentBatch = isRunning && completedBatches < totalBatches ? batches[completedBatches] : null;
  const phaseIndex = currentBatch ? ((status.depositedFiles ?? 0) > completedBatches ? 1 : 0) : null;

  const totalRows = batches.reduce((sum, batch) => sum + batch.rows, 0);
  const rowsProcessed = batches.slice(0, completedBatches).reduce((sum, batch) => sum + batch.rows, 0);

  return {
    status: streamStatus,
    speed: SPEEDS.includes(status.speed) ? status.speed : SPEEDS[0],
    phase: phaseIndex === null ? null : BATCH_PHASES[phaseIndex],
    phaseIndex,
    currentBatch,
    completedBatches,
    totalBatches,
    rowsProcessed,
    totalRows,
    progress: totalBatches === 0 ? 0 : completedBatches / totalBatches,
    lastProcessedDay: status.lastReading ?? null,
  };
}

/** Position des journées sur la frise (même forme que dans useStreamingSimulation). */
export function liveTimeline(view, totalDays) {
  return {
    processed: view.completedBatches,
    current: view.currentBatch ? [view.completedBatches] : [],
    total: totalDays,
  };
}
