/**
 * ADAPTATEURS : réponse de l'API (contrat, snake_case) → données attendues par chaque module.
 *
 * Ils sont le seul endroit qui connaît à la fois le format du backend et celui de l'interface.
 * Si le backend Spark renomme un champ, seul l'adaptateur concerné change ; aucun composant n'est touché.
 * Fonctions pures : testables sans navigateur.
 */

import { CLEAN_SCHEMA } from "../features/spark-sql/model/contract.js";
import { readMeta } from "./common.js";

/* ───────────── Référentiel et mesures ───────────── */

/** GET /barrages → [{ id, name, capacite_mm3 }] */
export function toBarrages({ data, meta }) {
  return {
    ...readMeta(meta),
    items: data.map((b) => ({ id: b.id, name: b.nom, capacite_mm3: b.capacite_mm3 })),
  };
}

/** GET /mesures → lignes de la table propre (déjà au format CLEAN_SCHEMA) */
export function toMeasures({ data, meta }) {
  return { ...readMeta(meta), rows: data.lignes, schema: CLEAN_SCHEMA };
}

/** GET /mesures/calendrier → liste de dates ISO */
export function toCalendar({ data, meta }) {
  return { ...readMeta(meta), days: data.jours };
}

/* ───────────── Streaming ───────────── */

/** GET /streaming/source → source du module Streaming */
export function toStreamSource({ data, meta }) {
  return {
    ...readMeta(meta),
    label: data.libelle,
    note: data.note,
    days: data.jours.map((day) => ({ date: day.date, rows: day.lignes })),
  };
}

/**
 * GET /streaming/status (et réponse des commandes du flux) → état du flux.
 * Les champs du pilotage (vitesse, jours traités…) n'existent que dans la réponse du backend Spark :
 * absents (faux backend), ils valent null.
 */
export function toStreamStatus({ data, meta }) {
  return {
    ...readMeta(meta),
    state: data.etat,
    lastReading: data.dernier_releve,
    microBatches: data.micro_batchs,
    speed: data.vitesse ?? null,
    processedDays: data.jours_traites ?? null,
    totalDays: data.jours_a_rejouer ?? null,
    depositedFiles: data.fichiers_deposes ?? null,
    lastBatch: data.dernier_micro_batch ?? null,
    replayFinished: data.rejeu_termine ?? null,
    progress: data.progression ?? null,
    error: data.erreur ?? null,
  };
}

/* ───────────── Spark SQL ───────────── */

/** GET /sql/extrait → source du module Spark SQL */
export function toSqlSource({ data, meta }) {
  return {
    ...readMeta(meta),
    label: data.libelle,
    dams: data.barrages.map((b) => ({ id: b.id, name: b.nom, column: b.colonne, capacite_mm3: b.capacite_mm3 })),
    files: data.fichiers.map((f) => ({ name: f.nom, year: f.annee, month: f.mois, dateFormat: f.format_date })),
    rawRows: data.lignes_brutes,
  };
}

/** GET /sql/bassin-jour → lignes au format DAILY_SCHEMA */
export function toBasinDaily({ data, meta }) {
  return { ...readMeta(meta), rows: data.lignes };
}

/* ───────────── MLlib ───────────── */

/** GET /mllib/modele → état du modèle (null = « Non précisé » dans l'interface) */
export function toModelStatus({ data, meta }) {
  return {
    ...readMeta(meta),
    trained: data.entraine,
    chosenModel: data.modele_retenu,
    horizonDays: data.horizon_jours,
    trainedAt: data.entraine_le,
    metrics: { ...data.metriques },
    baseline: { ...data.reference_naive },
  };
}

/** GET /mllib/previsions → lignes au format PREDICTION_SCHEMA */
export function toPredictions({ data, meta }) {
  return { ...readMeta(meta), rows: data.lignes };
}

/**
 * Entrée du module MLlib, composée de deux réponses : la table propre et le calendrier.
 * Les données sont illustratives dès que l'une des deux l'est.
 */
export function toMlInput(measures, calendar) {
  return {
    illustrative: measures.illustrative || calendar.illustrative,
    label: measures.illustrative ? "Table propre de démonstration et calendrier du dataset" : "Table propre Spark et calendrier du dataset",
    cleanRows: measures.rows,
    schema: measures.schema,
    calendar: calendar.days,
  };
}

/* ───────────── Décision ───────────── */

/** GET /decisions → entrée du module Décision */
export function toDecisionInput({ data, meta }) {
  return {
    ...readMeta(meta),
    observedKind: data.nature_observations,
    forecastKind: data.nature_previsions,
    horizonLabels: data.horizon,
    officialThresholds: {
      watch: data.seuils_officiels.vigilance,
      alert: data.seuils_officiels.alerte,
      source: data.seuils_officiels.source,
    },
    scenarioThresholds: { watch: data.seuils_scenario.vigilance, alert: data.seuils_scenario.alerte },
    dams: data.barrages.map((b) => ({
      id: b.id,
      name: b.nom,
      capacite_mm3: b.capacite_mm3,
      taux_actuel: b.taux_actuel,
      taux_prevus: b.taux_prevus,
    })),
  };
}

/* ───────────── Pipeline ───────────── */

/** GET /pipeline/status → voyants du rail */
export function toPipelineStatus({ data, meta }) {
  return { ...readMeta(meta), statuses: { ...data.etapes } };
}
