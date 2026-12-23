// Branchement sur les vraies données : configuration, client HTTP, adaptateurs, flux réel, agrégats Spark. npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { ApiError, requestBackend } from "../src/api/client.js";
import { parseRealEndpoints, resolveRealBackend } from "../src/api/config.js";
import { ENDPOINTS, SPARK_ENDPOINTS } from "../src/api/endpoints.js";
import { toStreamSource, toStreamStatus } from "../src/adapters/index.js";
import { STREAM_STATUS } from "../src/features/streaming/model/constants.js";
import { liveTimeline, selectLiveStreamView, toLiveStatus } from "../src/features/streaming/model/liveView.js";
import { buildBatches } from "../src/features/streaming/model/streamMachine.js";
import { runSqlPipeline, withSparkDaily } from "../src/features/spark-sql/model/transforms.js";

const META = { source: "spark", kind: "real", generated_at: "2026-12-22T02:00:00Z" };

/* ───────────── Configuration : quoi vient de Spark, quoi reste simulé ───────────── */

test("endpoints servis par Spark : tous, MLlib et Décision compris", () => {
  assert.deepEqual(SPARK_ENDPOINTS.sort(), Object.keys(ENDPOINTS).filter((key) => !ENDPOINTS[key].raw).sort());
  for (const key of ["mlModel", "mlPredictions", "decisions"]) assert.equal(ENDPOINTS[key].spark, true, key);
});

test("mode hybride par défaut : tous les endpoints Spark vers le backend", () => {
  const config = { mode: "hybrid", realEndpoints: parseRealEndpoints("") };
  for (const key of SPARK_ENDPOINTS) assert.equal(resolveRealBackend(key, ENDPOINTS[key], config), true, key);
  const partial = { mode: "hybrid", realEndpoints: parseRealEndpoints("barrages") };
  assert.equal(resolveRealBackend("decisions", ENDPOINTS.decisions, partial), false);
  assert.deepEqual([...parseRealEndpoints(" barrages , mesures ")], ["barrages", "mesures"]);
});

test("l'application (dev et build) utilise le mode hybride", () => {
  for (const file of [".env.development", ".env.production"]) {
    const text = readFileSync(new URL(`../${file}`, import.meta.url), "utf-8");
    assert.match(text, /^VITE_DATA_SOURCE=hybrid$/m, file);
  }
});

/* ───────────── Client HTTP : GET, POST avec corps, contrat, erreurs ───────────── */

function stubFetch(handler) {
  const calls = [];
  const original = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    const { status = 200, body } = handler(url, init);
    return { ok: status < 400, status, json: async () => body };
  };
  return { calls, restore: () => (globalThis.fetch = original) };
}

const STATUS_DATA = {
  etat: "running", vitesse: 5, jours_deposes: 4, jours_a_rejouer: 122, rejeu_termine: false, erreur: null,
  fichiers_deposes: 4, dernier_micro_batch: 2, micro_batchs: 3, dernier_releve: "2026-08-03", jours_traites: 3,
  progression: 0.0246,
};

test("commande du flux : POST avec corps JSON, réponse vérifiée par le schéma de l'état du flux", async () => {
  const fetchStub = stubFetch(() => ({ body: { data: STATUS_DATA, meta: META } }));
  try {
    const response = await requestBackend("streamingSpeed", { body: { vitesse: 5 } });
    assert.equal(response.data.vitesse, 5);
    const [{ url, init }] = fetchStub.calls;
    assert.equal(url, "/api/streaming/speed");
    assert.equal(init.method, "POST");
    assert.equal(init.headers["Content-Type"], "application/json");
    assert.equal(init.body, JSON.stringify({ vitesse: 5 }));
  } finally {
    fetchStub.restore();
  }
});

test("lecture : GET sans corps, paramètres dans l'adresse", async () => {
  const fetchStub = stubFetch(() => ({ body: { data: { lignes: [] }, meta: META } }));
  try {
    await requestBackend("mesures", { params: { barrage_id: "lalla-takerkoust" } });
    const [{ url, init }] = fetchStub.calls;
    assert.equal(url, "/api/mesures?barrage_id=lalla-takerkoust");
    assert.equal(init.method, "GET");
    assert.equal(init.body, undefined);
  } finally {
    fetchStub.restore();
  }
});

test("une erreur du backend garde son explication (detail de FastAPI)", async () => {
  const fetchStub = stubFetch(() => ({ status: 409, body: { detail: "le pipeline est déjà démarré (état : running)" } }));
  try {
    await assert.rejects(requestBackend("streamingStart"), (error) => {
      assert.ok(error instanceof ApiError);
      assert.equal(error.status, 409);
      assert.match(error.message, /Erreur 409 sur \/streaming\/start : le pipeline est déjà démarré/);
      return true;
    });
  } finally {
    fetchStub.restore();
  }
});

test("une réponse Spark hors contrat est refusée", async () => {
  const fetchStub = stubFetch(() => ({ body: { data: { ...STATUS_DATA, etat: "inconnu" }, meta: META } }));
  try {
    await assert.rejects(requestBackend("streamingStatus"), /hors contrat.*etat/);
  } finally {
    fetchStub.restore();
  }
});

/* ───────────── Adaptateur de l'état du flux ───────────── */

