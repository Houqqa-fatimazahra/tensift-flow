import { useMemo } from "react";

import { usePipelineDisplay } from "../../../app/PipelineContext.jsx";

/**
 * Voyants du rail pendant la consultation du module Spark SQL :
 * Collecte et Streaming sont en amont (terminés), Spark SQL est en cours,
 * puis terminé quand toutes les étapes ont été parcourues. L'aval reste éteint.
 *
 * @param {{ active: boolean, visitedAll: boolean, illustrative: boolean }} options
 *   active : le module est celui que l'utilisateur regarde (chapitre courant)
 */
export function useSqlPipelineSync({ active, visitedAll, illustrative }) {
  const statuses = useMemo(
    () => ({
      collecte: "done",
      streaming: "done",
      sql: visitedAll ? "done" : "active",
      mllib: "idle",
      application: "idle",
      decision: "idle",
    }),
    [visitedAll],
  );

  // Inactif : le module ne déclare rien, le rail revient à son état par défaut.
  usePipelineDisplay(active ? { statuses, illustrative } : {});
}
