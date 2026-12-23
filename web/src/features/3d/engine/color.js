/**
 * Couleurs du moteur. Les teintes viennent toujours des jetons du design system (palette.js) ;
 * ce fichier ne fait que les éclaircir, les assombrir ou leur donner de la transparence.
 */

/** "#38d6f5" | "rgba(…)" | "rgb(…)" → [r, g, b, a] */
export function parseColor(color) {
  const value = color.trim();
  if (value.startsWith("#")) {
    const hex = value.length === 4 ? [...value.slice(1)].map((c) => c + c).join("") : value.slice(1, 7);
    return [parseInt(hex.slice(0, 2), 16), parseInt(hex.slice(2, 4), 16), parseInt(hex.slice(4, 6), 16), 1];
  }
  const parts = value.match(/[\d.]+/g)?.map(Number) ?? [0, 0, 0];
  return [parts[0], parts[1], parts[2], parts[3] ?? 1];
}

const toCss = ([r, g, b, a]) => `rgba(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)}, ${+a.toFixed(3)})`;

/** Même couleur avec une opacité donnée (multipliée par l'opacité d'origine). */
export function withAlpha(color, alpha) {
  const [r, g, b, a] = parseColor(color);
  return toCss([r, g, b, a * alpha]);
}

/** Multiplie la luminosité (factor < 1 assombrit, > 1 éclaircit). */
export function shade(color, factor) {
  const [r, g, b, a] = parseColor(color);
  const f = (c) => Math.min(255, c * factor);
  return toCss([f(r), f(g), f(b), a]);
}

/** Mélange de deux couleurs (t = 0 → a, t = 1 → b). */
export function mix(colorA, colorB, t) {
  const a = parseColor(colorA);
  const b = parseColor(colorB);
  return toCss(a.map((value, i) => value + (b[i] - value) * t));
}