test("état du flux réel : champs du pilotage lus, données réelles (pas de badge Illustratif)", () => {
  const status = toStreamStatus({ data: STATUS_DATA, meta: META });
  assert.equal(status.illustrative, false);
  assert.deepEqual(
    [status.state, status.speed, status.processedDays, status.totalDays, status.depositedFiles, status.lastReading, status.microBatches],
    ["running", 5, 3, 122, 4, "2026-08-03", 3],
  );
  // Faux backend : les champs du pilotage n'existent pas → null.
  const mock = toStreamStatus({ data: { etat: "paused", dernier_releve: null, micro_batchs: 0 }, meta: { source: "mock", kind: "illustrative" } });
  assert.equal(mock.illustrative, true);
  assert.equal(mock.speed, null);
});

/* ───────────── Vue du flux réel (mêmes champs que la simulation) ───────────── */

const SOURCE = toStreamSource({
  data: {
    libelle: "Relevés officiels",
    note: "",
    jours: ["2026-08-01", "2026-08-02", "2026-08-03", "2026-08-04"].map((date) => ({ date, lignes: 5 })),
  },
  meta: META,
});
const BATCHES = buildBatches(SOURCE.days);
const status = (fields) => ({ state: "stopped", processedDays: 0, depositedFiles: 0, speed: 1, lastReading: null, ...fields });

test("états du flux réel → états du lecteur", () => {
  assert.equal(toLiveStatus(status({}), 4), STREAM_STATUS.IDLE);
  assert.equal(toLiveStatus(status({ state: "running" }), 4), STREAM_STATUS.PLAYING);
  assert.equal(toLiveStatus(status({ state: "paused", processedDays: 2 }), 4), STREAM_STATUS.PAUSED);
  assert.equal(toLiveStatus(status({ processedDays: 2 }), 4), STREAM_STATUS.STOPPED);
  assert.equal(toLiveStatus(status({ processedDays: 4 }), 4), STREAM_STATUS.FINISHED);
  // Le job tourne encore après le dernier jour : il reste « en lecture » (et peut être arrêté).
  assert.equal(toLiveStatus(status({ state: "running", processedDays: 4 }), 4), STREAM_STATUS.PLAYING);
});

test("vue du flux réel : batchs terminés, micro-batch en cours et sa phase, progression", () => {
  const waiting = selectLiveStreamView(status({ state: "running", processedDays: 2, depositedFiles: 2, speed: 5, lastReading: "2026-08-02" }), BATCHES);
  assert.deepEqual(
    [waiting.status, waiting.speed, waiting.completedBatches, waiting.totalBatches, waiting.rowsProcessed, waiting.totalRows],
    [STREAM_STATUS.PLAYING, 5, 2, 4, 10, 20],
  );
  assert.equal(waiting.currentBatch.days[0].date, "2026-08-03");
  assert.equal(waiting.phase, "collecte");              // fichier du jour pas encore déposé
  assert.equal(waiting.progress, 0.5);
  assert.equal(waiting.lastProcessedDay, "2026-08-02");

  const processing = selectLiveStreamView(status({ state: "running", processedDays: 2, depositedFiles: 3 }), BATCHES);
  assert.equal(processing.phase, "streaming");          // déposé, traité par Spark

  const stopped = selectLiveStreamView(status({ processedDays: 3, depositedFiles: 4 }), BATCHES);
  assert.equal(stopped.currentBatch, null);
  assert.equal(stopped.phase, null);
  assert.deepEqual(liveTimeline(stopped, 4), { processed: 3, current: [], total: 4 });
  assert.deepEqual(liveTimeline(processing, 4), { processed: 2, current: [2], total: 4 });
});

test("vue du flux réel : valeurs hors bornes ramenées à l'affichage possible", () => {
  const view = selectLiveStreamView(status({ processedDays: 9, speed: 3 }), BATCHES);
  assert.equal(view.completedBatches, 4);
  assert.equal(view.speed, 1);
  assert.equal(view.status, STREAM_STATUS.FINISHED);
});

/* ───────────── Spark SQL : l'étape « Agrégations » affiche la vraie vue ───────────── */

test("agrégats : lignes Spark à la place du calcul du navigateur, pour les journées de l'extrait", () => {
  const source = {
    dams: [{ id: "x", column: "a", capacite_mm3: 10 }],
    files: [{ name: "f.xlsx", year: 2026, month: 8 }],
    rawRows: [{ fichier: "f.xlsx", date_brute: "2", reserve_a: 5, taux_a: 50 }, { fichier: "f.xlsx", date_brute: "1", reserve_a: 6, taux_a: 60 }],
  };
  const spark = [
    { date: "2026-08-03", nb_barrages: 1, reserve_totale_mm3: 4.123, capacite_mm3: 10, taux_bassin_pct: 41.23, variation_mm3: -0.877 },
    { date: "2026-08-02", nb_barrages: 1, reserve_totale_mm3: 5.001, capacite_mm3: 10, taux_bassin_pct: 50.01, variation_mm3: -0.999 },
    { date: "2026-08-01", nb_barrages: 1, reserve_totale_mm3: 6.0, capacite_mm3: 10, taux_bassin_pct: 60.0, variation_mm3: null },
  ];
  const result = runSqlPipeline(source);
  assert.deepEqual(withSparkDaily(result, spark).daily, [spark[2], spark[1]]);     // 1er et 2 août, triés
  assert.equal(withSparkDaily(result, undefined), result);                          // sans Spark : inchangé
  assert.deepEqual(withSparkDaily(result, []).daily, []);                           // pas encore traité par Spark
});
