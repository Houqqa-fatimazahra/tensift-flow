// Tests d'intégration : rail partagé, contrats de contenu, cohérence entre endpoints : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { INITIAL_DISPLAY, applyDisplay, clearDisplay, declaredKeys } from "../src/app/pipelineDisplay.js";
import { DATA_SCHEMAS, validateData } from "../src/api/schemas.js";
import { request } from "../src/api/client.js";
import {
  barragesService,
  decisionService,
  mesuresService,
  sqlService,
  streamingService,
} from "../src/services/index.js";

/* ───────── Rail du pipeline ───────── */

test("rail : le Récit et un module se partagent le rail sans s'écraser", () => {
  let state = applyDisplay(INITIAL_DISPLAY, { activeStep: "sql" }); // Récit : chapitre 3
  const moduleDisplay = { statuses: { sql: "active" }, illustrative: true }; // module Spark SQL
  state = applyDisplay(state, moduleDisplay);
  assert.deepEqual(state, { activeStep: "sql", statuses: { sql: "active" }, illustrative: true });

  // Le chapitre change : le module se retire, le Récit garde la main sur activeStep.
  state = clearDisplay(state, declaredKeys(moduleDisplay));
  state = applyDisplay(state, { activeStep: "mllib" });
  assert.deepEqual(state, { activeStep: "mllib", statuses: null, illustrative: false });
});

test("rail : un module inactif ({}) ne déclare rien", () => {
  assert.deepEqual(declaredKeys({}), []);
  const state = { activeStep: "streaming", statuses: { streaming: "active" }, illustrative: true };
  assert.deepEqual(applyDisplay(state, {}), state);
});

test("rail : quitter la Console efface ses voyants mais pas le reste", () => {
  let state = applyDisplay(INITIAL_DISPLAY, { statuses: { application: "active" }, illustrative: true });
  state = clearDisplay(state, ["statuses", "illustrative"]);
  assert.deepEqual(state, INITIAL_DISPLAY);
});

/* ───────── Contrats de contenu ───────── */

test("chaque endpoint de données a un schéma de contenu", () => {
  for (const key of ["barrages", "mesures", "calendrier", "streamingSource", "streamingStatus", "sqlExtract", "sqlDaily", "mlModel", "mlPredictions", "decisions", "pipelineStatus"]) {
    assert.ok(DATA_SCHEMAS[key], key);
  }
});

test("contenu hors contrat refusé, avec le chemin de l'écart", async () => {
  const mesures = (await request("mesures")).data;
  const broken = structuredClone(mesures);
  broken.lignes[3].taux_pct = "82,4";
  assert.equal(validateData("mesures", broken), "data.lignes[3].taux_pct doit être un nombre");

  const decisions = structuredClone((await request("decisions")).data);
  decisions.barrages[0].taux_prevus.pop();
  assert.match(validateData("decisions", decisions), /taux_prevus doit contenir 4 valeurs/);

  const pipeline = structuredClone((await request("pipelineStatus")).data);
  pipeline.etapes.mllib = "terminé";
  assert.match(validateData("pipelineStatus", pipeline), /data\.etapes\.mllib/);
  delete pipeline.etapes.decision;
  pipeline.etapes.mllib = "done";
  assert.match(validateData("pipelineStatus", pipeline), /data\.etapes\.decision/);
});

test("valeurs nulles acceptées seulement là où le contrat les prévoit", async () => {
  const model = structuredClone((await request("mlModel")).data);
  assert.equal(validateData("mlModel", model), null); // métriques null : modèle non entraîné
  model.entraine = null;
  assert.match(validateData("mlModel", model), /entraine/);
});

/* ───────── Cohérence entre endpoints ───────── */

test("un même barrage a le même identifiant et la même capacité partout", async () => {
  const [barrages, extract, measures, decision] = await Promise.all([
    barragesService.list(),
    sqlService.extract(),
    mesuresService.list(),
    decisionService.input(),
  ]);
  const capacityById = new Map(barrages.items.map((b) => [b.id, b.capacite_mm3]));

  for (const dam of extract.dams) assert.equal(capacityById.get(dam.id), dam.capacite_mm3, `sql ${dam.id}`);
  for (const row of measures.rows) assert.equal(capacityById.get(row.barrage_id), row.capacite_mm3, `mesures ${row.barrage_id}`);
  for (const dam of decision.dams) assert.equal(capacityById.get(dam.id), dam.capacite_mm3, `decisions ${dam.id}`);
});

test("les dates des mesures et du flux appartiennent au calendrier du jeu de données", async () => {
  const [calendar, measures, stream] = await Promise.all([
    mesuresService.calendar(),
    mesuresService.list(),
    streamingService.source(),
  ]);
  const days = new Set(calendar.days);
  for (const row of measures.rows) assert.ok(days.has(row.date), row.date);
  assert.deepEqual(stream.days.map((day) => day.date), calendar.days);
});

test("tous les endpoints décrivent le même ensemble de barrages", async () => {
  const [barrages, extract, measures, decision] = await Promise.all([
    barragesService.list(),
    sqlService.extract(),
    mesuresService.list(),
    decisionService.input(),
  ]);
  const ids = barrages.items.map((b) => b.id).sort();
  assert.deepEqual(extract.dams.map((d) => d.id).sort(), ids);
  assert.deepEqual(decision.dams.map((d) => d.id).sort(), ids);
  assert.deepEqual([...new Set(measures.rows.map((r) => r.barrage_id))].sort(), ids);
});
