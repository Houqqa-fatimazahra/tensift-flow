/**
 * Validation temporelle : on entraîne sur le passé et on teste sur la suite, jamais l'inverse.
 * Un découpage aléatoire mélangerait des jours futurs dans l'entraînement (fuite d'information)
 * et donnerait des métriques trop optimistes.
 */

/**
 * Découpe une liste de dates triées en période d'entraînement et période de test.
 *
 * Purge (comme le modèle réel, étape M2) : un jour d'entraînement dont la cible (J + horizon) tombe dans la
 * période de test est retiré, sinon sa cible révélerait un taux de la période de test.
 *
 * @param {string[]} dates dates ISO, dans l'ordre chronologique
 * @param {number} trainRatio part des jours réservée à l'entraînement (ex. 0.75)
 * @param {number} [horizonDays=0] horizon de la cible, pour la purge
 * @returns {{
 *   train: { first: string, last: string, days: number } | null,
 *   test: { first: string, last: string, days: number } | null,
 *   cutoff: string | null,
 * }} cutoff : premier jour de la période de test
 */
export function temporalSplit(dates, trainRatio, horizonDays = 0) {
  const trainDays = Math.floor(dates.length * trainRatio);
  const testDates = dates.slice(trainDays);
  const cutoff = testDates[0] ?? null;
  const shift = (iso) => new Date(Date.parse(`${iso}T00:00:00Z`) + horizonDays * 86_400_000).toISOString().slice(0, 10);
  const trainDates = dates.slice(0, trainDays).filter((date) => cutoff === null || shift(date) < cutoff);

  const describe = (list) => (list.length === 0 ? null : { first: list[0], last: list.at(-1), days: list.length });

  return {
    train: describe(trainDates),
    test: describe(testDates),
    cutoff,
  };
}
