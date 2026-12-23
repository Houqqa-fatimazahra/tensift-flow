import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useStreamStatus } from "../../../hooks/data.js";
import { streamingService } from "../../../services/index.js";
import { STREAM_STATUS } from "../model/constants.js";
import { liveTimeline, selectLiveStreamView } from "../model/liveView.js";
import { buildBatches } from "../model/streamMachine.js";

/** Rafraîchissement de l'état du flux réel pendant que le module est à l'écran. */
export const LIVE_POLL_MS = 1000;

/**
 * Pilote le flux RÉEL : même interface que useStreamingSimulation ({ view, timeline, controls }),
 * mais l'état vient du backend (GET /streaming/status, interrogé chaque seconde) et chaque commande
 * du lecteur appelle l'API (POST /streaming/start, pause, resume, stop, speed, reset).
 *
 * @param {{ days: { date: string, rows: number }[] }} source journées à rejouer (adaptateur toStreamSource)
 * @param {boolean} [active=true] faux quand le module n'est pas à l'écran : plus de rafraîchissement
 * @returns {{ view, timeline, controls, status: object, error: string|null }}
 *   status : ressource de l'état du flux (pour l'affichage du chargement) ;
 *   error  : dernière erreur d'une commande ou du job Spark, sinon null
 */
export function useStreamingLive(source, active = true) {
  const batches = useMemo(() => buildBatches(source.days), [source]);
  const status = useStreamStatus({ pollMs: active ? LIVE_POLL_MS : 0 });

  // La réponse d'une commande est l'état du flux : affichée tout de suite, puis remplacée au rafraîchissement suivant.
  const [latest, setLatest] = useState(null);
  const [commandError, setCommandError] = useState(null);
  const busy = useRef(false);
  useEffect(() => {
    if (status.data) setLatest(status.data);
  }, [status.data]);

  const current = latest ?? status.data;
  const view = useMemo(() => (current ? selectLiveStreamView(current, batches) : null), [current, batches]);
  const timeline = useMemo(() => (view ? liveTimeline(view, source.days.length) : null), [view, source.days.length]);

  /** Exécute une commande (ou une suite de commandes) ; une seule à la fois. */
  const run = useCallback(
    async (...commands) => {
      if (busy.current) return;
      busy.current = true;
      setCommandError(null);
      try {
        for (const command of commands) setLatest(await command());
      } catch (error) {
        setCommandError(error.message);
      } finally {
        busy.current = false;
        status.reload();
      }
    },
    [status.reload],
  );

  const state = view?.status;
  const controls = useMemo(
    () => ({
      play: () => run(streamingService.start),
      pause: () => run(streamingService.pause),
      resume: () => run(streamingService.resume),
      stop: () => run(streamingService.stop),
      // Rejouer depuis le début : arrêter si besoin, réinitialiser (landing, checkpoint, état, résultats), relancer.
      restart: () =>
        state === STREAM_STATUS.PLAYING || state === STREAM_STATUS.PAUSED
          ? run(streamingService.stop, streamingService.reset, streamingService.start)
          : run(streamingService.reset, streamingService.start),
      setSpeed: (speed) => run(() => streamingService.setSpeed(speed)),
    }),
    [run, state],
  );

  return { view, timeline, controls, status, error: commandError ?? current?.error ?? null };
}
