/**
 * Mise en forme propre aux étiquettes des scènes. Les nombres et les dates passent par lib/format.js,
 * comme dans le reste de l'application.
 */

/** Coupe un libellé trop long pour une étiquette de scène. */
export const shorten = (text, max = 22) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);
