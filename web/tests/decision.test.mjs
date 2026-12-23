// Tests des règles du module Décision (sans navigateur) : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildMatrix, classify, normalizeThresholds, summarize, worstLevel } from "../src/features/decision/model/rules.js";
import { THRESHOLD_RANGE } from "../src/features/decision/model/contract.js";
import { decisionService } from "../src/services/index.js";

const input = await decisionService.input();
const DEMO_THRESHOLDS = input.scenarioThresholds;

test("aucun seuil officiel n'est inventé", () => {
  assert.equal(input.officialThresholds.watch, null);
  assert.equal(input.officialThresholds.alert, null);
  assert.deepEqual(DEMO_THRESHOLDS, { watch: 50, alert: 30 });
});

test("classement selon les seuils (bornes incluses côté supérieur)", () => {
  const t = { watch: 50, alert: 30 };
  assert.equal(classify(50, t), "normal");
  assert.equal(classify(49.9, t), "watch");
  assert.equal(classify(30, t), "watch");
  assert.equal(classify(29, t), "alert");
  assert.equal(worstLevel(["normal", "alert", "watch"]), "alert");
});

test("l'alerte reste toujours sous la vigilance", () => {
  assert.deepEqual(normalizeThresholds({ watch: 40, alert: 60 }, THRESHOLD_RANGE), { watch: 40, alert: 35 });
  assert.deepEqual(normalizeThresholds({ watch: 2, alert: 1 }, THRESHOLD_RANGE), { watch: 10, alert: 5 });
});

test("matrice : l'écart ne touche que les colonnes prévues", () => {
  const base = buildMatrix(input, DEMO_THRESHOLDS, 0);
  const lower = buildMatrix(input, DEMO_THRESHOLDS, -10);
  const a0 = base.rows[0];
  const a1 = lower.rows[0];
  assert.equal(a1.cells[0].rate, a0.cells[0].rate);
  assert.equal(a1.cells[1].rate, a0.cells[1].rate - 10);
});

test("synthèse avec les seuils de démonstration", () => {
  const summary = summarize(buildMatrix(input, DEMO_THRESHOLDS, 0));
  assert.deepEqual(summary.now, { normal: 3, watch: 1, alert: 1 });
  assert.deepEqual(summary.horizon, { normal: 2, watch: 2, alert: 1 });
  assert.equal(summary.priorities[0].id, "demo-e");
  assert.equal(summary.newCrossings.map((row) => row.id).join(), "demo-b");
  assert.equal(summary.newCrossings[0].firstCrossing, "S+4");
});
