/**
 * Calendrier du jeu de données (structure réelle, sans valeurs de relevés).
 * Période couverte par les 4 fichiers publiés : 1er août au 30 novembre 2026 ; 5 barrages.
 */
export const FIRST_DAY = "2026-08-01";
export const LAST_DAY = "2026-11-30";
export const DAMS_IN_DATASET = 5;

/** Jours ISO entre deux dates incluses. */
export function daysBetween(first, last) {
  const days = [];
  const end = Date.parse(`${last}T00:00:00Z`);
  for (let t = Date.parse(`${first}T00:00:00Z`); t <= end; t += 86_400_000) {
    days.push(new Date(t).toISOString().slice(0, 10));
  }
  return days;
}

export const CALENDAR_DAYS = daysBetween(FIRST_DAY, LAST_DAY);
