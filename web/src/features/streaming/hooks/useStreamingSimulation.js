import { useEffect, useMemo, useReducer } from "react";

import { BATCH_DURATION_MS, STREAM_STATUS } from "../model/constants.js";
import {
  buildBatches,
  createInitialState,
  phaseDurationMs,
  selectStreamView,
  streamReducer,
} from "../model/streamMachine.js";

/**
 * Pilote la simulation du flux : état, horloge et commandes du lecteur.
 *
 * @param {{ days: { date: string, rows: number }[] }} source journées à rejouer (adaptateur toStreamSource)
 * @param {boolean} [active=true] faux quand le module n'est pas à l'écran : l'horloge est suspendue
 *   (l'état « en lecture » est conservé et la lecture reprend au retour), ce qui évite des rendus inutiles
 * @returns {{
 *   view: ReturnType<typeof selectStreamView>,
 *   timeline: { processed: number, current: number[], total: number },
 *   controls: { play, pause, resume, stop, restart, setSpeed },
 * }}
 */
export function useStreamingSimulation(source, active = true) {
  const batches = useMemo(() => buildBatches(source.days), [source]);
  const [state, dispatch] = useReducer(streamReducer, undefined, () => createInitialState());

  // Horloge : une impulsion par phase, tant que le flux est en lecture.
  useEffect(() => {
    if (state.status !== STREAM_STATUS.PLAYING || !active) return undefined;
    const id = setInterval(
      () => dispatch({ type: "TICK", totalBatches: batches.length }),
      phaseDurationMs(BATCH_DURATION_MS, state.speed),
    );
    return () => clearInterval(id);
  }, [state.status, state.speed, batches.length, active]);

  const view = useMemo(() => selectStreamView(state, batches), [state, batches]);

  // Position de chaque journée sur la frise : traitée, en cours, ou à venir.
  const timeline = useMemo(() => {
    const processed = batches
      .slice(0, state.completedBatches)
      .reduce((count, batch) => count + batch.days.length, 0);
    const current = view.currentBatch ? view.currentBatch.days.map((_, i) => processed + i) : [];
    return { processed, current, total: source.days.length };
  }, [batches, state.completedBatches, view.currentBatch, source.days.length]);

  const controls = useMemo(
    () => ({
      play: () => dispatch({ type: "PLAY" }),
      pause: () => dispatch({ type: "PAUSE" }),
      resume: () => dispatch({ type: "RESUME" }),
      stop: () => dispatch({ type: "STOP" }),
      restart: () => dispatch({ type: "RESTART" }),
      setSpeed: (speed) => dispatch({ type: "SET_SPEED", speed }),
    }),
    [],
  );

  return { view, timeline, controls };
}
