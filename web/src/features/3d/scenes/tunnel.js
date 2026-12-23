/**
 * SCÈNE 2 : le tunnel des micro-batchs (Spark Structured Streaming).
 *
 * Réel (si les services le sont) : les journées rejouées, leur nombre de lignes, l'état du flux.
 * Illustratif : le tunnel, la cadence du déclencheur et la vitesse des lots.
 *
 * Idée pédagogique : le flux n'est pas traité ligne par ligne mais par petits lots (micro-batchs).
 * Chaque journée du jeu de données entre dans le tunnel, attend le déclencheur, est traitée,
 * puis s'ajoute à la table de résultats, qui grandit à chaque lot.
 */

import { box, easeInOut, mix, ringZ, withAlpha } from "../engine/index.js";
import { STREAM_STATE_LABELS } from "../../../app/pipeline.js";
import { formatInteger, formatShortDate, NOT_SPECIFIED } from "../../../lib/format.js";

/* Stations le long du tunnel (axe z, du fond vers le spectateur) */
const Z = { queue: 40, source: 37, trigger: 26, process: 14, table: 2 };
const AXIS_Y = 2.4;
const RADIUS = 2.6;

/* Cadence illustrative : un lot toutes les CADENCE secondes, chaque lot met JOURNEY secondes à traverser */
const CADENCE = 2.4;
const JOURNEY = 6;

/** Étapes du trajet d'un lot : [âge de fin, z de départ, z d'arrivée, phase] */
const LEGS = [
  [1.6, Z.source, Z.trigger, "move"],
  [2.2, Z.trigger, Z.trigger, "trigger"],
  [3.6, Z.trigger, Z.process, "move"],
  [4.4, Z.process, Z.process, "process"],
  [JOURNEY, Z.process, Z.table, "move"],
];

/** Position d'un lot selon son âge (secondes depuis son entrée dans le tunnel). */
export function batchPosition(age) {
  let start = 0;
  for (const [end, z0, z1, phase] of LEGS) {
    if (age <= end) return { z: z0 + (z1 - z0) * easeInOut((age - start) / (end - start)), phase };
    start = end;
  }
  return { z: Z.table, phase: "done" };
}


/* ───────── Construction ───────── */

/** @param {ReturnType<import("./inputs.js").toTunnelInput>} input */
export function buildTunnel(input) {
  const rows = input.days.map((day) => day.rows);
  const maxRows = Math.max(1, ...rows);
  const cumulative = [0];
  rows.forEach((value, i) => cumulative.push(cumulative[i] + value));

  const rings = [];
  for (let z = 0; z <= Z.queue; z += 2.5) rings.push(ringZ([0, AXIS_Y, z], RADIUS, 8));

  return { input, maxRows, cumulative, rings };
}

/* ───────── Dessin ───────── */

function drawTube(frame, model) {
  const { palette } = frame;
  model.rings.forEach((ring) => {
    frame.line([...ring, ring[0]], { stroke: palette.lineStrong, lineWidth: 1.2, depthBias: 0.5 });
  });
  // Rails au sol et arêtes longitudinales
  for (const x of [-1.1, 1.1]) frame.line([[x, 0.15, 0], [x, 0.15, Z.queue]], { stroke: palette.line, lineWidth: 2, depthBias: 0.5 });
  for (let i = 0; i < 8; i += 2) {
    frame.line([model.rings[0][i], model.rings[model.rings.length - 1][i]], { stroke: palette.line, depthBias: 0.5 });
  }
}

function drawGate(frame, z, lit, label) {
  const { palette } = frame;
  const ring = ringZ([0, AXIS_Y, z], RADIUS + 0.15, 8);
  frame.line([...ring, ring[0]], { stroke: lit ? palette.dataStrong : palette.muted, lineWidth: lit ? 4 : 2 });
  frame.label([0, AXIS_Y + RADIUS + 0.15, z], label, { tone: lit ? palette.data : palette.lineStrong, offset: 12 });
}

function batchBox(frame, z, rows, model, { glow, alpha = 1 }) {
  const { palette } = frame;
  const width = 0.9 + (1.1 * rows) / model.maxRows;
  const shape = box([0, 0.3, z], [width, 0.8, 1.3]);
  const fill = glow ? mix(palette.data, palette.dataStrong, 0.6) : palette.data;
  [...shape.sides, shape.top].forEach((face) =>
    frame.polygon(face, { fill: withAlpha(fill, alpha), stroke: withAlpha(palette.dataStrong, alpha), lit: true }),
  );
}

