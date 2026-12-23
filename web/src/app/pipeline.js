/**
 * Les 6 étapes du pipeline, dans l'ordre de l'énoncé.
 * Source unique pour le rail, les chapitres du Récit et la Console.
 */
export const PIPELINE_STEPS = [
  { id: "collecte", label: "Collecte", short: "Fichiers data.gov.ma" },
  { id: "streaming", label: "Streaming", short: "Micro-batchs" },
  { id: "sql", label: "Spark SQL", short: "Nettoyage" },
  { id: "mllib", label: "MLlib", short: "Prévision" },
  { id: "application", label: "Application", short: "Backend Spark" },
  { id: "decision", label: "Décision", short: "Vigilance" },
];

/**
 * États possibles d'une étape dans la Console.
 * idle : pas encore traversée · active : des données y passent · done : terminée · paused : flux en pause
 */
export const STEP_STATUS_LABELS = {
  idle: "En attente",
  active: "En cours",
  done: "Terminée",
  paused: "En pause",
};

/**
 * États du flux renvoyés par GET /streaming/status (champ « etat »).
 * Source unique : le contrat (api/schemas.js), le bandeau de la Console et la scène 3D du tunnel.
 */
export const STREAM_STATE_LABELS = {
  running: "Actif",
  paused: "En pause",
  stopped: "Arrêté",
};
