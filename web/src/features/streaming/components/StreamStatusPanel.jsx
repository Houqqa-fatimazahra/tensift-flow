import { Badge, Card, CardHeader, StatList } from "../../../ui";
import { STATUS_LABELS, STREAM_STATUS } from "../model/constants.js";
import { formatDay } from "../../../lib/format.js";

/** Ton du badge d'état : cyan en lecture, ambre en pause, neutre sinon. */
const STATUS_TONES = {
  [STREAM_STATUS.PLAYING]: "data",
  [STREAM_STATUS.PAUSED]: "watch",
};

/**
 * Panneau d'état du flux : état, vitesse, dernier jour traité, micro-batch courant.
 * @param {{ view: ReturnType<typeof import("../model/streamMachine.js").selectStreamView> }} props
 */
export default function StreamStatusPanel({ view }) {
  const { status, speed, lastProcessedDay, currentBatch } = view;

  return (
    <Card variant="glass">
      <CardHeader title="État du flux" />
      <StatList
        items={[
          {
            label: "État",
            value: (
              <Badge tone={STATUS_TONES[status] ?? "neutral"} variant="soft">
                {STATUS_LABELS[status]}
              </Badge>
            ),
          },
          { label: "Vitesse", value: `x${speed}`, numeric: true },
          { label: "Dernier jour traité", value: lastProcessedDay ? formatDay(lastProcessedDay) : "Aucun pour l'instant" },
          { label: "Micro-batch courant", value: currentBatch ? `n° ${currentBatch.id}` : "Aucun", numeric: true },
        ]}
      />
    </Card>
  );
}