/** @param {ReturnType<typeof buildTunnel>} model */
export function drawTunnel(frame, model, { time }) {
  const { palette } = frame;
  const days = model.input.days;
  const count = days.length;
  drawTube(frame, model);

  // Lots en cours de traversée
  const newest = Math.floor(time / CADENCE);
  const oldest = Math.max(0, Math.ceil((time - JOURNEY) / CADENCE));
  let atTrigger = false;
  let inProcess = false;

  for (let k = oldest; k <= newest; k += 1) {
    const day = days[k % count];
    const { z, phase } = batchPosition(time - k * CADENCE);
    if (phase === "done") continue;
    if (phase === "trigger") atTrigger = true;
    if (phase === "process") inProcess = true;
    batchBox(frame, z, day.rows, model, { glow: phase === "process" });
    if (phase === "process" || phase === "trigger") {
      frame.label([0.8, 1.1, z], [`Micro-batch n° ${(k % count) + 1}`, `${formatShortDate(day.date)} · ${formatInteger(day.rows)} lignes`], {
        tone: palette.data,
        offset: 26,
        compact: [`Lot n° ${(k % count) + 1} · ${formatShortDate(day.date)}`],
      });
    }
  }

  // File d'attente : les prochaines journées attendent à l'entrée
  for (let q = 1; q <= 4; q += 1) {
    const day = days[(newest + q) % count];
    batchBox(frame, Z.queue + q * 0.9, day.rows, model, { alpha: 0.35 - q * 0.06 });
  }

  // Stations
  frame.label([0, AXIS_Y + RADIUS, Z.source], ["Source", "journées data.gov.ma rejouées"], { offset: 12 });
  drawGate(frame, Z.trigger, atTrigger, ["Déclencheur (trigger)", "libère un lot à chaque tic"]);
  drawGate(frame, Z.process, inProcess, ["Traitement Spark", "même requête sur chaque lot"]);

  // Table de résultats : chaque lot traité s'y ajoute (le rejeu recommence après la dernière journée)
  const processed = Math.max(0, Math.floor((time - JOURNEY) / CADENCE) + 1);
  const inCycle = processed % count || (processed > 0 ? count : 0);
  const layers = Math.min(12, inCycle);
  for (let l = 0; l < layers; l += 1) {
    const slab = box([0, l * 0.14, Z.table - 1.2], [3.2, 0.12, 2]);
    frame.polygon(slab.top, { fill: withAlpha(palette.data, 0.35 + 0.05 * (l % 2)), stroke: palette.data, lit: true });
  }
  frame.label([0, layers * 0.14 + 0.1, Z.table - 1.2], [
    "Table de résultats",
    `${formatInteger(inCycle)} micro-batchs · ${formatInteger(model.cumulative[inCycle])} lignes`,
  ], { tone: palette.data, offset: 30, compact: [`Résultats : ${formatInteger(inCycle)} lots`] });

  frame.note("Tunnel, cadence et vitesse : Illustratif");
}

/* ───────── Textes ───────── */

const range = (values) => (values.length ? [Math.min(...values), Math.max(...values)] : null);

export const tunnelScene = {
  id: "tunnel",
  title: "Le tunnel des micro-batchs",
  shortTitle: "Micro-batchs",
  question: "Comment Spark Structured Streaming traite-t-il un flux de relevés ?",
  camera: { yaw: -36, pitch: 20, distance: 46, fov: 32, target: [0, 2, 17] },
  stillTime: 14.6,
  orbit: (time) => Math.sin(time * 0.1) * 6,
  build: buildTunnel,
  draw: drawTunnel,

  legend: (model) => [
    {
      swatch: "data",
      label: "Un bloc = une journée",
      detail: "Sa largeur suit le nombre de lignes de la journée.",
      kind: model.input.sources.flux,
    },
    {
      swatch: "outline",
      label: "Table de résultats",
      detail: "Grandit à chaque micro-batch traité.",
      kind: model.input.sources.flux,
    },
    {
      swatch: "muted",
      label: "Tunnel et cadence",
      detail: "Mise en scène : la vraie cadence dépend du trigger Spark.",
      kind: "illustrative",
    },
  ],

  facts: (model) => {
    const { days, status } = model.input;
    const rows = range(days.map((d) => d.rows));
    return {
      caption: model.input.label,
      columns: ["Information", "Valeur"],
      rows: [
        ["Journées à rejouer", formatInteger(days.length)],
        ["Période", days.length ? `${formatShortDate(days[0].date)} → ${formatShortDate(days[days.length - 1].date)}` : NOT_SPECIFIED],
        ["Lignes par journée", rows ? `${formatInteger(rows[0])} à ${formatInteger(rows[1])}` : NOT_SPECIFIED],
        ["État du flux (service)", STREAM_STATE_LABELS[status.state] ?? NOT_SPECIFIED],
        ["Micro-batchs traités (service)", formatInteger(status.microBatches)],
        ["Dernier relevé (service)", status.lastReading ?? NOT_SPECIFIED],
      ],
    };
  },

  describe: (model) =>
    `Tunnel illustratif : ${model.input.days.length} journées entrent une à une, attendent le déclencheur, ` +
    "sont traitées par Spark puis s'ajoutent à la table de résultats.",
};
