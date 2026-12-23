/**
 * Entrées des scènes, construites à partir des données déjà adaptées par la couche de données
 * (adapters/index.js). Les scènes ne lisent jamais l'API ni les fixtures : elles reçoivent ces objets.
 *
 * Chaque entrée garde la nature de chaque source (real / prediction / illustrative),
 * pour que l'interface affiche le bon badge à côté de la scène.
 */

import { PIPELINE_STEPS, STEP_STATUS_LABELS } from "../../../app/pipeline.js";

/** Nature globale : illustrative dès qu'une source l'est. */
export function combineKinds(...kinds) {
  if (kinds.includes("illustrative")) return "illustrative";
  if (kinds.includes("prediction")) return "prediction";
  return "real";
}

/**
 * Scène 1 : référentiel des barrages + dernière mesure de chaque barrage (table propre, CLEAN_SCHEMA).
 * @param {{ items: {id, name, capacite_mm3}[], kind: string }} barrages  sortie de toBarrages
 * @param {{ rows: {date, barrage_id, reserve_mm3, taux_pct}[], kind: string }} measures  sortie de toMeasures
 */
export function toBasinInput(barrages, measures) {
  const latest = new Map();
  for (const row of measures.rows) {
    const current = latest.get(row.barrage_id);
    if (!current || row.date > current.date) latest.set(row.barrage_id, row);
  }

  const dams = barrages.items.map((dam) => {
    const measure = latest.get(dam.id);
    return {
      id: dam.id,
      name: dam.name,
      capacite_mm3: dam.capacite_mm3,
      taux_pct: measure?.taux_pct ?? null,
      reserve_mm3: measure?.reserve_mm3 ?? null,
      date: measure?.date ?? null,
    };
  });

  const dates = dams.map((dam) => dam.date).filter(Boolean);
  return {
    sources: { barrages: barrages.kind, mesures: measures.kind },
    kind: combineKinds(barrages.kind, measures.kind),
    date: dates.length ? dates.reduce((a, b) => (a > b ? a : b)) : null,
    dams,
  };
}

/**
 * Scène 2 : journées à rejouer (GET /streaming/source) + état du flux (GET /streaming/status).
 */
export function toTunnelInput(source, status) {
  return {
    sources: { flux: source.kind, etat: status.kind },
    kind: combineKinds(source.kind, status.kind),
    label: source.label,
    days: source.days,
    status: { state: status.state, lastReading: status.lastReading, microBatches: status.microBatches },
  };
}

/**
 * Scène 3 : voyants du pipeline (GET /pipeline/status) + barrages, qui servent de partitions.
 * Les étapes suivent l'ordre unique PIPELINE_STEPS (le même que le rail).
 */
export function toFactoryInput(pipeline, barrages) {
  return {
    sources: { pipeline: pipeline.kind, barrages: barrages.kind },
    kind: combineKinds(pipeline.kind, barrages.kind),
    steps: PIPELINE_STEPS.map((step) => {
      const status = pipeline.statuses[step.id] ?? "idle";
      return { id: step.id, label: step.label, status, statusLabel: STEP_STATUS_LABELS[status] ?? status };
    }),
    partitions: barrages.items.map((dam) => ({ id: dam.id, name: dam.name })),
  };
}
