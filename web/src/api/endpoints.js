/**
 * Catalogue des endpoints de l'API Tensift Flow.
 *
 * Chaque entrée : chemin HTTP (sous VITE_API_BASE_URL) et description de la réponse.
 * Le format exact de chaque réponse est décrit dans contract.js.
 * Les endpoints sont en GET, sauf les commandes du flux (method: "POST") ; tous renvoient l'enveloppe { data, meta }.
 * `schema` : clé du schéma de réponse dans schemas.js quand elle diffère de la clé de l'endpoint.
 * `spark: true` : endpoint servi par le backend Spark (données réelles). Tous les endpoints le sont désormais ;
 * le faux backend ne sert plus qu'en mode « mock » (interface sans backend).
 */
export const ENDPOINTS = {
  // ---- Système (déjà servis par le backend FastAPI existant) ----
  health: { path: "/health", alwaysReal: true, raw: true, description: "État du backend" },

  // ---- Référentiel et mesures ----
  barrages: { spark: true, path: "/barrages", description: "Liste des barrages et capacités normales" },
  mesures: { spark: true, path: "/mesures", description: "Table propre : une ligne par jour et par barrage" },
  calendrier: { spark: true, path: "/mesures/calendrier", description: "Jours couverts par le jeu de données" },

  // ---- Streaming ----
  streamingSource: { spark: true, path: "/streaming/source", description: "Journées à rejouer dans le flux" },
  streamingStatus: { spark: true, path: "/streaming/status", description: "État du flux Structured Streaming" },

  // ---- Commandes du flux (le backend pilote le rejoueur et le job Spark) : réponse = état du flux ----
  streamingStart: { spark: true, path: "/streaming/start", method: "POST", schema: "streamingStatus", description: "Démarre le flux" },
  streamingPause: { spark: true, path: "/streaming/pause", method: "POST", schema: "streamingStatus", description: "Met le rejeu en pause" },
  streamingResume: { spark: true, path: "/streaming/resume", method: "POST", schema: "streamingStatus", description: "Reprend le rejeu" },
  streamingStop: { spark: true, path: "/streaming/stop", method: "POST", schema: "streamingStatus", description: "Arrête le flux" },
  streamingSpeed: { spark: true, path: "/streaming/speed", method: "POST", schema: "streamingStatus", description: "Change la vitesse (corps : { vitesse })" },
  streamingReset: { spark: true, path: "/streaming/reset", method: "POST", schema: "streamingStatus", description: "Vide landing, point de contrôle, état et résultats" },

  // ---- Spark SQL ----
  sqlExtract: { spark: true, path: "/sql/extrait", description: "Extrait brut et référentiel pour la visualisation" },
  sqlDaily: { spark: true, path: "/sql/bassin-jour", description: "Indicateurs agrégés du bassin, par jour" },

  // ---- MLlib ----
  mlModel: { spark: true, path: "/mllib/modele", description: "État du modèle, métriques et référence naïve" },
  mlPredictions: { spark: true, path: "/mllib/previsions", description: "Table des prévisions" },

  // ---- Décision ----
  decisions: { spark: true, path: "/decisions", description: "Taux actuels et prévus, seuils, nature des données" },

  // ---- Pipeline ----
  pipelineStatus: { spark: true, path: "/pipeline/status", description: "État de chaque étape du pipeline" },
};

/** Endpoints servis par le backend Spark : ceux que le mode « hybrid » envoie au backend par défaut. */
export const SPARK_ENDPOINTS = Object.keys(ENDPOINTS).filter((key) => ENDPOINTS[key].spark);
