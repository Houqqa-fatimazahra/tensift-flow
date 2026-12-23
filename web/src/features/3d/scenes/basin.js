/**
 * SCÈNE 1 : le bassin du Tensift en relief avec ses barrages.
 *
 * Réel (si les services le sont) : noms, capacités normales, taux de remplissage et réserve du dernier relevé.
 * Illustratif : le relief, le tracé des oueds et l'emplacement des barrages sur le relief.
 * Aucun relief réel n'est importé : la scène explique « une réserve par barrage », pas la géographie exacte.
 */

import { box, easeOutCubic, mix, pointOnPath, prism, withAlpha } from "../engine/index.js";
import { formatMm3, formatPercent, formatShortDate } from "../../../lib/format.js";
import { shorten } from "./format.js";

/* ───────── Relief illustratif ───────── */

const GRID = { x0: -14, x1: 14, z0: -8, z1: 10, step: 1 };
const TUBE_HEIGHT = 3.4; // hauteur du tube = 100 % de la capacité normale

/** Altitude illustrative : chaîne montagneuse au sud (fond de scène), plaine au nord. */
export function terrainHeight(x, z) {
  const ridge = 4.4 * Math.exp(-((z - 7) ** 2) / 7) * (0.75 + 0.25 * Math.sin(x * 0.45));
  const hills = 0.3 * Math.sin(x * 0.7 + z * 0.5) + 0.2 * Math.cos(x * 0.3 - z * 0.8);
  return Math.max(0, ridge + hills + 0.25);
}

/** Tracé illustratif de l'oued principal, d'est (droite) en ouest (gauche). */
const riverZ = (x) => -4 + 0.7 * Math.sin(x * 0.32);

const onGround = (x, z, lift = 0.06) => [x, terrainHeight(x, z) + lift, z];

/* ───────── Construction (fonction pure) ───────── */

/**
 * @param {ReturnType<import("./inputs.js").toBasinInput>} input
 */
export function buildBasin(input) {
  const quads = [];
  for (let x = GRID.x0; x < GRID.x1; x += GRID.step) {
    for (let z = GRID.z0; z < GRID.z1; z += GRID.step) {
      const corners = [
        [x, terrainHeight(x, z), z],
        [x + 1, terrainHeight(x + 1, z), z],
        [x + 1, terrainHeight(x + 1, z + 1), z + 1],
        [x, terrainHeight(x, z + 1), z + 1],
      ];
      quads.push({ corners, height: corners.reduce((sum, c) => sum + c[1], 0) / 4 });
    }
  }
  const maxHeight = Math.max(...quads.map((q) => q.height));

  const mainRiver = [];
  for (let x = GRID.x1 - 1; x >= GRID.x0; x -= 1) mainRiver.push(onGround(x, riverZ(x)));

  const capacities = input.dams.map((d) => d.capacite_mm3).filter((c) => typeof c === "number");
  const maxCapacity = capacities.length ? Math.max(...capacities) : 1;
  const count = input.dams.length;

  const dams = input.dams.map((dam, i) => {
    // Un affluent par barrage, réparti régulièrement d'ouest en est (emplacement illustratif).
    const x = -10 + (20 * (i + 0.5)) / count;
    const tributary = Array.from({ length: 9 }, (_, j) => {
      const z = 9.5 + ((riverZ(x) - 9.5) * j) / 8;
      return onGround(x + 0.7 * Math.sin(j * 0.8 + i), z);
    });
    const site = pointOnPath(tributary, 0.5);
    const capacity = typeof dam.capacite_mm3 === "number" ? dam.capacite_mm3 : null;
    return {
      ...dam,
      tributary,
      site,
      radius: capacity ? 0.4 + 0.55 * Math.sqrt(capacity / maxCapacity) : 0.6,
      level: typeof dam.taux_pct === "number" ? Math.min(1, Math.max(0, dam.taux_pct / 100)) : null,
    };
  });

  return { input, quads, maxHeight, mainRiver, dams };
}

/* ───────── Dessin ───────── */

function drawTerrain(frame, model) {
  const { palette } = frame;
  for (const quad of model.quads) {
    frame.polygon(quad.corners, {
      fill: mix(palette.surface, palette.surfaceRaised, quad.height / model.maxHeight),
      stroke: palette.line,
      lit: true,
      depthBias: 0.4, // le sol passe toujours derrière ce qui est posé dessus
    });
  }
}

function drawRivers(frame, model, time) {
  const { palette } = frame;
  const flowColor = withAlpha(palette.data, 0.55);
  frame.line(model.mainRiver, { stroke: flowColor, lineWidth: 3, depthBias: 0.3 });
  model.dams.forEach((dam) => frame.line(dam.tributary, { stroke: flowColor, lineWidth: 1.5, depthBias: 0.3 }));

  // Écoulement illustratif : des points descendent les affluents puis suivent l'oued vers l'ouest.
  model.dams.forEach((dam, i) => {
    for (let k = 0; k < 3; k += 1) {
      const t = (time * 0.08 + k / 3 + i * 0.13) % 1;
      frame.dot(pointOnPath(dam.tributary, t), 0.09, { fill: palette.dataStrong, alpha: 0.8 });
    }
  });
  for (let k = 0; k < 10; k += 1) {
    frame.dot(pointOnPath(model.mainRiver, (time * 0.04 + k / 10) % 1), 0.11, { fill: palette.dataStrong, alpha: 0.8 });
  }
}

