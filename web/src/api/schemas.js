/**
 * Schémas du contenu (`data`) de chaque réponse, vérifiés par le client.
 *
 * Ils sont construits à partir des contrats des modules (mêmes tables, mêmes colonnes) :
 * une réponse Spark qui ne respecte pas le format attendu est refusée avant d'atteindre l'interface.
 *
 * Notation :
 *   "string" | "number" | "boolean"      type obligatoire
 *   "string?" | "number?"                 type ou null
 *   { enum: [...] }                       valeur parmi une liste
 *   { array: <schéma> }                   tableau dont chaque élément respecte le schéma
 *   { fields: { nom: <schéma> } }         objet avec ces champs (d'autres champs sont tolérés)
 *   { values: <schéma>, keys: [...] }     objet dont chaque clé listée existe et respecte le schéma
 */

import { CLEAN_SCHEMA, DAILY_SCHEMA } from "../features/spark-sql/model/contract.js";
import { PREDICTION_SCHEMA } from "../features/mllib/model/contract.js";
import { PIPELINE_STEPS, STEP_STATUS_LABELS, STREAM_STATE_LABELS } from "../app/pipeline.js";

/* ───────────── Conversion des contrats de tables ───────────── */

const SPARK_TO_JSON = { DATE: "string", STRING: "string", DOUBLE: "number", INT: "number" };
const UI_TO_JSON = { date: "string", text: "string", number: "number", integer: "number" };

/** Colonnes d'un contrat de table Spark (CLEAN_SCHEMA, DAILY_SCHEMA) → schéma d'une ligne. */
function rowFromSparkSchema(columns) {
  return {
    fields: Object.fromEntries(
      columns.map((column) => [column.key, SPARK_TO_JSON[column.sparkType] + (column.nullable ? "?" : "")]),
    ),
  };
}

/** Colonnes d'un contrat d'affichage (PREDICTION_SCHEMA) → schéma d'une ligne. */
function rowFromUiSchema(columns) {
  return { fields: Object.fromEntries(columns.map((column) => [column.key, UI_TO_JSON[column.type]])) };
}

const METRICS = { fields: { rmse: "number?", mae: "number?", r2: "number?" } };

/* ───────────── Schéma de chaque endpoint ───────────── */

export const DATA_SCHEMAS = {
  barrages: { array: { fields: { id: "string", nom: "string", capacite_mm3: "number" } } },

  mesures: { fields: { lignes: { array: rowFromSparkSchema(CLEAN_SCHEMA) } } },

  calendrier: { fields: { jours: { array: "string" } } },

  streamingSource: {
    fields: { libelle: "string", note: "string", jours: { array: { fields: { date: "string", lignes: "number" } } } },
  },

  streamingStatus: {
    fields: { etat: { enum: Object.keys(STREAM_STATE_LABELS) }, dernier_releve: "string?", micro_batchs: "number" },
  },

  sqlExtract: {
    fields: {
      libelle: "string",
      barrages: { array: { fields: { id: "string", nom: "string", colonne: "string", capacite_mm3: "number" } } },
      fichiers: {
        array: {
          fields: { nom: "string", annee: "number", mois: "number", format_date: { enum: ["jour", "serie_excel"] } },
        },
      },
      lignes_brutes: { array: { fields: { fichier: "string", date_brute: "string" } } },
    },
  },

  sqlDaily: { fields: { lignes: { array: rowFromSparkSchema(DAILY_SCHEMA) } } },

  mlModel: {
    fields: {
      entraine: "boolean",
      modele_retenu: "string?",
      horizon_jours: "number?",
      entraine_le: "string?",
      metriques: METRICS,
      reference_naive: METRICS,
    },
  },

  mlPredictions: { fields: { lignes: { array: rowFromUiSchema(PREDICTION_SCHEMA) } } },

  decisions: {
    fields: {
      nature_observations: { enum: ["real", "illustrative"] },
      nature_previsions: { enum: ["prediction", "illustrative"] },
      horizon: { array: "string" },
      seuils_officiels: { fields: { vigilance: "number?", alerte: "number?", source: "string?" } },
      seuils_scenario: { fields: { vigilance: "number", alerte: "number" } },
      barrages: {
        array: {
          fields: {
            id: "string",
            nom: "string",
            capacite_mm3: "number",
            taux_actuel: "number",
            taux_prevus: { array: "number" },
          },
        },
      },
    },
    // Règle transversale : une colonne prévue par période d'horizon.
    check: (data) => {
      const bad = data.barrages.find((b) => b.taux_prevus.length !== data.horizon.length);
      return bad ? `barrages[${bad.id}].taux_prevus doit contenir ${data.horizon.length} valeurs (une par période)` : null;
    },
  },

  pipelineStatus: {
    fields: {
      etapes: { keys: PIPELINE_STEPS.map((step) => step.id), values: { enum: Object.keys(STEP_STATUS_LABELS) } },
    },
  },
};

/* ───────────── Validation ───────────── */

function typeError(path, expected) {
  return `${path} doit être ${expected}`;
}

/**
 * Vérifie une valeur contre un schéma.
 * @returns {string|null} premier écart trouvé (avec son chemin), ou null si la valeur est conforme
 */
export function validate(value, schema, path = "data") {
  if (typeof schema === "string") {
    const nullable = schema.endsWith("?");
    const type = nullable ? schema.slice(0, -1) : schema;
    if (value === null || value === undefined) return nullable ? null : typeError(path, `un ${type} (valeur absente)`);
    if (type === "number" && (typeof value !== "number" || Number.isNaN(value))) return typeError(path, "un nombre");
    if (type !== "number" && typeof value !== type) return typeError(path, `un ${type}`);
    return null;
  }

  if (schema.enum) return schema.enum.includes(value) ? null : typeError(path, `l'une des valeurs ${schema.enum.join(", ")}`);

  if (schema.array) {
    if (!Array.isArray(value)) return typeError(path, "un tableau");
    for (let i = 0; i < value.length; i += 1) {
      const problem = validate(value[i], schema.array, `${path}[${i}]`);
      if (problem) return problem;
    }
    return null;
  }

  if (value === null || typeof value !== "object" || Array.isArray(value)) return typeError(path, "un objet");

  if (schema.fields) {
    for (const [name, fieldSchema] of Object.entries(schema.fields)) {
      const problem = validate(value[name], fieldSchema, `${path}.${name}`);
      if (problem) return problem;
    }
  }

  if (schema.keys) {
    for (const key of schema.keys) {
      const problem = validate(value[key], schema.values, `${path}.${key}`);
      if (problem) return problem;
    }
  }

  return null;
}

/**
 * Vérifie le contenu d'une réponse pour un endpoint donné.
 * @returns {string|null}
 */
export function validateData(endpointKey, data) {
  const schema = DATA_SCHEMAS[endpointKey];
  if (!schema) return null;
  return validate(data, schema) ?? schema.check?.(data) ?? null;
}
