/**
 * Règles de combinaison de l'état du rail, en fonctions pures (testées sans navigateur).
 *
 * Plusieurs écrans ou modules peuvent déclarer une partie du rail en même temps :
 *   - le Récit déclare activeStep (chapitre lu) ;
 *   - le module à l'écran déclare statuses et illustrative ;
 *   - la Console déclare statuses et illustrative (état renvoyé par l'API).
 * Chaque déclaration ne touche que ses propres clés, et les rend à leur valeur initiale en partant.
 */

export const DISPLAY_KEYS = ["activeStep", "statuses", "illustrative"];

export const INITIAL_DISPLAY = { activeStep: null, statuses: null, illustrative: false };

/** Clés effectivement déclarées (présentes dans l'objet, même à null). */
export function declaredKeys(display) {
  return DISPLAY_KEYS.filter((key) => key in display);
}

/** Applique une déclaration : seules les clés déclarées changent. */
export function applyDisplay(state, display) {
  const next = { ...state };
  for (const key of declaredKeys(display)) next[key] = display[key];
  return next;
}

/** Retire une déclaration : ses clés reprennent leur valeur initiale, les autres restent. */
export function clearDisplay(state, keys) {
  const next = { ...state };
  for (const key of keys) next[key] = INITIAL_DISPLAY[key];
  return next;
}
