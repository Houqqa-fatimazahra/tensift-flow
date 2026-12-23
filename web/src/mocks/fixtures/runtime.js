/**
 * États fictifs du flux, du modèle et du pipeline.
 * Aucune métrique ni aucun modèle ne sont inventés : tout ce qui dépend d'un entraînement réel vaut null.
 */

/** GET /streaming/status */
export const STREAM_STATUS = {
  etat: "paused",
  dernier_releve: "Jour 42 du rejeu",
  micro_batchs: 42,
};

/** GET /mllib/modele */
export const MODEL = {
  entraine: false,
  modele_retenu: null,
  horizon_jours: null,
  entraine_le: null,
  metriques: { rmse: null, mae: null, r2: null },
  reference_naive: { rmse: null, mae: null, r2: null },
};

/** GET /pipeline/status */
export const PIPELINE = {
  etapes: {
    collecte: "done",
    streaming: "paused",
    sql: "done",
    mllib: "done",
    application: "active",
    decision: "active",
  },
};
