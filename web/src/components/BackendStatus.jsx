import { DATA_SOURCE, usesRealBackend } from "../api/config.js";
import { ENDPOINTS } from "../api/endpoints.js";
import { useBackendHealth } from "../hooks/data.js";
import "./BackendStatus.css";

/** Endpoints simulés dans la configuration courante (en mode hybrid : ceux qui ne sont pas servis par Spark). */
const SIMULATED = Object.keys(ENDPOINTS).filter((key) => !usesRealBackend(key, ENDPOINTS[key]));

const ALL_SPARK = { short: "données Spark", title: "Toutes les données viennent du backend Spark." };

/** Origine des données affichées, selon la configuration de la couche d'accès. */
const SOURCE_LABELS = {
  mock: { short: "données simulées", title: "Toutes les données viennent du faux backend (Illustratif)." },
  hybrid: SIMULATED.length
    ? { short: "données mixtes", title: `Endpoints simulés (Illustratif) : ${SIMULATED.join(", ")}. Les autres viennent de Spark.` }
    : ALL_SPARK,
  api: ALL_SPARK,
};

/**
 * Voyant d'état du backend (rafraîchi toutes les 10 secondes) et origine des données.
 * Pendant une actualisation, le dernier état connu reste affiché (pas de clignotement).
 */
export default function BackendStatus() {
  const { data, error } = useBackendHealth({ pollMs: 10_000 });
  const source = SOURCE_LABELS[DATA_SOURCE];

  let state = "pending";
  let label = "Connexion…";
  if (error) {
    state = "down";
    label = "Backend hors ligne";
  } else if (data?.status === "ok") {
    state = "up";
    label = `Backend v${data.version}`;
  }

  return (
    <div className={`status status--${state}`} role="status" aria-live="polite" title={source.title}>
      <span className="status__dot" aria-hidden="true" />
      <span className="status__label">
        {label} · {source.short}
      </span>
    </div>
  );
}
