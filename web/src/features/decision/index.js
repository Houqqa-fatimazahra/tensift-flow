/**
 * Module Décision : point d'entrée public.
 * Le reste de l'application n'importe que ce qui est exporté ici.
 */
export { default as DecisionModule } from "./DecisionModule.jsx";
export { classify, buildMatrix, summarize } from "./model/rules.js";
export { LEVEL_INFO, RECOMMENDATIONS } from "./model/contract.js";
