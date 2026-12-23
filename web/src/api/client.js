/**
 * Client unique de l'application.
 * Tous les services passent par request() : il choisit la source (faux backend ou backend HTTP)
 * selon la configuration, et vérifie que la réponse respecte le contrat (enveloppe + contenu).
 */

import { API_BASE_URL, API_TIMEOUT_MS, MOCK_LATENCY_MS, usesRealBackend } from "./config.js";
import { validateEnvelope } from "./contract.js";
import { validateData } from "./schemas.js";
import { ENDPOINTS } from "./endpoints.js";

/** Erreur levée quand le backend ne répond pas ou répond hors contrat. */
export class ApiError extends Error {
  constructor(message, { status = 0, endpoint } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.endpoint = endpoint;
  }
}

/** Attend `ms` millisecondes, interrompu si la requête est annulée. */
function wait(ms, signal) {
  return new Promise((resolve, reject) => {
    if (ms <= 0) return resolve();
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new DOMException("Requête annulée", "AbortError"));
    });
  });
}

/**
 * Signal qui s'interrompt soit à la demande de l'appelant (composant démonté, rechargement),
 * soit après API_TIMEOUT_MS : un job Spark bloqué ne laisse jamais l'écran en chargement indéfiniment.
 */
function withTimeout(signal, ms) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(new DOMException("Délai dépassé", "TimeoutError")), ms);
  const forward = () => controller.abort(signal.reason);
  if (signal?.aborted) forward();
  else signal?.addEventListener("abort", forward, { once: true });
  return {
    signal: controller.signal,
    clear: () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", forward);
    },
  };
}

/** Détail renvoyé par le backend avec une erreur HTTP ({ detail: "…" } de FastAPI), s'il est lisible. */
async function errorDetail(response) {
  try {
    const body = await response.json();
    return typeof body?.detail === "string" ? body.detail : null;
  } catch {
    return null;
  }
}

async function fetchHttp(endpoint, key, params, signal, body) {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null),
  ).toString();
  const url = `${API_BASE_URL}${endpoint.path}${query ? `?${query}` : ""}`;
  const method = endpoint.method ?? "GET";
  const init = { method, headers: { Accept: "application/json" } };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }

  const timeout = withTimeout(signal, API_TIMEOUT_MS);
  try {
    let response;
    try {
      response = await fetch(url, { ...init, signal: timeout.signal });
    } catch (error) {
      if (timeout.signal.reason?.name === "TimeoutError") {
        throw new ApiError(`Délai dépassé (${API_TIMEOUT_MS / 1000} s) sur ${endpoint.path}`, { endpoint: key });
      }
      if (error.name === "AbortError") throw error;
      throw new ApiError("Backend injoignable", { endpoint: key });
    }
    if (!response.ok) {
      const detail = await errorDetail(response);
      throw new ApiError(`Erreur ${response.status} sur ${endpoint.path}${detail ? ` : ${detail}` : ""}`, {
        status: response.status,
        endpoint: key,
      });
    }
    // Un proxy en erreur renvoie souvent une page HTML : message clair plutôt qu'une erreur de syntaxe JSON.
    try {
      return await response.json();
    } catch {
      throw new ApiError(`Réponse illisible (JSON attendu) sur ${endpoint.path}`, { status: response.status, endpoint: key });
    }
  } finally {
    timeout.clear();
  }
}

/**
 * Faux backend, chargé seulement au premier appel simulé : en mode « api »,
 * les fixtures et la simulation Spark ne sont jamais téléchargées par le navigateur.
 */
let mockRouter = null;
function loadMockRouter() {
  mockRouter ??= import("../mocks/router.js");
  return mockRouter;
}

/** Vérifie l'enveloppe { data, meta } puis le contenu de data selon le schéma de l'endpoint (schemas.js). */
function checked(key, endpoint, response) {
  // Les endpoints système (raw) gardent leur format historique, sans enveloppe.
  if (endpoint.raw) return response;
  const problem = validateEnvelope(response) ?? validateData(endpoint.schema ?? key, response.data);
  if (problem) throw new ApiError(`Réponse hors contrat sur ${endpoint.path} : ${problem}`, { endpoint: key });
  return response;
}

function endpointOf(key) {
  const endpoint = ENDPOINTS[key];
  if (!endpoint) throw new ApiError(`Endpoint inconnu : ${key}`, { endpoint: key });
  return endpoint;
}

/**
 * Appelle le backend HTTP (Spark) pour un endpoint, quelle que soit la configuration, et vérifie le contrat.
 * Utilisé par request() quand l'endpoint est servi par Spark ; exporté pour les tests du chemin HTTP.
 *
 * @param {keyof typeof ENDPOINTS} key clé de endpoints.js
 * @param {{ params?: Record<string, string|number>, body?: object, signal?: AbortSignal }} [options]
 */
export async function requestBackend(key, { params = {}, body, signal } = {}) {
  const endpoint = endpointOf(key);
  return checked(key, endpoint, await fetchHttp(endpoint, key, params, signal, body));
}

/**
 * Appelle un endpoint du catalogue et renvoie sa réponse { data, meta }.
 *
 * @param {keyof typeof ENDPOINTS} key clé de endpoints.js
 * @param {{ params?: Record<string, string|number>, body?: object, signal?: AbortSignal }} [options]
 *   body : corps JSON des commandes (endpoints en POST)
 */
export async function request(key, { params = {}, body, signal } = {}) {
  const endpoint = endpointOf(key);
  if (usesRealBackend(key, endpoint)) return requestBackend(key, { params, body, signal });

  const [{ handleMock }] = await Promise.all([loadMockRouter(), wait(MOCK_LATENCY_MS, signal)]);
  if (signal?.aborted) throw new DOMException("Requête annulée", "AbortError");
  return checked(key, endpoint, handleMock(key, params, body));
}
