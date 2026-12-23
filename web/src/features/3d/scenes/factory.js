/**
 * SCÈNE 3 : l'usine Spark (Driver, Executors et circulation des données).
 *
 * Réel (si les services le sont) : l'état de chaque étape du pipeline (même source que le rail)
 * et la liste des barrages, dont les lignes forment les lots de travail.
 * Illustratif : le nombre d'executors, le découpage « une tâche par barrage », les positions et la cadence.
 *
 * Idée pédagogique : le Driver découpe le travail en tâches, les executors les exécutent en parallèle,
 * puis écrivent leurs résultats ; au fond, la chaîne du pipeline montre où en est chaque étape.
 */

import { box, lerp3, withAlpha } from "../engine/index.js";
import { formatInteger } from "../../../lib/format.js";
import { shorten } from "./format.js";

export const EXECUTOR_COUNT = 3; // illustratif : le vrai nombre dépend du cluster
const CYCLE = 7; // secondes pour qu'une tâche aille du Driver au stockage (illustratif)

const DRIVER = { base: [0, 0, 5.5], size: [3.4, 2.4, 2.2] };
const STORAGE = { base: [0, 0, -10], size: [6, 0.5, 1.8] };
const STRIP_Z = 12.5;

const executorBase = (i) => [(i - (EXECUTOR_COUNT - 1) / 2) * 7, 0, -2.5];
const EXECUTOR_SIZE = [3.6, 1.5, 2.4];

const top = ([x, y, z], [, h]) => [x, y + h, z];

/** Arc entre deux points (la tâche « saute » d'un bloc à l'autre). */
function arc(from, to, t, height) {
  const p = lerp3(from, to, t);
  return [p[0], p[1] + Math.sin(Math.PI * t) * height, p[2]];
}

/**
 * Position d'une tâche à la phase φ (0 → 1) de son cycle.
 * @returns {{ point: number[], phase: "dispatch"|"run"|"write"|"done" }}
 */
export function taskPosition(phi, executorIndex, angle) {
  const driverTop = top(DRIVER.base, DRIVER.size);
  const exec = top(executorBase(executorIndex), EXECUTOR_SIZE);
  const above = [exec[0], exec[1] + 0.5, exec[2]];
  if (phi < 0.3) return { point: arc(driverTop, above, phi / 0.3, 1.6), phase: "dispatch" };
  if (phi < 0.6) {
    return { point: [above[0] + Math.cos(angle) * 0.7, above[1], above[2] + Math.sin(angle) * 0.5], phase: "run" };
  }
  if (phi < 0.85) return { point: arc(above, top(STORAGE.base, STORAGE.size), (phi - 0.6) / 0.25, 1.2), phase: "write" };
  return { point: top(STORAGE.base, STORAGE.size), phase: "done" };
}

/** Couleur d'une étape, avec la même règle que le rail : terminée/en cours = cyan, en pause = ambre. */
function stepColor(status, palette) {
  if (status === "done" || status === "active") return palette.data;
  if (status === "paused") return palette.watch;
  return palette.surfaceRaised;
}

/* ───────── Construction ───────── */

/** @param {ReturnType<import("./inputs.js").toFactoryInput>} input */
export function buildFactory(input) {
  const count = input.steps.length;
  const tiles = input.steps.map((step, i) => ({ ...step, base: [-10 + (20 * i) / Math.max(1, count - 1), 0, STRIP_Z] }));
  const focus = tiles.find((t) => t.status === "active") ?? tiles.find((t) => t.status === "paused") ?? null;
  return { input, tiles, focus };
}

/* ───────── Dessin ───────── */

function solid(frame, shape, fill, stroke) {
  [...shape.sides, shape.top].forEach((face) => frame.polygon(face, { fill, stroke, lit: true }));
}

function drawFloor(frame) {
  const { palette } = frame;
  for (let x = -12; x <= 12; x += 2) frame.line([[x, 0, -11.5], [x, 0, 14]], { stroke: palette.line, depthBias: 1 });
  for (let z = -11.5; z <= 14; z += 2.5) frame.line([[-12, 0, z], [12, 0, z]], { stroke: palette.line, depthBias: 1 });
}

function drawPipelineStrip(frame, model, time) {
  const { palette } = frame;
  const pulse = 0.65 + 0.35 * Math.sin(time * 4);

  model.tiles.forEach((tile, i) => {
    const color = stepColor(tile.status, palette);
    const shape = box(tile.base, [3, 0.4, 1.6]);
    const alpha = tile.status === "active" ? pulse : 1;
    solid(frame, shape, withAlpha(color, tile.status === "idle" ? 1 : 0.85 * alpha), withAlpha(palette.lineStrong, 1));
    frame.label(top(tile.base, [0, 0.4]), [tile.label, tile.statusLabel], {
      tone: tile.status === "idle" ? palette.lineStrong : color,
      offset: i % 2 ? 44 : 12, // une étiquette sur deux plus haut : les six restent lisibles
    });

    // Les données avancent vers l'étape suivante seulement si celle-ci a reçu ou reçoit des données.
    const next = model.tiles[i + 1];
    if (next) {
      const from = top(tile.base, [0, 0.4]);
      const to = top(next.base, [0, 0.4]);
      frame.line([from, to], { stroke: palette.line, lineWidth: 2 });
      const flowing = (tile.status === "done" || tile.status === "active") && next.status !== "idle";
      if (flowing) {
        for (let k = 0; k < 2; k += 1) {
          frame.dot(lerp3(from, to, (time * 0.35 + k / 2) % 1), 0.13, { fill: palette.dataStrong, glow: true });
        }
      }
    }
  });
}

