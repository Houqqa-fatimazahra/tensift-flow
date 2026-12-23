/**
 * CONTRAT DE L'API : ce que le backend Spark doit renvoyer pour chaque endpoint.
 *
 * Les faux réponses (src/mocks) respectent exactement ce contrat ; le vrai backend devra le respecter aussi.
 * Noms de champs en français et en snake_case, comme les tables Spark et l'API FastAPI existante.
 * Les schémas de tables reprennent les contrats des modules :
 *   - table propre : CLEAN_SCHEMA (features/spark-sql/model/contract.js)
 *   - agrégats par jour : DAILY_SCHEMA (même fichier)
 *   - prévisions : PREDICTION_SCHEMA (features/mllib/model/contract.js)
 *
 * ─── Enveloppe commune ──────────────────────────────────────────────────────────
 * {
 *   data: <contenu propre à l'endpoint>,
 *   meta: {
 *     source: "spark" | "mock",
 *     kind: "real" | "prediction" | "illustrative",   // nature des données → badges de l'interface
 *     generated_at: "2026-12-20T17:00:00Z"            // date de production de la réponse
 *   }
 * }
 *
 * ─── GET /barrages ──────────────────────────────────────────────────────────────
 * data: [{ id: "yacoub-el-mansour", nom: "Yacoub El Mansour", capacite_mm3: 57.45 }]
 *
 * ─── GET /mesures ───────────────────────────────────────────────────────────────
 * data: { lignes: [{ date: "2026-09-01", barrage_id, reserve_mm3, taux_pct, capacite_mm3 }] }   ← CLEAN_SCHEMA
 *
 * ─── GET /mesures/calendrier ────────────────────────────────────────────────────
 * data: { jours: ["2026-08-01", …, "2026-11-30"] }
 *
 * ─── GET /streaming/source ──────────────────────────────────────────────────────
 * data: { libelle, note, jours: [{ date: "2026-08-01", lignes: 5 }] }
 *
 * ─── GET /streaming/status ──────────────────────────────────────────────────────
 * data: { etat: "running" | "paused" | "stopped", dernier_releve: string | null, micro_batchs: number }
 *
 * ─── GET /sql/extrait ───────────────────────────────────────────────────────────
 * data: {
 *   libelle,
 *   barrages: [{ id, nom, colonne: "a", capacite_mm3 }],
 *   fichiers: [{ nom: "….xlsx", annee: 2026, mois: 9, format_date: "jour" | "serie_excel" }],
 *   lignes_brutes: [{ fichier, date_brute, reserve_a, taux_a, … }]       ← format large des fichiers
 * }
 *
 * ─── GET /sql/bassin-jour ───────────────────────────────────────────────────────
 * data: { lignes: [{ date, nb_barrages, reserve_totale_mm3, capacite_mm3, taux_bassin_pct, variation_mm3 }] }  ← DAILY_SCHEMA
 *
 * ─── GET /mllib/modele ──────────────────────────────────────────────────────────
 * data: {
 *   entraine: boolean,
 *   modele_retenu: string | null,          // "LinearRegression" (Spark MLlib)
 *   horizon_jours: number | null,
 *   entraine_le: string | null,            // date ISO
 *   metriques: { rmse: number | null, mae: number | null, r2: number | null },
 *   reference_naive: { rmse: number | null, mae: number | null, r2: number | null }
 * }
 *
 * ─── GET /mllib/previsions ──────────────────────────────────────────────────────
 * data: { lignes: [{ date_reference, barrage_id, horizon_j, date_prevue, taux_actuel_pct, taux_prevu_pct, modele }],
 *         non_prevus: [...] }  ← PREDICTION_SCHEMA
 *
 * ─── GET /decisions ─────────────────────────────────────────────────────────────
 * data: {
 *   nature_observations: "real" | "illustrative",
 *   nature_previsions: "prediction" | "illustrative",
 *   horizon: ["J+1"] (vide tant qu'un barrage n'est pas prévisible),
 *   seuils_officiels: { vigilance: number | null, alerte: number | null, source: string | null },
 *   seuils_scenario: { vigilance: number, alerte: number },      // valeurs de départ du « Et si ? »
 *   barrages: [{ id, nom, capacite_mm3, taux_actuel, taux_prevus: [number, …] }]
 * }
 *
 * ─── GET /pipeline/status ───────────────────────────────────────────────────────
 * data: { etapes: { collecte: "done", streaming: "active", sql: "idle", mllib, application, decision } }
 */

export const DATA_KINDS = ["real", "prediction", "illustrative"];
export const DATA_SOURCES = ["spark", "mock"];

/**
 * Vérifie qu'une réponse a bien la forme de l'enveloppe { data, meta }.
 * @returns {string|null} message d'erreur, ou null si la réponse est conforme
 */
export function validateEnvelope(response) {
  if (!response || typeof response !== "object") return "réponse vide";
  if (!("data" in response)) return "champ « data » absent";
  if (!response.meta || typeof response.meta !== "object") return "champ « meta » absent";
  if (!DATA_KINDS.includes(response.meta.kind)) return `meta.kind inconnu : ${response.meta.kind}`;
  if (!DATA_SOURCES.includes(response.meta.source)) return `meta.source inconnu : ${response.meta.source}`;
  return null;
}
