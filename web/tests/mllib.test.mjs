// Tests de la logique du module MLlib (sans navigateur) : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildFeatureRows, dayOfYear } from "../src/features/mllib/model/features.js";
import { temporalSplit } from "../src/features/mllib/model/split.js";
import { buildMlSteps } from "../src/features/mllib/model/steps.js";
import { mllibService } from "../src/services/index.js";

const input = await mllibService.input();
const model = await mllibService.model();
const { cleanRows, calendar } = input;

test("jour de l'année", () => {
  assert.equal(dayOfYear("2026-01-01"), 1);
  assert.equal(dayOfYear("2026-09-01"), 244);
});

/** Relevés de synthèse : taux = 50 + n° du jour, du 1er au 12 août, un barrage. */
const linear = (skip = []) =>
  Array.from({ length: 12 }, (_, i) => i + 1)
    .filter((n) => !skip.includes(n))
    .map((n) => ({ date: `2026-08-${String(n).padStart(2, "0")}`, barrage_id: "b", taux_pct: 50 + n, statut: "valide" }));

test("features du modèle réel : valeurs exactes quand les jours existent", () => {
  const { rows, usableCount } = buildFeatureRows(linear(), 1);
  const aug8 = rows.find((row) => row.date === "2026-08-08");
  assert.deepEqual(
    [aug8.taux_pct, aug8.variation_1j_pts, aug8.variation_3j_pts, aug8.variation_7j_pts, aug8.ecart_moyenne_7j_pts, aug8.label],
    [58, 1, 3, 7, 3, 59],
  );
  assert.equal(aug8.usable, true);
  // Exploitables : du 8 (7 jours d'historique) au 11 août (le 12 n'a pas de lendemain).
  assert.equal(usableCount, 4);
  assert.equal(rows.find((row) => row.date === "2026-08-07").usable, false);
});

test("une valeur absente reste NULL, jamais comblée par la ligne voisine", () => {
  const { rows } = buildFeatureRows(linear([5]), 1);
  const at = (date) => rows.find((row) => row.date === date);
  assert.equal(at("2026-08-06").variation_1j_pts, null);       // la veille (5 août) manque
  assert.equal(at("2026-08-08").variation_3j_pts, null);       // J−3 = 5 août
  assert.equal(at("2026-08-11").ecart_moyenne_7j_pts, null);   // 7 jours consécutifs impossibles
  assert.equal(at("2026-08-04").label, null);                  // le lendemain manque
  assert.ok(rows.every((row) => !row.usable));
});

test("les relevés rejetés sont ignorés, comme dans Spark", () => {
  const rows = linear();
  rows[4] = { ...rows[4], statut: "rejete" };
  const { rows: features } = buildFeatureRows(rows, 1);
  assert.equal(features.find((row) => row.date === "2026-08-05"), undefined);
  assert.equal(features.find((row) => row.date === "2026-08-06").variation_1j_pts, null);
});

test("découpage comme le modèle réel : 75 %, purge de l'horizon", () => {
  const days = Array.from({ length: 8 }, (_, i) => `2026-08-0${i + 1}`);
  const split = temporalSplit(days, 0.75, 1);
  assert.equal(split.cutoff, "2026-08-07");
  assert.deepEqual([split.train.first, split.train.last, split.train.days], ["2026-08-01", "2026-08-05", 5]);  // 6 août purgé
  assert.deepEqual([split.test.first, split.test.days], ["2026-08-07", 2]);
});

test("validation temporelle : 80 % des 122 jours, coupure chronologique", () => {
  const split = temporalSplit(calendar, 0.8);
  assert.equal(split.train.days, 97);
  assert.equal(split.test.days, 25);
  assert.equal(split.train.last, "2026-11-05");
  assert.equal(split.cutoff, "2026-11-06");
  assert.ok(split.train.last < split.test.first);
});

test("aucune métrique ni modèle inventés tant que le modèle n'est pas entraîné", () => {
  assert.equal(model.trained, false);
  assert.deepEqual(model.metrics, { rmse: null, mae: null, r2: null });
  assert.equal(model.chosenModel, null);
  const steps = buildMlSteps(input, 0.8, model, 0);
  const forecast = steps.find((step) => step.id === "forecast");
  assert.equal(forecast.stats.find((s) => s.label === "Horizon").value, "Non précisé");
});
