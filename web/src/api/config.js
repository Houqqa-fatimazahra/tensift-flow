/**
 * Configuration de la couche d'accès aux données.
 *
 * Variables d'environnement (fichier web/.env.local, lues par Vite au démarrage) :
 *
 *   VITE_DATA_SOURCE = "mock" | "api" | "hybrid"     (défaut : "mock" ; "hybrid" dans .env.development et .env.production)
 *     mock   : toutes les réponses viennent du faux backend (src/mocks), marquées « Illustratif » ;
 *     api    : toutes les réponses viennent du backend HTTP (Spark) ;
 *     hybrid : les endpoints servis par Spark passent par le backend, les autres restent simulés.
 *              C'est le mode du remplacement progressif, et celui de l'application.
 *
 *   VITE_API_ENDPOINTS = "barrages,mesures"          (mode hybrid : clés de endpoints.js ; si vide, tous les
 *                                                     endpoints marqués spark: true dans endpoints.js)
 *   VITE_API_BASE_URL  = "/api"                       (défaut ; Vite redirige /api vers le backend)
 *   VITE_MOCK_LATENCY_MS = "150"                      (délai simulé des réponses fictives)
 *   VITE_API_TIMEOUT_MS  = "15000"                    (délai maximal d'une réponse du backend, en ms)
 */

import { SPARK_ENDPOINTS } from "./endpoints.js";

// import.meta.env n'existe que dans Vite ; les tests Node l'ignorent et prennent les valeurs par défaut.
const env = import.meta.env ?? {};

const MODES = ["mock", "api", "hybrid"];

export const DATA_SOURCE = MODES.includes(env.VITE_DATA_SOURCE) ? env.VITE_DATA_SOURCE : "mock";

export const API_BASE_URL = env.VITE_API_BASE_URL ?? "/api";

export const MOCK_LATENCY_MS = Number(env.VITE_MOCK_LATENCY_MS ?? 150);

/** Au-delà de ce délai, une requête au backend est abandonnée et le module affiche une erreur. */
export const API_TIMEOUT_MS = Number(env.VITE_API_TIMEOUT_MS ?? 15000);

/** Liste « a,b,c » → clés ; vide → endpoints servis par Spark (endpoints.js). Fonction pure, testable. */
export function parseRealEndpoints(value) {
  const keys = (value ?? "")
    .split(",")
    .map((key) => key.trim())
    .filter(Boolean);
  return new Set(keys.length > 0 ? keys : SPARK_ENDPOINTS);
}

/** Endpoints servis par le vrai backend en mode hybrid. */
export const REAL_ENDPOINTS = parseRealEndpoints(env.VITE_API_ENDPOINTS);

/**
 * Règle de routage, en fonction pure (testable avec n'importe quelle configuration).
 * @param {string} key clé de endpoints.js
 * @param {{ alwaysReal?: boolean }} endpoint
 * @param {{ mode: "mock"|"api"|"hybrid", realEndpoints: Set<string> }} config
 */
export function resolveRealBackend(key, endpoint, { mode, realEndpoints }) {
  if (endpoint.alwaysReal) return true;
  if (mode === "api") return true;
  if (mode === "hybrid") return realEndpoints.has(key);
  return false;
}

/** Indique si un endpoint doit être servi par le vrai backend, selon la configuration active. */
export function usesRealBackend(key, endpoint) {
  return resolveRealBackend(key, endpoint, { mode: DATA_SOURCE, realEndpoints: REAL_ENDPOINTS });
}
