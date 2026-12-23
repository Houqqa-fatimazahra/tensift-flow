/**
 * Mise en forme des valeurs affichées, commune à toute l'application (format français).
 *
 * Règles du projet :
 *   - une valeur absente (null / undefined) s'affiche « Non précisé », jamais une valeur inventée ;
 *   - un taux de remplissage s'affiche toujours avec une décimale (« 62,4 % ») ;
 *   - un volume s'affiche avec deux décimales et son unité (« 57,45 Mm³ »).
 *
 * Les formateurs Intl sont créés une seule fois (leur création est coûteuse).
 */

export const NOT_SPECIFIED = "Non précisé";

const isNumber = (value) => typeof value === "number" && Number.isFinite(value);

const FORMATS = {
  0: new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 }),
  1: new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }),
  2: new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  upTo3: new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 }),
};

const dayFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const monthFormat = new Intl.DateTimeFormat("fr-FR", { month: "long", timeZone: "UTC" });

/** Nombre avec un nombre fixe de décimales (0, 1 ou 2), ou jusqu'à 3 décimales ("upTo3"). */
export function formatNumber(value, digits = 2) {
  return isNumber(value) ? FORMATS[digits].format(value) : NOT_SPECIFIED;
}

/** 1220 → "1 220" */
export const formatInteger = (value) => formatNumber(value, 0);

/** Taux en pourcentage : 62.4 → "62,4 %" */
export const formatPercent = (value) => (isNumber(value) ? `${FORMATS[1].format(value)} %` : NOT_SPECIFIED);

/** Taux sans unité, pour un affichage où « % » est écrit à part : 62.4 → "62,4" */
export const formatRate = (value) => formatNumber(value, 1);

/** Proportion entre 0 et 1 : 0.8 → "80 %" */
export const formatRatio = (ratio) => (isNumber(ratio) ? `${Math.round(ratio * 100)} %` : NOT_SPECIFIED);

/** Volume en millions de m³ : 57.45 → "57,45 Mm³" */
export const formatMm3 = (value) => (isNumber(value) ? `${FORMATS[2].format(value)} Mm³` : NOT_SPECIFIED);

/** "2026-08-12" → "12 août 2026" */
export const formatDay = (iso) => (iso ? dayFormat.format(new Date(`${iso}T00:00:00Z`)) : NOT_SPECIFIED);

/** "2026-08-12" → "août" */
export const formatMonth = (iso) => (iso ? monthFormat.format(new Date(`${iso}T00:00:00Z`)) : NOT_SPECIFIED);

/** "2026-08-12" → "12/08/2026" (format court des tableaux et des étiquettes 3D) */
export function formatShortDate(iso) {
  if (!iso) return NOT_SPECIFIED;
  const [year, month, day] = iso.split("-");
  return `${day}/${month}/${year}`;
}

