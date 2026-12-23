/**
 * Palette des scènes, lue dans les jetons CSS du design system (styles/tokens.css).
 * Mêmes règles de sens que le reste de l'application :
 *   cyan = donnée (réelle, ou illustrative si le badge le dit), violet = prédiction,
 *   ambre = étape en pause (comme le rail). Aucune autre couleur décorative.
 */

const TOKENS = {
  bg: ["--color-bg", "#0b1220"],
  surface: ["--color-surface", "#131c2e"],
  surfaceRaised: ["--color-surface-raised", "#1a2438"],
  glass: ["--color-surface-glass", "rgba(19, 28, 46, 0.72)"],
  line: ["--color-line", "rgba(138, 155, 180, 0.18)"],
  lineStrong: ["--color-line-strong", "rgba(138, 155, 180, 0.32)"],
  text: ["--color-text", "#e6edf7"],
  muted: ["--color-text-muted", "#8a9bb4"],
  data: ["--color-data", "#38d6f5"],
  dataStrong: ["--color-data-strong", "#6fe3fa"],
  prediction: ["--color-prediction", "#9b8cff"],
  watch: ["--color-watch", "#f5b544"],
  fontBody: ["--font-body", "Inter, system-ui, sans-serif"],
  fontMono: ["--font-mono", "ui-monospace, monospace"],
  fontDisplay: ["--font-display", "system-ui, sans-serif"],
};

/** Palette par défaut (tests, ou jetons indisponibles). */
export const DEFAULT_PALETTE = Object.fromEntries(Object.entries(TOKENS).map(([key, [, fallback]]) => [key, fallback]));

/** Lit les jetons sur l'élément donné (ou la racine du document). */
export function readPalette(element = document.documentElement) {
  const style = getComputedStyle(element);
  return Object.fromEntries(
    Object.entries(TOKENS).map(([key, [token, fallback]]) => [key, style.getPropertyValue(token).trim() || fallback]),
  );
}
