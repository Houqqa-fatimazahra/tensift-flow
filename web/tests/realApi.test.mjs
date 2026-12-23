// Bout en bout, contre l'API réelle (backend Spark lancé) : TENSIFT_API_URL=http://localhost:8000 npm run test:api
// ATTENTION : ce test pilote le vrai pipeline. Il le réinitialise au début et à la fin
// (dossier d'arrivée, point de contrôle, état et résultats du flux).
import { test } from "node:test";
import assert from "node:assert/strict";

import { requestBackend } from "../src/api/client.js";
import { validateEnvelope } from "../src/api/contract.js";
import * as adapt from "../src/adapters/index.js";
import { selectLiveStreamView } from "../src/features/streaming/model/liveView.js";
import { STREAM_STATUS } from "../src/features/streaming/model/constants.js";
import { buildBatches } from "../src/features/streaming/model/streamMachine.js";
import { runSqlPipeline, withSparkDaily } from "../src/features/spark-sql/model/transforms.js";

const BASE = process.env.TENSIFT_API_URL;
const options = { skip: BASE ? false : "TENSIFT_API_URL non défini : API réelle non testée", timeout: 600_000 };

if (BASE) {
  const realFetch = globalThis.fetch;
  globalThis.fetch = (url, init) => realFetch(new URL(url, BASE), init);  // « /api/… » → backend réel
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function call(key, extra) {
  const response = await requestBackend(key, extra);                     // contrat vérifié par le client
  assert.equal(validateEnvelope(response), null, key);
  assert.equal(response.meta.kind, "real", key);
  assert.equal(response.meta.source, "spark", key);
  return response;
}
const statusOf = async (key = "streamingStatus", extra) => adapt.toStreamStatus(await call(key, extra));

test("bout en bout : l'application pilote le vrai pipeline et lit ses résultats", options, async () => {
  if ((await statusOf()).state !== "stopped") await statusOf("streamingStop");
  await statusOf("streamingReset");

  // Référentiel, calendrier, source du flux et extrait : réels, au format attendu par les modules.
  const barrages = adapt.toBarrages(await call("barrages"));
  assert.equal(barrages.items.length, 5);
  assert.equal(barrages.illustrative, false);
  const calendar = adapt.toCalendar(await call("calendrier"));
  const source = adapt.toStreamSource(await call("streamingSource"));
  assert.equal(calendar.days.length, 122);
  assert.deepEqual(source.days.map((d) => d.date), calendar.days);
  assert.ok(source.days.every((d) => d.rows === 5));
  const extract = adapt.toSqlSource(await call("sqlExtract"));
  assert.equal(extract.rawRows.length, 6);
  const browser = runSqlPipeline(extract);                               // étapes pédagogiques sur l'extrait réel
  assert.deepEqual(browser.dated.map((r) => r.date), ["2026-08-01", "2026-08-02", "2026-08-03", "2026-11-07", "2026-11-08", "2026-11-09"]);

  // Commandes du lecteur : vitesse, lecture, pause, reprise, arrêt.
  assert.equal((await statusOf("streamingSpeed", { body: { vitesse: 10 } })).speed, 10);
  assert.equal((await statusOf("streamingStart")).state, "running");
  let status;
  for (let i = 0; i < 240; i += 1) {
    status = await statusOf();
    if ((status.processedDays ?? 0) >= 3) break;
    await sleep(1000);
  }
  assert.ok(status.processedDays >= 3, "trois jours traités par Spark");
  const batches = buildBatches(source.days);
  assert.equal(selectLiveStreamView(status, batches).status, STREAM_STATUS.PLAYING);
  assert.equal((await statusOf("streamingPause")).state, "paused");
  assert.equal((await statusOf("streamingResume")).state, "running");
  status = await statusOf("streamingStop");
  assert.equal(status.state, "stopped");
  assert.equal(status.error, null);
  const view = selectLiveStreamView(status, batches);
  assert.ok([STREAM_STATUS.STOPPED, STREAM_STATUS.FINISHED].includes(view.status));
  assert.equal(view.completedBatches, status.processedDays);

  // Résultats écrits par Spark : mesures, agrégats du bassin (étape « Agrégations » du module Spark SQL), rail.
  const measures = adapt.toMeasures(await call("mesures"));
  assert.equal(measures.rows.length, status.processedDays * 5);
  const daily = adapt.toBasinDaily(await call("sqlDaily"));
  assert.equal(daily.rows.length, status.processedDays);
  const shown = withSparkDaily(browser, daily.rows).daily;
  assert.deepEqual(shown.map((r) => r.date).slice(0, 3), ["2026-08-01", "2026-08-02", "2026-08-03"]);
  const pipeline = adapt.toPipelineStatus(await call("pipelineStatus"));
  // Modèle enregistré au préalable (python lancer.py preparer) : MLlib et Décision sont allumés.
  assert.deepEqual(pipeline.statuses, { collecte: "done", streaming: "done", sql: "done", mllib: "done", application: "active", decision: "done" });

  // « Rejouer depuis le début » commence par une réinitialisation.
  await statusOf("streamingReset");
  assert.equal((await statusOf()).processedDays, 0);
});
