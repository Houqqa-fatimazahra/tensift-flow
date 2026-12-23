import { createContext, useContext, useEffect, useMemo, useState } from "react";

import { INITIAL_DISPLAY, applyDisplay, clearDisplay, declaredKeys } from "./pipelineDisplay.js";

/**
 * État partagé du rail du pipeline.
 * Chaque écran (ou module) déclare la partie du rail qui le concerne :
 *   - activeStep   : étape mise en avant (chapitre lu dans le Récit) ;
 *   - statuses     : voyant de chaque étape (Console, modules du Récit) ;
 *   - illustrative : les informations affichées sont des données de démonstration.
 * Les règles de combinaison sont dans pipelineDisplay.js.
 */
const PipelineStateContext = createContext(null);
const PipelineSetterContext = createContext(null);

export function PipelineProvider({ children }) {
  const [state, setState] = useState(INITIAL_DISPLAY);
  // Le setter est séparé pour que les écrans qui écrivent ne se re-rendent pas à chaque changement.
  const setter = useMemo(() => setState, []);

  return (
    <PipelineSetterContext.Provider value={setter}>
      <PipelineStateContext.Provider value={state}>{children}</PipelineStateContext.Provider>
    </PipelineSetterContext.Provider>
  );
}

/** Lecture de l'état du rail (utilisé par le composant PipelineRail). */
export function usePipelineState() {
  const value = useContext(PipelineStateContext);
  if (!value) throw new Error("usePipelineState doit être utilisé dans <PipelineProvider>");
  return value;
}

/**
 * Déclare une partie de l'état du rail. Seules les clés fournies sont modifiées,
 * et elles reprennent leur valeur initiale quand le composant disparaît.
 * Passer {} ne déclare rien (ex. module dont le chapitre n'est pas à l'écran).
 *
 * Les objets passés (ex. statuses) doivent être stables (useMemo, constante, ou donnée de l'API).
 *
 * @param {{ activeStep?: string|null, statuses?: Record<string, string>|null, illustrative?: boolean }} display
 */
export function usePipelineDisplay(display) {
  const setState = useContext(PipelineSetterContext);
  if (!setState) throw new Error("usePipelineDisplay doit être utilisé dans <PipelineProvider>");

  const { activeStep, statuses, illustrative } = display;
  const keysId = declaredKeys(display).join(",");

  useEffect(() => {
    const keys = keysId ? keysId.split(",") : [];
    const declared = { activeStep, statuses, illustrative };
    setState((current) => applyDisplay(current, Object.fromEntries(keys.map((key) => [key, declared[key]]))));
  }, [setState, keysId, activeStep, statuses, illustrative]);

  useEffect(() => {
    const keys = keysId ? keysId.split(",") : [];
    return () => setState((current) => clearDisplay(current, keys));
  }, [setState, keysId]);
}