function drawBlocks(frame, model) {
  const { palette } = frame;
  solid(frame, box(DRIVER.base, DRIVER.size), palette.surfaceRaised, withAlpha(palette.data, 0.6));
  frame.label(top(DRIVER.base, DRIVER.size), ["Driver", "découpe le travail en tâches"], { tone: palette.data, offset: 14 });

  for (let i = 0; i < EXECUTOR_COUNT; i += 1) {
    const base = executorBase(i);
    solid(frame, box(base, EXECUTOR_SIZE), palette.surfaceRaised, palette.lineStrong);
    frame.line([top(DRIVER.base, DRIVER.size), top(base, EXECUTOR_SIZE)], { stroke: palette.muted, dash: [5, 5], alpha: 0.7 });
    frame.label([base[0], 0, base[2] - EXECUTOR_SIZE[2] / 2], [`Executor ${i + 1}`, "exécute des tâches"], { offset: -52 });
  }

  solid(frame, box(STORAGE.base, STORAGE.size), withAlpha(palette.data, 0.3), palette.data);
  frame.label([STORAGE.base[0], 0, STORAGE.base[2] - STORAGE.size[2] / 2], ["Stockage des résultats", "écrit par les executors"], {
    tone: palette.data,
    offset: -40,
  });

  // L'étape en cours du pipeline est celle que le Driver orchestre.
  if (model.focus) {
    frame.line([top(model.focus.base, [0, 0.4]), top(DRIVER.base, DRIVER.size)], {
      stroke: withAlpha(palette.data, 0.6),
      dash: [2, 4],
    });
  }
}

function drawTasks(frame, model, time) {
  const { palette } = frame;
  const partitions = model.input.partitions;
  partitions.forEach((partition, i) => {
    const phi = (time / CYCLE + i / partitions.length) % 1;
    const executor = i % EXECUTOR_COUNT;
    const { point, phase } = taskPosition(phi, executor, time * 2.4 + i);
    if (phase === "done") return;
    const cube = box([point[0], point[1] - 0.25, point[2]], [0.5, 0.5, 0.5]);
    solid(frame, cube, phase === "run" ? palette.dataStrong : palette.data, palette.dataStrong);
    if (phase === "run") {
      frame.label(point, [shorten(partition.name, 20), `tâche · Executor ${executor + 1}`], { tone: palette.data, offset: 20 });
    }
  });
}

/** @param {ReturnType<typeof buildFactory>} model */
export function drawFactory(frame, model, { time }) {
  drawFloor(frame);
  drawPipelineStrip(frame, model, time);
  drawBlocks(frame, model);
  drawTasks(frame, model, time);
  frame.note("Nombre d'executors, découpage et cadence : Illustratif");
}

/* ───────── Textes ───────── */

export const factoryScene = {
  id: "factory",
  title: "L'usine Spark",
  shortTitle: "Usine Spark",
  question: "Qui fait quoi dans Spark, et où en est chaque étape du pipeline ?",
  camera: { yaw: -22, pitch: 40, distance: 40, fov: 38, target: [0, 0.8, 1.5] },
  stillTime: 3.2,
  orbit: (time) => Math.sin(time * 0.1) * 8,
  build: buildFactory,
  draw: drawFactory,

  legend: (model) => [
    {
      swatch: "data",
      label: "Étapes du pipeline",
      detail: "Cyan : terminée ou en cours (pulsation). Ambre : en pause. Sombre : en attente.",
      kind: model.input.sources.pipeline,
    },
    {
      swatch: "outline",
      label: "Cube = tâche",
      detail: "Un lot de lignes d'un barrage, du Driver aux executors puis au stockage.",
      kind: model.input.sources.barrages,
    },
    {
      swatch: "muted",
      label: `${EXECUTOR_COUNT} executors`,
      detail: "Nombre et découpage illustratifs : ils dépendent du cluster et du partitionnement.",
      kind: "illustrative",
    },
  ],

  facts: (model) => ({
    caption: "État du pipeline et répartition du travail",
    columns: ["Élément", "Valeur"],
    rows: [
      ...model.tiles.map((tile) => [`Étape ${tile.label}`, tile.statusLabel]),
      ["Lots de travail (barrages)", formatInteger(model.input.partitions.length)],
      ["Executors représentés", `${EXECUTOR_COUNT} (illustratif)`],
    ],
  }),

  describe: (model) =>
    `Usine Spark illustrative : un Driver répartit ${model.input.partitions.length} tâches entre ${EXECUTOR_COUNT} executors. ` +
    `État du pipeline : ${model.tiles.map((t) => `${t.label} ${t.statusLabel.toLowerCase()}`).join(", ")}.`,
};
