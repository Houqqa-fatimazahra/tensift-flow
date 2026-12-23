import { useMemo } from "react";

import { usePipelineDisplay } from "../../../app/PipelineContext.jsx";
import { toPipelineStatuses } from "../model/pipelineStatuses.js";

/**
 * Allume les étapes du rail du pipeline selon l'état du flux simulé.
 * @param {{ status: string, phaseIndex: number|null, speed: number }} view
 * @param {boolean} illustrative affiche le badge « Illustratif » sur le rail
 * @param {boolean} [active=true] le module ne pilote le rail que lorsqu'il est à l'écran
 */
export function useStreamPipelineSync(view, illustrative, active = true) {
  const { status, phaseIndex, speed } = view;
  const statuses = useMemo(() => toPipelineStatuses(status, phaseIndex, speed), [status, phaseIndex, speed]);

  // Inactif : le module ne déclare rien, le rail revient à son état par défaut.
  usePipelineDisplay(active ? { statuses, illustrative: illustrative && statuses !== null } : {});
}
