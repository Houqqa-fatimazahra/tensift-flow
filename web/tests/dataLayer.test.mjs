// Tests de la couche d'accès aux données (client, faux backend, adaptateurs, services) : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { request } from "../src/api/client.js";
import { DATA_SOURCE, resolveRealBackend, usesRealBackend } from "../src/api/config.js";
import { validateEnvelope } from "../src/api/contract.js";
import { ENDPOINTS } from "../src/api/endpoints.js";
import { CLEAN_SCHEMA, DAILY_SCHEMA } from "../src/features/spark-sql/model/contract.js";
import { toConsoleDams } from "../src/features/console/consoleView.js";
import {
  barragesService,
  decisionService,
  mesuresService,
  mllibService,
  pipelineService,
  sqlService,
  streamingService,
} from "../src/services/index.js";

const SIMULATED = Object.keys(ENDPOINTS).filter((key) => !ENDPOINTS[key].alwaysReal);

test("sans configuration, tout est servi par le faux backend", () => {
  assert.equal(DATA_SOURCE, "mock");
  for (const key of SIMULATED) assert.equal(usesRealBackend(key, ENDPOINTS[key]), false);
  assert.equal(usesRealBackend("health", ENDPOINTS.health), true);
});

test("mode hybride : seuls les endpoints listés passent par Spark", () => {
  const config = { mode: "hybrid", realEndpoints: new Set(["barrages", "mesures"]) };
  assert.equal(resolveRealBackend("barrages", ENDPOINTS.barrages, config), true);
  assert.equal(resolveRealBackend("mesures", ENDPOINTS.mesures, config), true);
  assert.equal(resolveRealBackend("decisions", ENDPOINTS.decisions, config), false);
  assert.equal(resolveRealBackend("decisions", ENDPOINTS.decisions, { mode: "api", realEndpoints: new Set() }), true);
});

test("chaque endpoint simulé renvoie une enveloppe conforme, marquée Illustratif", async () => {
  for (const key of SIMULATED) {
    const response = await request(key);
    assert.equal(validateEnvelope(response), null, key);
    assert.equal(response.meta.kind, "illustrative", key);
    assert.equal(response.meta.source, "mock", key);
  }
});

test("une réponse hors contrat est refusée", () => {
  assert.match(validateEnvelope({ data: [] }), /meta/);
  assert.match(validateEnvelope({ data: [], meta: { kind: "inventé", source: "mock" } }), /kind/);
});

test("les mesures respectent le schéma de la table propre", async () => {
  const measures = await mesuresService.list();
  const keys = CLEAN_SCHEMA.map((column) => column.key).sort();
  assert.equal(measures.rows.length, 40); // 9 lignes × 5 barrages − 5 doublons (les 2 lignes signalées restent)
  for (const row of measures.rows) assert.deepEqual(Object.keys(row).sort(), keys);
  const filtered = await mesuresService.list({ barrageId: "demo-a" });
  assert.ok(filtered.rows.every((row) => row.barrage_id === "demo-a"));
});

test("les agrégats respectent le schéma par jour", async () => {
  const daily = await sqlService.basinDaily();
  const keys = DAILY_SCHEMA.map((column) => column.key).sort();
  for (const row of daily.rows) assert.deepEqual(Object.keys(row).sort(), keys);
});

test("les adaptateurs produisent le format attendu par chaque module", async () => {
  const [barrages, stream, status, sql, input, model, predictions, decision, pipeline] = await Promise.all([
    barragesService.list(),
    streamingService.source(),
    streamingService.status(),
    sqlService.extract(),
    mllibService.input(),
    mllibService.model(),
    mllibService.predictions(),
    decisionService.input(),
    pipelineService.status(),
  ]);
  assert.equal(barrages.items[0].name, "Barrage démo A");
  assert.deepEqual(stream.days[0], { date: "2026-08-01", rows: 5 });
  assert.equal(status.state, "paused");
  assert.equal(sql.files[1].dateFormat, "serie_excel");
  assert.equal(input.calendar.length, 122);
  assert.ok(input.illustrative);
  assert.equal(model.trained, false);
  assert.deepEqual(predictions.rows, []);
  assert.deepEqual(decision.scenarioThresholds, { watch: 50, alert: 30 });
  assert.equal(pipeline.statuses.application, "active");
});

test("Console et Décision partagent les mêmes barrages", async () => {
  const decision = await decisionService.input();
  const dams = toConsoleDams(decision);
  assert.deepEqual(dams.map((dam) => dam.id), decision.dams.map((dam) => dam.id));
  assert.equal(dams.find((dam) => dam.id === "demo-e").level, "alert");
  assert.equal(dams.find((dam) => dam.id === "demo-b").trend, "down");
});

test("une requête annulée est interrompue", async () => {
  const controller = new AbortController();
  const pending = request("barrages", { signal: controller.signal });
  controller.abort();
  await assert.rejects(pending, { name: "AbortError" });
});