function drawDam(frame, dam, index, time) {
  const { palette } = frame;
  const [x, y, z] = dam.site;

  // Mur du barrage en travers de l'affluent.
  const wall = box([x, y - 0.1, z], [dam.radius * 2.6, 0.55, 0.35]);
  [...wall.sides, wall.top].forEach((face) =>
    frame.polygon(face, { fill: palette.surfaceRaised, stroke: palette.lineStrong, lit: true }),
  );

  // Tube de verre : sa hauteur représente 100 % de la capacité normale.
  const tube = prism([x, y + 0.45, z], dam.radius, TUBE_HEIGHT, 14);
  tube.sides.forEach((face) =>
    frame.polygon(face, { fill: withAlpha(palette.data, 0.05), stroke: withAlpha(palette.lineStrong, 0.9) }),
  );
  frame.line([...tube.top, tube.top[0]], { stroke: palette.muted, lineWidth: 1, dash: [4, 3] });

  // Eau : remplit le tube jusqu'au taux du dernier relevé (montée animée à l'apparition).
  if (dam.level !== null && dam.level > 0) {
    const shown = dam.level * easeOutCubic((time - index * 0.25) / 2.2);
    if (shown > 0.005) {
      const water = prism([x, y + 0.45, z], dam.radius * 0.86, TUBE_HEIGHT * shown, 14);
      water.sides.forEach((face) =>
        frame.polygon(face, { fill: withAlpha(palette.data, 0.75), lit: true, depthBias: -0.01 }),
      );
      frame.polygon(water.top, { fill: withAlpha(palette.dataStrong, 0.9), depthBias: -0.02 });
    }
  }

  frame.label(
    [x, y + 0.45 + TUBE_HEIGHT, z],
    [shorten(dam.name, 28), `${formatPercent(dam.taux_pct)} · ${formatMm3(dam.reserve_mm3)}`],
    { tone: palette.data, offset: 16, compact: [`${shorten(dam.name, 14)} · ${formatPercent(dam.taux_pct)}`] },
  );
}

/** @param {ReturnType<typeof buildBasin>} model */
export function drawBasin(frame, model, { time }) {
  drawTerrain(frame, model);
  drawRivers(frame, model, time);
  model.dams.forEach((dam, i) => drawDam(frame, dam, i, time));

  frame.label(onGround(9.5, 7.4, 0.2), ["Montagnes au sud", "relief illustratif"], { offset: 10 });
  frame.label(model.mainRiver[model.mainRiver.length - 1], ["Oued Tensift", "vers l'Atlantique"], { offset: 10 });
  frame.note("Relief, oueds et emplacements : Illustratif");
}

/* ───────── Textes ───────── */

export const basinScene = {
  id: "basin",
  title: "Le bassin du Tensift en relief",
  shortTitle: "Bassin",
  question: "Quelle part de sa capacité chaque barrage contient-il au dernier relevé ?",
  camera: { yaw: -15, pitch: 34, distance: 34, fov: 38, target: [0, 1.4, 1] },
  stillTime: 12,
  orbit: (time) => Math.sin(time * 0.12) * 10,
  build: buildBasin,
  draw: drawBasin,

  legend: (model) => [
    {
      swatch: "data",
      label: "Niveau d'eau",
      detail: "Taux de remplissage du dernier relevé de chaque barrage.",
      kind: model.input.sources.mesures,
    },
    {
      swatch: "outline",
      label: "Tube complet = 100 %",
      detail: "Capacité normale ; la largeur du tube suit la capacité.",
      kind: model.input.sources.barrages,
    },
    {
      swatch: "muted",
      label: "Relief, oueds, emplacements",
      detail: "Mise en scène, pas une carte du bassin.",
      kind: "illustrative",
    },
  ],

  facts: (model) => ({
    caption: `Dernier relevé par barrage (${formatShortDate(model.input.date)})`,
    columns: ["Barrage", "Capacité", "Réserve", "Taux", "Date"],
    rows: model.dams.map((dam) => [
      dam.name,
      formatMm3(dam.capacite_mm3),
      formatMm3(dam.reserve_mm3),
      formatPercent(dam.taux_pct),
      formatShortDate(dam.date),
    ]),
  }),

  describe: (model) =>
    `Bassin du Tensift en relief illustratif avec ${model.dams.length} barrages. ` +
    model.dams.map((dam) => `${dam.name} : ${formatPercent(dam.taux_pct)}`).join(" ; ") +
    ".",
};
