/**
 * FAUX BACKEND (mode « mock »).
 *
 * Il répond à chaque endpoint avec des données conformes à api/contract.js, toujours marquées
 * meta.kind = "illustrative". Les tables calculées (mesures, agrégats) sont produites en rejouant
 * dans le navigateur les transformations du module Spark SQL sur l'extrait fictif : une simulation de Spark.
 *
 * Ce fichier et le dossier fixtures/ disparaîtront quand tous les endpoints seront servis par Spark.
 */

import { runSqlPipeline } from "../features/spark-sql/model/transforms.js";
import { CALENDAR_DAYS, DAMS_IN_DATASET } from "./fixtures/calendar.js";
import { DECISIONS } from "./fixtures/decisions.js";
import { MODEL, PIPELINE, STREAM_STATUS } from "./fixtures/runtime.js";
import { SQL_EXTRACT } from "./fixtures/sqlExtract.js";

/** Enveloppe commune de toutes les réponses. */
function envelope(data) {
  return { data, meta: { source: "mock", kind: "illustrative", generated_at: new Date().toISOString() } };
}

/** Extrait au format attendu par les transformations du module Spark SQL. */
function extractAsTransformInput() {
  return {
    dams: SQL_EXTRACT.barrages.map((b) => ({ id: b.id, column: b.colonne, capacite_mm3: b.capacite_mm3 })),
    files: SQL_EXTRACT.fichiers.map((f) => ({ name: f.nom, year: f.annee, month: f.mois })),
    rawRows: SQL_EXTRACT.lignes_brutes,
  };
}

/** Résultat Spark simulé, calculé une seule fois. */
let simulatedSpark = null;
function spark() {
  simulatedSpark ??= runSqlPipeline(extractAsTransformInput());
  return simulatedSpark;
}

/** Copie profonde : un composant ne peut pas modifier les fixtures par erreur. */
const copy = (value) => structuredClone(value);

const HANDLERS = {
  barrages: () => DECISIONS.barrages.map(({ id, nom, capacite_mm3 }) => ({ id, nom, capacite_mm3 })),

  mesures: ({ barrage_id } = {}) => ({
    lignes: spark()
      .quality.clean.filter((row) => !barrage_id || row.barrage_id === barrage_id)
      .map(({ date, barrage_id: id, reserve_mm3, taux_pct, capacite_mm3 }) => ({
        date,
        barrage_id: id,
        reserve_mm3,
        taux_pct,
        capacite_mm3,
      })),
  }),

  calendrier: () => ({ jours: CALENDAR_DAYS }),

  streamingSource: () => ({
    libelle: "Calendrier du dataset Tensift (août à novembre 2026)",
    note: "Lignes simulées : une par barrage et par jour. Valeurs des relevés non utilisées ici.",
    jours: CALENDAR_DAYS.map((date) => ({ date, lignes: DAMS_IN_DATASET })),
  }),

  streamingStatus: () => copy(STREAM_STATUS),

  // Commandes du flux : en mode simulé, le module Streaming pilote sa propre simulation (useStreamingSimulation)
  // et n'appelle pas ces endpoints. Ils répondent tout de même, sans effet, pour que le catalogue reste complet.
  streamingStart: () => copy(STREAM_STATUS),
  streamingPause: () => copy(STREAM_STATUS),
  streamingResume: () => copy(STREAM_STATUS),
  streamingStop: () => copy(STREAM_STATUS),
  streamingSpeed: () => copy(STREAM_STATUS),
  streamingReset: () => copy(STREAM_STATUS),

  sqlExtract: () => copy(SQL_EXTRACT),

  sqlDaily: () => ({ lignes: copy(spark().daily) }),

  mlModel: () => copy(MODEL),

  mlPredictions: () => ({ lignes: [] }), // modèle non entraîné : aucune prévision

  decisions: () => copy(DECISIONS),

  pipelineStatus: () => copy(PIPELINE),
};

/**
 * Répond à un endpoint comme le ferait le backend.
 * @param {string} key clé de api/endpoints.js
 * @param {Record<string, string>} params paramètres de requête
 */
export function handleMock(key, params) {
  const handler = HANDLERS[key];
  if (!handler) throw new Error(`Aucune réponse simulée pour l'endpoint « ${key} »`);
  return envelope(handler(params));
}
