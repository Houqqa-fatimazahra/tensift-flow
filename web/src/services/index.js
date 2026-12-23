/**
 * SERVICES : une fonction par besoin de l'interface.
 *
 * Chaque service appelle le client (qui choisit faux backend ou Spark), puis l'adaptateur
 * qui convertit la réponse au format du module. Les composants n'appellent jamais le client directement.
 *
 * Toutes les fonctions acceptent { signal } pour être annulées quand un écran disparaît.
 */

import { request } from "../api/client.js";
import * as adapt from "../adapters/index.js";

/* Référentiel et mesures */
export const barragesService = {
  list: ({ signal } = {}) => request("barrages", { signal }).then(adapt.toBarrages),
};

export const mesuresService = {
  /** @param {{ barrageId?: string, signal?: AbortSignal }} [options] */
  list: ({ barrageId, signal } = {}) => request("mesures", { params: { barrage_id: barrageId }, signal }).then(adapt.toMeasures),
  calendar: ({ signal } = {}) => request("calendrier", { signal }).then(adapt.toCalendar),
};

/* Streaming */
export const streamingService = {
  source: ({ signal } = {}) => request("streamingSource", { signal }).then(adapt.toStreamSource),
  status: ({ signal } = {}) => request("streamingStatus", { signal }).then(adapt.toStreamStatus),
  /* Commandes : chacune renvoie le nouvel état du flux (même format que status). */
  start: () => request("streamingStart").then(adapt.toStreamStatus),
  pause: () => request("streamingPause").then(adapt.toStreamStatus),
  resume: () => request("streamingResume").then(adapt.toStreamStatus),
  stop: () => request("streamingStop").then(adapt.toStreamStatus),
  reset: () => request("streamingReset").then(adapt.toStreamStatus),
  /** @param {1|2|5|10} speed */
  setSpeed: (speed) => request("streamingSpeed", { body: { vitesse: speed } }).then(adapt.toStreamStatus),
};

/* Spark SQL */
export const sqlService = {
  extract: ({ signal } = {}) => request("sqlExtract", { signal }).then(adapt.toSqlSource),
  basinDaily: ({ signal } = {}) => request("sqlDaily", { signal }).then(adapt.toBasinDaily),
};

/* MLlib */
export const mllibService = {
  model: ({ signal } = {}) => request("mlModel", { signal }).then(adapt.toModelStatus),
  predictions: ({ signal } = {}) => request("mlPredictions", { signal }).then(adapt.toPredictions),
  /** Entrée du module : table propre + calendrier, chargés en parallèle. */
  input: async ({ signal } = {}) => {
    const [measures, calendar] = await Promise.all([mesuresService.list({ signal }), mesuresService.calendar({ signal })]);
    return adapt.toMlInput(measures, calendar);
  },
};

/* Décision */
export const decisionService = {
  input: ({ signal } = {}) => request("decisions", { signal }).then(adapt.toDecisionInput),
};

/* Pipeline */
export const pipelineService = {
  status: ({ signal } = {}) => request("pipelineStatus", { signal }).then(adapt.toPipelineStatus),
};

/* Système (backend FastAPI existant, toujours interrogé en HTTP) */
export const systemService = {
  health: ({ signal } = {}) => request("health", { signal }),
};
