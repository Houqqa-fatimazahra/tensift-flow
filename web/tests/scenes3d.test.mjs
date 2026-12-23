// Module 3D : moteur (projection, tri), entrées construites depuis les services, scènes : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { clampCamera, createCamera, createFrame, DEFAULT_PALETTE, pointOnPath, project } from "../src/features/3d/engine/index.js";
import { NARROW_WIDTH } from "../src/features/3d/engine/renderer.js";
import { SCENES, getScene, toBasinInput, toFactoryInput, toTunnelInput } from "../src/features/3d/scenes/index.js";
import { buildBasin } from "../src/features/3d/scenes/basin.js";
import { batchPosition } from "../src/features/3d/scenes/tunnel.js";
import { PIPELINE_STEPS } from "../src/app/pipeline.js";
import { barragesService, mesuresService, pipelineService, streamingService } from "../src/services/index.js";

/** Contexte Canvas factice : enregistre les couleurs de remplissage, dans l'ordre de dessin. */
function fakeContext() {
  const fills = [];
  const texts = [];
  const noop = () => {};
  const ctx = {
    fills,
    texts,
    beginPath: noop, moveTo: noop, lineTo: noop, closePath: noop, arc: noop, arcTo: noop,
    stroke: noop, setLineDash: noop, setTransform: noop, clearRect: noop,
    fill: () => fills.push(ctx.fillStyle),
    fillText: (text) => texts.push(text),
    measureText: (text) => ({ width: text.length * 6 }),
  };
  return ctx;
}

const VIEWPORT = { width: 960, height: 540 };

async function inputs() {
  const [barrages, measures, source, status, pipeline] = await Promise.all([
    barragesService.list(),
    mesuresService.list(),
    streamingService.source(),
    streamingService.status(),
    pipelineService.status(),
  ]);
  return {
    basin: toBasinInput(barrages, measures),
    tunnel: toTunnelInput(source, status),
    factory: toFactoryInput(pipeline, barrages),
    raw: { barrages, measures, source, pipeline },
  };
}

/* ───────── Moteur ───────── */

test("projection : la cible est au centre, un point plus proche paraît plus grand, derrière = invisible", () => {
  const camera = createCamera({ yaw: 20, pitch: 30, distance: 20, fov: 45, target: [1, 2, 3] });
  const center = project([1, 2, 3], camera, VIEWPORT);
  assert.ok(Math.abs(center.x - 480) < 1e-9 && Math.abs(center.y - 270) < 1e-9);

  const flat = createCamera({ pitch: 0, distance: 20 });
  const near = project([0, 0, -10], flat, VIEWPORT);
  const far = project([0, 0, 10], flat, VIEWPORT);
  assert.ok(near.scale > far.scale);
  assert.equal(project([0, 0, -25], flat, VIEWPORT), null);
});

test("projection : en vue plongeante, le sol au premier plan descend à l'écran", () => {
  const camera = createCamera({ pitch: 35, distance: 20 });
  assert.ok(project([0, 0, -5], camera, VIEWPORT).y > 270);
  assert.ok(project([0, 5, 0], camera, VIEWPORT).y < 270);
});

test("caméra : tangage et zoom bornés", () => {
  const c = clampCamera({ ...createCamera({ distance: 20 }), pitch: 120, distance: 2 }, 20);
  assert.equal(c.pitch, 75);
  assert.ok(c.distance >= 20 / 1.6 - 1e-9);
});

test("rendu : les faces sont dessinées de la plus lointaine à la plus proche", () => {
  const ctx = fakeContext();
  const frame = createFrame(ctx, VIEWPORT, createCamera({ pitch: 0, distance: 20 }), DEFAULT_PALETTE);
  const square = (z) => [[-1, -1, z], [1, -1, z], [1, 1, z], [-1, 1, z]];
  frame.polygon(square(-5), { fill: "#000001" }); // proche, déclarée en premier
  frame.polygon(square(5), { fill: "#000002" }); // lointaine
  frame.flush();
  assert.deepEqual(ctx.fills, ["#000002", "#000001"]);
});

test("chemin : le milieu d'une ligne brisée", () => {
  assert.deepEqual(pointOnPath([[0, 0, 0], [2, 0, 0], [2, 0, 2]], 0.5), [2, 0, 0]);
});

