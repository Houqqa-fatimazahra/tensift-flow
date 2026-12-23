import { usePipelineDisplay } from "../../../app/PipelineContext.jsx";

/** Toutes les étapes amont sont terminées ; la Décision est l'étape en cours. */
const STATUSES = {
  collecte: "done",
  streaming: "done",
  sql: "done",
  mllib: "done",
  application: "done",
  decision: "active",
};

/**
 * Voyants du rail pendant la consultation du module Décision.
 * @param {{ active: boolean, illustrative: boolean }} options
 */
export function useDecisionPipelineSync({ active, illustrative }) {
  // Inactif : le module ne déclare rien, le rail revient à son état par défaut.
  usePipelineDisplay(active ? { statuses: STATUSES, illustrative } : {});
}
