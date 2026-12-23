/** Vitesses de lecture proposées par le lecteur. */
export const SPEEDS = [1, 2, 5, 10];

/**
 * Durée de traitement d'un micro-batch à vitesse x1, en millisecondes.
 * C'est un rythme d'animation choisi pour la lisibilité, pas une durée Spark mesurée.
 */
export const BATCH_DURATION_MS = 1500;

/**
 * Phases traversées par chaque micro-batch, dans l'ordre du pipeline.
 * Elles correspondent aux identifiants des étapes du rail (app/pipeline.js).
 */
export const BATCH_PHASES = ["collecte", "streaming", "sql"];

/**
 * Nombre de journées (fichiers du dossier d'arrivée) lues par micro-batch.
 * Équivalent de l'option Spark `maxFilesPerTrigger = 1` : un fichier par jour, un jour par batch.
 */
export const DAYS_PER_BATCH = 1;

/** États du flux. */
export const STREAM_STATUS = {
  IDLE: "idle", // jamais lancé
  PLAYING: "playing",
  PAUSED: "paused",
  STOPPED: "stopped", // arrêté : reprend au dernier batch terminé (checkpoint)
  FINISHED: "finished", // toutes les journées traitées
};

export const STATUS_LABELS = {
  idle: "Prêt",
  playing: "Lecture",
  paused: "Pause",
  stopped: "Arrêt",
  finished: "Terminé",
};
