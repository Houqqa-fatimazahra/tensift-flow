import { useCallback, useEffect, useState } from "react";

/**
 * Charge une ressource via un service et expose son état.
 *
 * @param {(options: { signal: AbortSignal }) => Promise<any>} fetcher fonction de service (stable)
 * @param {{ pollMs?: number }} [options] pollMs : rechargement périodique (ex. état du flux).
 *   Il est suspendu tant que l'onglet est caché, puis relancé dès son retour (avec un rechargement immédiat) :
 *   un onglet oublié ne sollicite pas le backend Spark.
 * @returns {{ data: any, error: Error|null, loading: boolean, reload: () => void }}
 *   Pendant un rechargement, `data` garde la dernière valeur reçue (pas de clignotement).
 */
export function useResource(fetcher, { pollMs } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);

  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true }));

    fetcher({ signal: controller.signal })
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((error) => {
        if (error.name !== "AbortError") setState((s) => ({ ...s, error, loading: false }));
      });

    // Abandonne la requête si le composant disparaît ou si l'on recharge.
    return () => controller.abort();
  }, [fetcher, tick]);

  useEffect(() => {
    if (!pollMs) return undefined;
    let id = null;
    const start = () => {
      if (id === null) id = setInterval(reload, pollMs);
    };
    const stop = () => {
      clearInterval(id);
      id = null;
    };
    const onVisibilityChange = () => {
      if (document.hidden) return stop();
      reload();
      return start();
    };

    if (!document.hidden) start();
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [pollMs, reload]);

  return { ...state, reload };
}
