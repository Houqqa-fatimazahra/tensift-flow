import { STREAM_STATE_LABELS } from "../../app/pipeline.js";
import { NOT_SPECIFIED } from "../../lib/format.js";
import { Badge, DataBadge, Panel } from "../../ui";
import "./StatusStrip.css";

/** Ton du badge pour chaque état du flux renvoyé par l'API (libellés : STREAM_STATE_LABELS). */
const STATE_TONES = { running: "data", paused: "watch", stopped: "neutral" };

/**
 * Bandeau d'état du flux, en haut de la Console.
 * @param {{ stream: { state: "running"|"paused"|"stopped", lastReading: string|null, microBatches: number }, illustrative?: boolean }} props
 */
export default function StatusStrip({ stream, illustrative = false }) {
  const badge = {
    tone: STATE_TONES[stream.state] ?? "neutral",
    label: STREAM_STATE_LABELS[stream.state] ?? NOT_SPECIFIED,
  };

  return (
    <Panel variant="glass" className="status-strip" aria-label="État du flux">
      <dl className="status-strip__list">
        <div className="status-strip__item">
          <dt>Flux</dt>
          <dd>
            <Badge tone={badge.tone} variant="soft">
              {badge.label}
            </Badge>
          </dd>
        </div>
        <div className="status-strip__item">
          <dt>Dernier relevé traité</dt>
          <dd>{stream.lastReading ?? "Aucun"}</dd>
        </div>
        <div className="status-strip__item">
          <dt>Micro-batchs</dt>
          <dd className="num">{stream.microBatches}</dd>
        </div>
        {illustrative && (
          <div className="status-strip__item status-strip__item--end">
            <dt className="sr-only">Nature des données</dt>
            <dd>
              <DataBadge kind="illustrative" />
            </dd>
          </div>
        )}
      </dl>
    </Panel>
  );
}
