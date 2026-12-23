// Tests des transformations du module Spark SQL (sans navigateur) : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { excelSerialToIso, runSqlPipeline } from "../src/features/spark-sql/model/transforms.js";
import { sqlService } from "../src/services/index.js";

const extract = await sqlService.extract();
const result = runSqlPipeline(extract);
// L'extrait contient 9 lignes brutes et autant de barrages que le référentiel (5) : les comptes en découlent.
const RAW_ROWS = extract.rawRows.length;
const DAMS = extract.dams.length;

test("conversion des numéros de série Excel", () => {
  assert.equal(excelSerialToIso(46327), "2026-11-01");
});

test("les deux formats de date sont convertis", () => {
  assert.equal(result.dated[0].date, "2026-09-01");
  assert.equal(result.dated.at(-1).date, "2026-11-04");
  assert.ok(result.dated.every((row) => row.date !== null));
});

test("unpivot : une ligne par (ligne brute × barrage)", () => {
  assert.equal(RAW_ROWS, 9);
  assert.equal(DAMS, 5);
  assert.equal(result.long.length, RAW_ROWS * DAMS);
});

test("contrôles qualité : une ligne brute en double (un doublon par barrage), 1 taux complété, 2 lignes signalées", () => {
  const counts = Object.fromEntries(result.quality.report.map(({ rule, count }) => [rule.id, count]));
  assert.deepEqual(counts, { duplicate: DAMS, missing_rate: 1, rate_out_of_range: 1, reserve_over_capacity: 1 });
  // Comme la table propre du backend : seules les copies en double sortent, les anomalies restent signalées.
  assert.equal(result.quality.clean.length, RAW_ROWS * DAMS - DAMS);
  const flagged = result.quality.rows.filter((row) => row.statut === "flagged").map((row) => row.regle);
  assert.deepEqual(flagged.sort(), ["rate_out_of_range", "reserve_over_capacity"]);
});

test("agrégation : variation absente quand le jour précédent manque, anomalies gardées dans les totaux", () => {
  assert.equal(result.daily.length, 8);
  assert.ok(result.daily.every((row) => row.nb_barrages === DAMS)); // aucune ligne signalée n'est retirée
  const nov1 = result.daily.find((row) => row.date === "2026-11-01");
  assert.equal(nov1.variation_mm3, null); // le 31 octobre n'est pas dans l'extrait
  assert.equal(result.daily[1].variation_mm3, -0.46);
  // La réserve supérieure à la capacité du 3 novembre reste visible dans la variation, au lieu d'être masquée.
  assert.equal(result.daily.find((row) => row.date === "2026-11-03").variation_mm3, 13.81);
});