/* ───────── Entrées : uniquement les contrats existants ───────── */

test("bassin : un barrage par barrage du référentiel, dernière mesure de chacun, sinon null", async () => {
  const { basin, raw } = await inputs();
  assert.deepEqual(basin.dams.map((d) => d.id), raw.barrages.items.map((b) => b.id));
  for (const dam of basin.dams) {
    const rows = raw.measures.rows.filter((r) => r.barrage_id === dam.id);
    if (rows.length === 0) {
      assert.equal(dam.taux_pct, null);
      continue;
    }
    const last = rows.reduce((a, b) => (a.date > b.date ? a : b));
    assert.equal(dam.date, last.date);
    assert.equal(dam.taux_pct, last.taux_pct);
    assert.equal(dam.capacite_mm3, raw.barrages.items.find((b) => b.id === dam.id).capacite_mm3);
  }
  assert.equal(basin.kind, "illustrative"); // faux backend : jamais présenté comme réel
});

test("usine : étapes dans l'ordre du rail, avec les états du service", async () => {
  const { factory, raw } = await inputs();
  assert.deepEqual(factory.steps.map((s) => s.id), PIPELINE_STEPS.map((s) => s.id));
  for (const step of factory.steps) assert.equal(step.status, raw.pipeline.statuses[step.id]);
  assert.equal(factory.partitions.length, raw.barrages.items.length);
});

test("tunnel : une journée du service = un micro-batch", async () => {
  const { tunnel, raw } = await inputs();
  assert.equal(tunnel.days, raw.source.days);
});

/* ───────── Scènes ───────── */

test("bassin : niveau = taux / 100, tube plus large pour une plus grande capacité", async () => {
  const model = buildBasin((await inputs()).basin);
  for (const dam of model.dams) {
    if (dam.taux_pct === null) assert.equal(dam.level, null);
    else assert.equal(dam.level, dam.taux_pct / 100);
  }
  const sorted = [...model.dams].sort((a, b) => a.capacite_mm3 - b.capacite_mm3);
  assert.ok(sorted[0].radius < sorted[sorted.length - 1].radius);
});

test("tunnel : un lot avance de la source vers la table de résultats", () => {
  const zs = [0, 1, 2, 3, 4, 5, 5.9].map((age) => batchPosition(age).z);
  for (let i = 1; i < zs.length; i += 1) assert.ok(zs[i] <= zs[i - 1]);
  assert.equal(batchPosition(1.9).phase, "trigger");
  assert.equal(batchPosition(4).phase, "process");
  assert.equal(batchPosition(7).phase, "done");
});

test("chaque scène se dessine et affiche sa mention « Illustratif », en grand comme en étroit", async () => {
  const all = await inputs();
  for (const scene of SCENES) {
    const model = scene.build(all[scene.id]);
    for (const viewport of [VIEWPORT, { width: NARROW_WIDTH - 10, height: 400 }]) {
      for (const time of [0, 3.3, 47]) {
        const ctx = fakeContext();
        const frame = createFrame(ctx, viewport, createCamera(scene.camera), DEFAULT_PALETTE);
        scene.draw(frame, model, { time });
        assert.ok(frame.flush() > 0, `${scene.id} : rien à dessiner`);
        assert.ok(ctx.texts.some((t) => t.includes("Illustratif")), `${scene.id} : mention Illustratif absente`);
      }
    }
    assert.ok(scene.describe(model).length > 20);
    const legendKinds = scene.legend(model).map((item) => item.kind);
    assert.ok(legendKinds.includes("illustrative"), `${scene.id} : légende sans élément illustratif`);
  }
});

test("valeur absente : « Non précisé » dans les valeurs de la scène, jamais une valeur inventée", async () => {
  const { basin } = await inputs();
  const withMissing = { ...basin, dams: [{ ...basin.dams[0], taux_pct: null, reserve_mm3: null, date: null }] };
  const scene = getScene("basin");
  const facts = scene.facts(scene.build(withMissing));
  assert.deepEqual(facts.rows[0].slice(2), ["Non précisé", "Non précisé", "Non précisé"]);
});
