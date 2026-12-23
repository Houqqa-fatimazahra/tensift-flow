/**
 * Features du modèle réel (étape M1, backend/tensift/ml/features.py), recalculées dans le navigateur
 * pour les montrer sur la table propre. Mêmes règles que Spark :
 *   - seuls les relevés non rejetés sont utilisés ;
 *   - chaque décalage vise la date EXACTE (J − k) du même barrage : un jour manquant donne null, jamais
 *     la ligne voisine ;
 *   - une ligne est exploitable quand toutes ses features et sa cible (taux à J + horizon) existent.
 */

const DAY_MS = 86_400_000;
const LAGS = [1, 3, 7];
const WINDOW_DAYS = 7;

/** "2026-09-03" -> 246 (jour de l'année, 1 = 1er janvier) */
export function dayOfYear(isoDate) {
  const time = Date.parse(`${isoDate}T00:00:00Z`);
  const start = Date.UTC(Number(isoDate.slice(0, 4)), 0, 1);
  return Math.round((time - start) / DAY_MS) + 1;
}

/** Date ISO décalée d'un nombre de jours. */
export function shiftDay(isoDate, days) {
  return new Date(Date.parse(`${isoDate}T00:00:00Z`) + days * DAY_MS).toISOString().slice(0, 10);
}

/**
 * Ajoute les features et la cible à chaque ligne propre non rejetée.
 *
 * @param {{ date: string, barrage_id: string, taux_pct: number, statut?: string }[]} cleanRows
 * @param {number} horizonDays décalage de la cible (J + horizon)
 * @returns {{ rows: object[], usableCount: number }}
 */
export function buildFeatureRows(cleanRows, horizonDays) {
  const kept = cleanRows.filter((row) => row.statut !== "rejete" && row.taux_pct !== null && row.taux_pct !== undefined);
  const byKey = new Map(kept.map((row) => [`${row.barrage_id}|${row.date}`, row.taux_pct]));
  const at = (row, offset) => byKey.get(`${row.barrage_id}|${shiftDay(row.date, offset)}`) ?? null;

  const rows = [...kept]
    .sort((a, b) => a.date.localeCompare(b.date) || a.barrage_id.localeCompare(b.barrage_id))
    .map((row) => {
      const taux = row.taux_pct;
      const lag = Object.fromEntries(LAGS.map((k) => [k, at(row, -k)]));
      const window = Array.from({ length: WINDOW_DAYS }, (_, i) => at(row, -i));
      const mean7 = window.every((value) => value !== null) ? window.reduce((a, b) => a + b, 0) / WINDOW_DAYS : null;
      const angle = (2 * Math.PI * dayOfYear(row.date)) / 365.25;
      const features = {
        date: row.date,
        barrage_id: row.barrage_id,
        taux_pct: taux,
        variation_1j_pts: lag[1] === null ? null : taux - lag[1],
        variation_3j_pts: lag[3] === null ? null : taux - lag[3],
        variation_7j_pts: lag[7] === null ? null : taux - lag[7],
        ecart_moyenne_7j_pts: mean7 === null ? null : taux - mean7,
        saison_sin: Math.sin(angle),
        saison_cos: Math.cos(angle),
        label: at(row, horizonDays),
      };
      const usable = [features.variation_1j_pts, features.variation_3j_pts, features.variation_7j_pts,
        features.ecart_moyenne_7j_pts, features.label].every((value) => value !== null);
      return { ...features, usable };
    });

  return { rows, usableCount: rows.filter((row) => row.usable).length };
}
