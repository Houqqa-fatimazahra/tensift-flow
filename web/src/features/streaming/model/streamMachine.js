/**
 * Logique du flux simulé : fonctions pures, sans React ni DOM.
 * Elles peuvent être testées seules ; le flux réel (liveView.js) produit la même vue à partir du backend Spark.
 *
 * Cycle de vie :
 *   idle ──PLAY──▶ playing ──PAUSE──▶ paused ──RESUME──▶ playing
 *                     │                  │
 *                     └──────STOP────────┴──▶ stopped ──PLAY──▶ playing (reprise au checkpoint)
 *   playing ──(dernier batch terminé)──▶ finished
 *   RESTART depuis n'importe quel état ──▶ playing, au premier batch
 */

import { BATCH_PHASES, DAYS_PER_BATCH, SPEEDS, STREAM_STATUS } from "./constants.js";

/**
 * Découpe les journées en micro-batchs.
 * @param {{ date: string, rows: number }[]} days
 * @returns {{ id: number, days: { date: string, rows: number }[], rows: number }[]}
 */
export function buildBatches(days, daysPerBatch = DAYS_PER_BATCH) {
  const batches = [];
  for (let i = 0; i < days.length; i += daysPerBatch) {
    const batchDays = days.slice(i, i + daysPerBatch);
    batches.push({
      id: batches.length + 1, // numérotation affichée, comme le batchId de Spark (+1)
      days: batchDays,
      rows: batchDays.reduce((sum, day) => sum + day.rows, 0),
    });
  }
  return batches;
}

/** État initial du flux. */
export function createInitialState(speed = SPEEDS[0]) {
  return {
    status: STREAM_STATUS.IDLE,
    speed,
    batchIndex: 0, // batch en cours (ou prochain à traiter)
    phase: 0, // phase du batch en cours, indice dans BATCH_PHASES
    completedBatches: 0, // équivalent du checkpoint : batchs entièrement traités
  };
}

/**
 * Réducteur du flux.
 * @param {ReturnType<typeof createInitialState>} state
 * @param {{ type: string, speed?: number, totalBatches?: number }} action
 */
export function streamReducer(state, action) {
  switch (action.type) {
    case "PLAY": {
      if (state.status === STREAM_STATUS.PLAYING || state.status === STREAM_STATUS.FINISHED) return state;
      // Après un arrêt, le batch interrompu est rejoué en entier (reprise au checkpoint).
      const fromCheckpoint = state.status === STREAM_STATUS.STOPPED;
      return {
        ...state,
        status: STREAM_STATUS.PLAYING,
        batchIndex: fromCheckpoint ? state.completedBatches : state.batchIndex,
        phase: fromCheckpoint ? 0 : state.phase,
      };
    }

    case "PAUSE":
      return state.status === STREAM_STATUS.PLAYING ? { ...state, status: STREAM_STATUS.PAUSED } : state;

    case "RESUME":
      return state.status === STREAM_STATUS.PAUSED ? { ...state, status: STREAM_STATUS.PLAYING } : state;

    case "STOP":
      if (state.status !== STREAM_STATUS.PLAYING && state.status !== STREAM_STATUS.PAUSED) return state;
      return { ...state, status: STREAM_STATUS.STOPPED, phase: 0, batchIndex: state.completedBatches };

    case "RESTART":
      return { ...createInitialState(state.speed), status: STREAM_STATUS.PLAYING };

    case "SET_SPEED":
      return SPEEDS.includes(action.speed) ? { ...state, speed: action.speed } : state;

    case "TICK": {
      if (state.status !== STREAM_STATUS.PLAYING) return state;

      // Le batch avance d'une phase (Collecte → Streaming → Spark SQL).
      if (state.phase < BATCH_PHASES.length - 1) return { ...state, phase: state.phase + 1 };

      // Dernière phase terminée : le batch est validé.
      const completedBatches = state.completedBatches + 1;
      if (completedBatches >= action.totalBatches) {
        return { ...state, status: STREAM_STATUS.FINISHED, completedBatches, batchIndex: completedBatches - 1 };
      }
      return { ...state, completedBatches, batchIndex: completedBatches, phase: 0 };
    }

    default:
      return state;
  }
}

/**
 * Valeurs dérivées affichées par l'interface. Aucune n'est inventée :
 * tout est calculé à partir des batchs de la source et de l'état.
 */
export function selectStreamView(state, batches) {
  const totalBatches = batches.length;
  const totalRows = batches.reduce((sum, batch) => sum + batch.rows, 0);
  const completed = batches.slice(0, state.completedBatches);
  const rowsProcessed = completed.reduce((sum, batch) => sum + batch.rows, 0);

  const isRunning = state.status === STREAM_STATUS.PLAYING || state.status === STREAM_STATUS.PAUSED;
  const currentBatch = isRunning ? batches[state.batchIndex] ?? null : null;
  const lastBatch = completed.at(-1) ?? null;

  return {
    status: state.status,
    speed: state.speed,
    phase: isRunning ? BATCH_PHASES[state.phase] : null,
    phaseIndex: isRunning ? state.phase : null,
    currentBatch,
    completedBatches: state.completedBatches,
    totalBatches,
    rowsProcessed,
    totalRows,
    progress: totalBatches === 0 ? 0 : state.completedBatches / totalBatches,
    lastProcessedDay: lastBatch ? lastBatch.days.at(-1).date : null,
  };
}

/** Durée d'une phase selon la vitesse choisie. */
export function phaseDurationMs(batchDurationMs, speed) {
  return batchDurationMs / BATCH_PHASES.length / speed;
}
