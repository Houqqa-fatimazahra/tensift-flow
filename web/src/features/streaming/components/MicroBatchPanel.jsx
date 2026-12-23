import { Card, CardHeader, Stack, StatList } from "../../../ui";
import { NOT_SPECIFIED, formatDay, formatInteger, formatRatio } from "../../../lib/format.js";
import { BATCH_PHASES } from "../model/constants.js";
import "./MicroBatchPanel.css";

const PHASE_LABELS = { collecte: "Collecte", streaming: "Streaming", sql: "Spark SQL" };

/**
 * Micro-batch courant, volume traité et progression.
 * Toutes les valeurs sont calculées depuis la source ; la durée de traitement réelle
 * n'existe pas dans une simulation et est donc affichée « Non précisé ».
 *
 * @param {{ view: ReturnType<typeof import("../model/streamMachine.js").selectStreamView> }} props
 */
export default function MicroBatchPanel({ view }) {
  const { currentBatch, phase, completedBatches, totalBatches, rowsProcessed, totalRows, progress } = view;

  return (
    <Card variant="glass" className="micro-batch">
      <CardHeader
        title={currentBatch ? `Micro-batch n° ${currentBatch.id}` : "Aucun micro-batch en cours"}
        subtitle={currentBatch ? `Journée du ${formatDay(currentBatch.days[0].date)}` : "Lancez la lecture pour traiter les journées."}
      />

      {/* Étapes traversées par le batch en cours */}
      <ol className="micro-batch__phases" aria-label="Phase du micro-batch">
        {BATCH_PHASES.map((step, index) => {
          const currentIndex = BATCH_PHASES.indexOf(phase);
          const state = !currentBatch ? "idle" : index < currentIndex ? "done" : index === currentIndex ? "active" : "idle";
          return (
            <li key={step} className={`micro-batch__phase is-${state}`}>
              {PHASE_LABELS[step]}
            </li>
          );
        })}
      </ol>

      <StatList
        layout="grid"
        items={[
          { label: "Lignes du batch", value: currentBatch ? formatInteger(currentBatch.rows) : "—", numeric: true },
          { label: "Lignes traitées", value: `${formatInteger(rowsProcessed)} / ${formatInteger(totalRows)}`, numeric: true },
          { label: "Batchs terminés", value: `${formatInteger(completedBatches)} / ${formatInteger(totalBatches)}`, numeric: true },
          { label: "Durée de traitement", value: NOT_SPECIFIED },
        ]}
      />

      <Stack gap={2}>
        <div className="micro-batch__progress-head">
          <span>Progression</span>
          <span className="num">{formatRatio(progress)}</span>
        </div>
        <div
          className="micro-batch__progress"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(progress * 100)}
          aria-label="Progression du flux"
        >
          <span className="micro-batch__progress-fill" style={{ transform: `scaleX(${progress})` }} />
        </div>
      </Stack>
    </Card>
  );
}
