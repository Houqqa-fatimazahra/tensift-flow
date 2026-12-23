import { useMemo } from "react";

import { usePipelineDisplay } from "../../../app/PipelineContext.jsx";

/**
 * Voyants du rail pendant la consultation du module MLlib :
 * Collecte, Streaming et Spark SQL sont en amont (terminés), MLlib est en cours,
 * puis terminé quand les 6 étapes ont été parcourues. Application et Décision restent éteintes.
 *
 * @param {{ active: boolean, visitedAll: boolean, illustrative: boolean }} options
 */
export function useMlPipelineSync({ active, visitedAll, illustrative }) {
  const statuses = useMemo(
    () => ({
      collecte: "done",
      streaming: "done",
      sql: "done",
      mllib: visitedAll ? "done" : "active",
      application: "idle",
      decision: "idle",
    }),
    [visitedAll],
  );

  // Inactif : le module ne déclare rien, le rail revient à son état par défaut.
  usePipelineDisplay(active ? { statuses, illustrative } : {});
}
